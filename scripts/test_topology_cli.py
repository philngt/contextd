"""End-to-end coverage for opt-in history, document ratings and OES review."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parent.parent
TASK = "implement widget for private task"
SELECTED = "workspaces/default/platform/patterns/widget.md"
DROPPED = "workspaces/default/platform/patterns/billing.md"


class TopologyCLI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name).resolve()
        self.config = self.project / ".contextd"
        self.config.mkdir()
        self.configure()
        for path, content in ((SELECTED, "# Widget\nPrivate source body.\n"), (DROPPED, "# Billing\n")):
            (self.project / path).parent.mkdir(parents=True, exist_ok=True)
            (self.project / path).write_text(content, encoding="utf-8")

    def configure(self, workspace="default", root="."):
        ws = self.project / root / "workspaces" / workspace
        ws.mkdir(parents=True, exist_ok=True)
        (ws / "workspace.md").write_text("# Workspace\n", encoding="utf-8")
        (self.config / "config.json").write_text(json.dumps({
            "workspace": workspace, "knowledge_root": root, "packs": [],
        }), encoding="utf-8")

    def cli(self, *args, fail=False):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts/cli.py"), *args], cwd=self.project,
            env=dict(os.environ, HOME=str(self.project / "home"), PYTHONDONTWRITEBYTECODE="1"),
            capture_output=True, encoding="utf-8",
        )
        self.assertNotIn("Traceback", proc.stderr)
        if fail:
            self.assertNotEqual(0, proc.returncode, args)
            self.assertEqual("", proc.stdout)
            return proc.stderr
        self.assertEqual(0, proc.returncode, proc.stderr)
        return json.loads(proc.stdout)

    def rate(self, run, path=SELECTED, rating="useful", origin="human", **kwargs):
        return self.cli("feedback", "--run", run, "--path", path, "--rating", rating,
                        "--origin", origin, **kwargs)

    def test_explicit_recording_only(self):
        for flag in ("--preview", "--no-materialize"):
            self.cli("context", TASK, flag, "--record", fail=True)
        self.cli("context", TASK, "--preview")
        self.cli("explain", TASK)
        self.assertFalse((self.config / "context").exists())
        self.assertNotIn("topology_run_id", self.cli("context", TASK))
        self.assertEqual(0, self.cli("topology")["quality"]["builds"])
        self.assertFalse((self.config / "runs").exists())

    def test_run_identity_retains_pack_identity_and_filters_by_recording_date(self):
        a, b = [self.cli("context", TASK, "--record") for _ in range(2)]
        self.assertNotEqual(a["topology_run_id"], b["topology_run_id"])
        self.assertEqual(a["contextPack"]["sourceHash"], b["contextPack"]["sourceHash"])
        artifact = json.loads((self.config / "context/current-task.json").read_text(encoding="utf-8"))
        self.assertEqual(b["topology_run_id"], artifact["topology_run_id"])
        report = self.cli("topology", "--format", "inventory")
        for private in (TASK, "Private source body.", str(self.project)):
            self.assertNotIn(private, json.dumps(report))
        self.assertEqual(2, self.cli("topology")["quality"]["builds"])
        self.assertEqual(0, self.cli("topology", "--until", "2000-01-01")["quality"]["builds"])
        self.assertEqual(0, self.cli("topology", "--since", "2999-01-01")["quality"]["builds"])
        self.cli("topology", "--since", "2026-02-01", "--until", "2026-01-01", fail=True)

    def test_feedback_is_scoped_to_observed_decisions_and_origin(self):
        run = self.cli("context", TASK, "--record")["topology_run_id"]
        self.cli("feedback", "--run", run, "--path", SELECTED, "--rating", "useful", fail=True)
        first = self.rate(run)
        self.assertEqual(first, self.rate(run))
        self.rate(run, rating="irrelevant", fail=True)
        self.rate(run, rating="irrelevant", origin="agent")
        self.rate(run, path=DROPPED, rating="missing")
        self.rate(run, path=DROPPED, fail=True)
        self.rate(run, rating="missing", fail=True)
        self.rate(run, path="workspaces/default/unknown.md", fail=True)
        self.rate("../" + run, fail=True)
        summary = self.cli("topology")["quality"]
        self.assertEqual(3, summary["feedback"])
        self.assertEqual({"below_relevance_floor": 1}, summary["missing_by_reason"])
        needs = self.cli("topology", "--format", "needs")["needs"]
        self.assertIn("packHash", next(n for n in needs if n["id"] == "feedback")["requires"])

    def test_history_isolated_by_both_root_and_workspace(self):
        run = self.cli("context", TASK, "--record")["topology_run_id"]
        for name, root in (("other", "."), ("default", "elsewhere")):
            self.configure(name, root)
            self.assertEqual(0, self.cli("topology")["quality"]["builds"])
            self.rate(run, fail=True)
        self.configure()
        self.assertEqual(1, self.cli("topology")["quality"]["builds"])

    def test_refuse_linked_history(self):
        external = self.project / "external"
        external.mkdir()
        try:
            (self.config / "runs").symlink_to(external, target_is_directory=True)
        except OSError:
            self.skipTest("Creating a directory symlink is unavailable")
        self.cli("context", TASK, "--record", fail=True)
        self.cli("topology", fail=True)
        self.assertEqual([], list(external.iterdir()))

    def test_reject_malformed_stored_rating(self):
        run = self.cli("context", TASK, "--record")["topology_run_id"]
        self.rate(run)
        path, = (self.config / "runs").rglob(run + ".json")
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["rows"]["feedback"][0]["source_hash"] = "0" * 64
        path.write_text(json.dumps(payload), encoding="utf-8")
        self.cli("topology", fail=True)
        self.rate(run, fail=True)

    def test_failed_materialization_leaves_no_build(self):
        (self.config / "context").write_text("blocked", encoding="utf-8")
        self.cli("context", TASK, "--record", fail=True)
        self.assertEqual(0, self.cli("topology")["quality"]["builds"])

    def test_oes_review_joins_feedback_to_selected_route(self):
        configured = os.environ.get("OES_CLI")
        cli = Path(configured or ROOT.parent / "oes/bin/oes.mjs").resolve()
        if not configured and (not cli.is_file() or not shutil.which("node")):
            self.skipTest("OES integration requires Node.js and a sibling checkout or OES_CLI")
        graph = "workspaces/default/ontology/consumer-recovery.graph.json"
        doc = "workspaces/default/decisions/consumer-write-recovery.md"
        task = "Investigate ingest-worker lost writes"
        for path in (graph, doc):
            (self.project / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, self.project / path)
        fixture = self.project / "workspaces/default/eval/golden-tasks/demo.json"
        fixture.parent.mkdir(parents=True)
        fixture.write_text(json.dumps({
            "id": "demo", "task": task, "as_of": "2026-08-20", "expected_docs": [doc],
        }), encoding="utf-8")
        options = ("--record", "--oes-graph", graph, "--oes-cli", str(cli))
        build = self.cli("context", task, *options)
        run = build["topology_run_id"]
        self.rate(run, path=doc, origin="agent")
        before = self.cli("topology", "--format", "recommend", "--oes-cli", str(cli))
        initial = next(v for v in before["recommendation"]["views"] if v["id"] == "route-feedback")
        self.assertNotIn("evidence", initial["sources"])
        self.rate(run, path=doc, rating="irrelevant")
        golden = self.cli("eval", "--golden", *options)
        self.rate(golden["topology_run_id"], path=doc, fail=True)
        result = self.cli("topology", "--format", "recommend", "--oes-cli", str(cli))
        route, = result["quality"]["routes"]
        self.assertEqual(build["oes"]["graph_hash"], route["graph_hash"])
        self.assertEqual("worker-implements-recovery", route["edge_id"])
        self.assertEqual({"agent_useful": 1, "human_irrelevant": 1}, route["ratings"])
        self.assertEqual("check_relevance", route["review"])
        review = next(v for v in result["recommendation"]["views"] if v["id"] == "route-feedback")
        self.assertTrue({"evidence", "sources", "assertions"}.issubset(review["sources"]))
        views = {v["id"]: v["status"] for v in result["recommendation"]["views"]}
        for key in ("golden", "matches", "feedback", "route-feedback"):
            self.assertEqual("recommended", views[key])
        self.assertEqual((ROOT / graph).read_bytes(), (self.project / graph).read_bytes())


if __name__ == "__main__":
    unittest.main()
