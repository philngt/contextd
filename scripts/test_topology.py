"""Topology contracts for retained builds, golden results and OES review."""
from __future__ import annotations

from copy import deepcopy
from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from lib import oes_context, task_context_engine as engine, topology


ROOT = Path(__file__).resolve().parent.parent
GRAPH = Path("workspaces/default/ontology/consumer-recovery.graph.json")
SOURCE = Path("workspaces/default/decisions/consumer-write-recovery.md")
TASK = "Investigate ingest-worker lost writes"
CLI = Path(os.environ.get("OES_CLI", ROOT.parent / "oes/bin/oes.mjs")).resolve()


def tables(rows):
    return {s["id"]: s["rows"] for s in topology.inventory(rows)["sources"]}


def report():
    return {
        "workspace": "default", "generated_at": "2026-08-20T00:01:00Z",
        "results": [
            {
                "fixture_path": f"workspaces/default/eval/golden-tasks/{key}.json",
                "id": key, "task": "private prompt", "as_of": "2026-08-20", "status": "pass",
                "selected_docs": docs, "graph_hash": "g", "matched_edge_ids": ["a", "b"],
                "selected_edge_ids": ["a"] if docs else [],
            }
            for key, docs in (("in-scope", [SOURCE.as_posix()]), ("empty", []))
        ],
    }


class TopologyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        ws = self.root / "workspaces/default"
        for path, content in (
            ("workspace.md", "# Workspace\n"),
            ("platform/patterns/widget.md", "# Widget\nPrivate document body.\n"),
            ("platform/patterns/billing.md", "# Billing\n"),
        ):
            (ws / path).parent.mkdir(exist_ok=True, parents=True)
            (ws / path).write_text(content, encoding="utf-8")

    def build(self, task="implement widget", graph=False):
        request = None
        if graph:
            if not CLI.is_file() or not shutil.which("node"):
                self.skipTest("Set OES_CLI to run the OES integration tests")
            for path in (GRAPH, SOURCE):
                (self.root / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / path, self.root / path)
            request = oes_context.OESRequest(graph=GRAPH, cli=CLI)
        return engine.build_context_result(task, self.root, "default", [], project_dir=self.root,
                                           synapse_as_of=date(2026, 8, 20), oes_request=request)

    def test_no_reread_no_prompt_or_document_content(self):
        result = self.build()
        original = deepcopy(result)
        shutil.rmtree(self.root / "workspaces")
        rows = topology.build_rows(result, "one")
        self.assertEqual(result, original)
        self.assertEqual(rows["builds"][0]["task_hash"], sha256(b"implement widget").hexdigest())
        self.assertEqual(rows["builds"][0]["rules_evaluated"], 0)
        self.assertEqual(len(rows["projection"]), 1)
        self.assertEqual(len(rows["nodes"]), 1)
        self.assertEqual(rows["nodes"][0]["source_hash"], rows["selected"][0]["source_hash"])
        self.assertEqual(rows["dropped"][0]["selection_reason"], "below_relevance_floor")
        self.assertIn("source_hash", rows["dropped"][0])
        serialized = json.dumps(topology.inventory(rows))
        for private in ("implement widget", "Private document body.", self.root.name):
            self.assertNotIn(private, serialized)

    def test_build_requires_matching_snapshot_and_selection(self):
        result = self.build()
        for record, name in ((result.synapse, "workspace"), (result.synapse["nodes"][0], "source_hash"),
                             (result.selection_trace["selected_docs"][0], "source_hash")):
            with self.subTest(field=name):
                old = record[name]
                record[name] = "different"
                with self.assertRaises(ValueError):
                    topology.build_rows(result, "one")
                record[name] = old

    def test_golden_uses_report_rows_even_for_empty_selections(self):
        rows = tables(topology.golden_rows(report(), "golden"))
        self.assertEqual(len(rows["golden"]), 2)
        first = rows["golden"][0]
        self.assertEqual(first["selected_edge_ids"], ["a"])
        self.assertEqual((first["graph_hash"], first["matched_edges"], first["selected_edges"]), ("g", 2, 1))
        self.assertEqual([r["fixture_path"] for r in rows["golden-docs"]], [first["fixture_path"]])
        self.assertNotIn("private prompt", json.dumps(rows))
        self.assertFalse(rows["builds"])

    def test_duplicate_identity_conflicts_empty_history_and_workspace_boundaries(self):
        self.assertFalse(any(tables({}).values()))
        one = topology.build_rows(self.build(), "one")
        two = topology.build_rows(self.build(), "two")
        rows = {name: one[name] + two[name] for name in one}
        self.assertEqual(len(tables(rows)["nodes"]), 1)
        self.assertEqual(len(tables(rows)["selected"]), 2)
        rows["nodes"][-1]["lifecycle"] = "deprecated"
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            topology.inventory(rows)
        one["builds"][0]["workspace"] = "other"
        with self.assertRaisesRegex(ValueError, "workspaces"):
            topology.inventory(one)
        for path in ("workspaces/other/x.md", "../x", "/local/path", "packs/../x"):
            data = report()
            data["results"][0]["selected_docs"] = [path]
            with self.assertRaises(ValueError):
                topology.golden_rows(data, "golden")

    def test_rejected_hits_are_reviewable_but_never_cited(self):
        rows = topology.build_rows(self.build("fix kafka consumer retry duplicate", graph=True), "weak")
        self.assertTrue(rows["matches"])
        self.assertFalse(any(m["accepted"] for m in rows["matches"]))
        self.assertNotIn("retry", json.dumps(rows))
        self.assertEqual(rows["citations"], [])
        self.assertEqual(rows["citation-matches"], [])

    def test_real_oes_recommends_all_views_with_observed_routes(self):
        result = self.build(TASK, graph=True)
        rows = topology.build_rows(result, "r1")
        rows.update(topology.golden_rows(report(), "g1"))
        cite, = rows["citations"]
        self.assertEqual(rows["sources"][0]["uri"], "decisions/consumer-write-recovery.md")
        self.assertNotIn("excerpt", json.dumps(rows))
        self.assertNotIn("term", rows["matches"][0])
        self.assertEqual(rows["matches"][0]["term_hash"], sha256(b"ingest-worker").hexdigest())
        feedback = dict(workspace="default", run="r1", feedback_id="f1", path=cite["path"],
                        source_hash=cite["source_hash"], graph_hash=cite["graph_hash"], rating="useful",
                        selection_reason="selected", origin="human", recorded_at="2026-08-20T00:00:00Z")
        rows["feedback"] = [feedback, dict(feedback, origin="agent", feedback_id="f2")]
        routes = tables(rows)["route-feedback"]
        self.assertEqual([r["feedback_id"] for r in routes], ["f1", "f2"])
        self.assertEqual(routes[0]["node_id"], rows["matches"][routes[0]["ordinal"]]["node_id"])
        for key, value in (("source_hash", "old"),
                           ("path", "agents/other.md"), ("graph_hash", "unrelated")):
            changed = {**rows, "feedback": [{**feedback, key: value}]}
            self.assertEqual(tables(changed)["route-feedback"], [])
        with self.assertRaisesRegex(ValueError, "Unmatched"):
            tables({**rows, "feedback": [dict(feedback, run="elsewhere")]})
        with self.assertRaisesRegex(ValueError, "Invalid semantic route"):
            tables({**rows, "matches": [dict(rows["matches"][0], accepted=False)]})

        request, data = self.root / "needs.json", self.root / "inventory.json"
        request.write_text(json.dumps(topology.needs()), encoding="utf-8")
        data.write_text(json.dumps(topology.inventory(rows)), encoding="utf-8")
        raw = subprocess.check_output([
            "node", str(CLI), "recommend-topology", str(request), str(data), "--json",
        ])
        recommendation = json.loads(raw)["recommendation"]
        self.assertEqual(len(recommendation["views"]), 8)
        for view in recommendation["views"]:
            self.assertEqual(view["status"], "recommended", view["id"])
        for ref in recommendation["references"]:
            self.assertEqual((ref["missing"], ref["unmatched"]), (0, 0))


if __name__ == "__main__":
    unittest.main()
