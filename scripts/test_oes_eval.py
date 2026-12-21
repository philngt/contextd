#!/usr/bin/env python3
"""Golden selection, citation checks, and isolated topology recording."""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock

import cmd_eval
from lib.oes_context import OESRequest


ROOT = Path(__file__).resolve().parent.parent
GRAPH = Path("workspaces/default/ontology/consumer-recovery.graph.json")
SOURCE = Path("workspaces/default/decisions/consumer-write-recovery.md")
EDGE = "worker-implements-recovery"


def evaluate(root: Path, **kwargs):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        status = cmd_eval.run(golden=True, cwd=str(root), **kwargs)
    return status, out.getvalue(), err.getvalue()


class GoldenTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / ".contextd").mkdir()
        (self.root / ".contextd/config.json").write_text(
            json.dumps({"workspace": "default", "knowledge_root": ".", "packs": []})
        )
        self.ws = self.root / "workspaces/default"
        self.fixtures = self.ws / "eval/golden-tasks"
        self.fixtures.mkdir(parents=True)
        (self.ws / "workspace.md").write_text("# Workspace\n")
        self.fixture = dict(id="recovery", task="Investigate ingest-worker lost writes",
                            as_of="2026-08-20")
        self.path = self.fixtures / "case.json"
        self.path.write_text(json.dumps(self.fixture))

    def test_checks_use_selected_citations_not_all_matches(self):
        artifact = {
            "oes": {"graph_hash": "a" * 64, "matched_node_ids": ["worker"],
                    "matched_edge_ids": [EDGE, "over-budget"]},
            "referenced_docs": [{"path": "sample.md", "oes_evidence": [
                {"edge_id": EDGE}, {"edge_id": EDGE},
            ]}],
        }
        result = cmd_eval._score_fixture(
            dict(expected_oes_edges=[EDGE], forbidden_oes_edges=["over-budget"]), artifact)
        self.assertEqual("pass", result["status"])
        self.assertEqual([EDGE], result["selected_edge_ids"])
        bad = cmd_eval._score_fixture(
            dict(expected_oes_edges=["over-budget"], forbidden_oes_edges=[EDGE]), artifact)
        self.assertEqual("fail", bad["status"])
        self.assertEqual(2, len(bad["errors"]))

    def test_edge_expectations_require_a_graph_and_well_formed_ids(self):
        for field in ("expected_oes_edges", "forbidden_oes_edges"):
            with self.subTest(field=field):
                result = cmd_eval._score_fixture({field: [EDGE]}, {})
                self.assertEqual("fail", result["status"])
                self.assertIn("--oes-graph", result["errors"][0])
                for malformed in (EDGE, [None], [" "]):
                    self.assertEqual("fail", cmd_eval._score_fixture({field: malformed}, {})["status"])
                self.assertEqual("pass", cmd_eval._score_fixture({field: []}, {})["status"])

    def test_invalid_fixture_fields_do_not_enter_history(self):
        for fields in ({"task": 8}, {"id": []}, {"packs": "pack-name"}, {"packs": ["../other"]}):
            with self.subTest(fields=fields):
                self.path.write_text(json.dumps(dict(self.fixture, **fields)))
                status, out, err = evaluate(self.root, record=True)
                self.assertEqual(1, status)
                self.assertEqual("", out)
                self.assertNotIn("Traceback", err)
                self.assertFalse((self.root / ".contextd/runs").exists())

    def test_rejects_cross_workspace_requests_and_fixtures(self):
        for mode in (dict(record=True), dict(oes_request=OESRequest(graph=GRAPH))):
            for options in (dict(workspace="other"), {}):
                with self.subTest(mode=mode, options=options):
                    self.path.write_text(json.dumps(dict(self.fixture, workspace="other")))
                    status, out, err = evaluate(self.root, **mode, **options)
                    self.assertEqual(1, status)
                    self.assertEqual("", out)
                    self.assertIn("active workspace", err)

    def test_invalid_graph_does_not_replace_report_or_record(self):
        target = self.root / "report.json"
        target.write_text("keep this report")
        status, out, err = evaluate(self.root, oes_request=OESRequest(graph=GRAPH),
                                    output=str(target), record=True)
        self.assertEqual(1, status)
        self.assertEqual("", out)
        self.assertIn("OES", err)
        self.assertNotIn("Traceback", err)
        self.assertEqual("keep this report", target.read_text())
        self.assertFalse((self.root / ".contextd/runs").exists())

    def test_recording_is_optional_and_keeps_failed_scores_for_review(self):
        self.path.write_text(json.dumps(dict(self.fixture, expected_docs=["missing.md"])))
        with mock.patch("lib.topology_store.record_golden", return_value="example-run") as save:
            status, out, err = evaluate(self.root)
            self.assertEqual(1, status, err)
            self.assertNotIn("topology_run_id", json.loads(out))
            save.assert_not_called()
            status, out, err = evaluate(self.root, record=True, fmt="text")
            self.assertEqual(1, status, err)
            self.assertIn("example-run", out)
            save.assert_called_once()
            project_dir, report = save.call_args.args
            self.assertEqual(self.root, project_dir)
            self.assertEqual(self.root, save.call_args.kwargs["knowledge_root"])
            self.assertEqual("fail", report["results"][0]["status"])

    def test_recording_failure_prevents_publication(self):
        with mock.patch("lib.topology_store.record_golden", side_effect=OSError("write failed")):
            status, out, err = evaluate(self.root, record=True)
        self.assertEqual(1, status)
        self.assertEqual("", out)
        self.assertIn("write failed", err)

    def test_recording_rejects_an_incomplete_report(self):
        (self.fixtures / "broken.json").write_text("not JSON")
        with mock.patch("lib.topology_store.record_golden") as save:
            status, out, err = evaluate(self.root, record=True)
        self.assertEqual(1, status)
        self.assertEqual("", out)
        self.assertIn("fixture load errors", err)
        save.assert_not_called()

    def test_fixture_cannot_escape_the_workspace(self):
        outside = self.root / "outside.json"
        self.path.rename(outside)
        try:
            self.path.symlink_to(outside)
        except OSError:
            self.skipTest("Symbolic links unavailable")
        status, out, err = evaluate(self.root, record=True)
        self.assertEqual(1, status)
        self.assertEqual("", out)
        self.assertIn("symbolic links", err)

    def test_cannot_record_mixed_graph_revisions(self):
        (self.fixtures / "other.json").write_text(json.dumps(dict(self.fixture, id="other")))
        builds = [dict(oes=dict(graph_hash=sha, matched_node_ids=[], matched_edge_ids=[]))
                  for sha in ("a" * 64, "b" * 64)]
        with mock.patch.object(cmd_eval.task_context_engine, "build_context_artifact", side_effect=builds):
            status, out, err = evaluate(self.root, oes_request=OESRequest(graph=GRAPH), record=True)
        self.assertEqual(1, status)
        self.assertEqual("", out)
        self.assertIn("graph missing or changed", err)

    def test_real_graph_records_positive_citation_and_negative_regressions(self):
        configured = os.environ.get("OES_CLI")
        cli = Path(configured).resolve() if configured else ROOT.parent / "oes/bin/oes.mjs"
        if not configured and (not cli.is_file() or shutil.which("node") is None):
            self.skipTest("Set OES_CLI and install Node.js to test graph-enabled eval")
        request = OESRequest(graph=GRAPH, cli=cli)
        for name in (GRAPH, SOURCE):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, self.root / name)
        self.path.write_text(json.dumps(dict(self.fixture, expected_oes_edges=[EDGE])))
        status, out, err = evaluate(self.root, oes_request=request)
        self.assertEqual(0, status, err or out)
        result, = json.loads(out)["results"]
        self.assertEqual(hashlib.sha256((self.root / GRAPH).read_bytes()).hexdigest(), result["graph_hash"])
        self.assertIn("ingest-worker", result["matched_node_ids"])
        self.assertEqual([EDGE], result["matched_edge_ids"])
        self.assertEqual([EDGE], result["selected_edge_ids"])
        self.assertFalse((self.root / ".contextd/context").exists())

        status, out, err = evaluate(ROOT, oes_request=request)
        self.assertEqual(0, status, err or out)
        results = {r["id"]: r for r in json.loads(out)["results"]}
        self.assertEqual([], results["off-domain-kafka-consumer"]["selected_docs"])
        for name in ("off-domain-kafka-consumer", "operator-drift-check", "operator-context-audit"):
            self.assertNotIn(EDGE, results[name]["matched_edge_ids"])


if __name__ == "__main__":
    unittest.main()
