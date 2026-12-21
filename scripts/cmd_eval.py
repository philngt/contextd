#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""contextd eval — deterministic context selection evaluation."""

from __future__ import annotations

import fnmatch
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Dict, List

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import cmd_resolve  # noqa: E402
from lib import contextd_resolver, oes_context, task_context_engine  # noqa: E402
from lib.stdio import configure_stdio  # noqa: E402


def _load_fixture(path: Path) -> Dict | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None
    except (ValueError, OSError):
        return None


def _parse_evaluation_date(value: object) -> date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def _match_any(paths: List[str], pattern: str) -> bool:
    return any(path == pattern or fnmatch.fnmatch(path, pattern) for path in paths)


def _gaps_match(gaps: List[Dict], expected: str) -> bool:
    return any(expected in str(gap.get("missing") or "") for gap in gaps)


def _score_fixture(fixture: Dict, artifact: Dict) -> Dict:
    paths = [str(doc.get("path") or "") for doc in artifact.get("referenced_docs") or []]
    categories = {str(doc.get("category") or "") for doc in artifact.get("referenced_docs") or []}
    errors: List[str] = []

    for pattern in fixture.get("expected_docs") or []:
        if not _match_any(paths, str(pattern)):
            errors.append(f"expected doc not selected: {pattern}")
    for category in fixture.get("expected_categories") or []:
        if str(category) not in categories:
            errors.append(f"expected category not selected: {category}")
    for pattern in fixture.get("forbidden_docs") or []:
        if _match_any(paths, str(pattern)):
            errors.append(f"forbidden doc selected: {pattern}")
    for expected in fixture.get("expected_gaps") or []:
        if not _gaps_match(artifact.get("gaps") or [], str(expected)):
            errors.append(f"expected gap not found: {expected}")
    max_docs = fixture.get("max_referenced_docs")
    if isinstance(max_docs, int) and not isinstance(max_docs, bool) and len(paths) > max_docs:
        errors.append(
            f"selected {len(paths)} referenced docs, expected at most {max_docs}: "
            + ", ".join(paths)
        )

    expected_policy = fixture.get("policy_expectation")
    if expected_policy:
        actual_policy = (artifact.get("governance_report") or {}).get("status")
        if actual_policy != expected_policy:
            errors.append(f"policy status {actual_policy} != expected {expected_policy}")

    # Graph matches can be dropped by ranking or budgets. Only citations in
    # the final selection count towards positive and negative expectations.
    oes = artifact.get("oes")
    selected_edges = sorted({
        cite["edge_id"]
        for doc in artifact.get("referenced_docs") or []
        for cite in doc.get("oes_evidence") or []
    })
    for field in ("expected_oes_edges", "forbidden_oes_edges"):
        edges = fixture.get(field, [])
        if not isinstance(edges, list) or any(not isinstance(e, str) or not e.strip() for e in edges):
            errors.append(f"{field} must be a list of nonempty edge IDs")
        elif edges and not oes:
            errors.append(f"{field} requires --oes-graph")
        elif field == "expected_oes_edges":
            errors.extend(f"expected OES edge not selected: {e}" for e in edges if e not in selected_edges)
        else:
            errors.extend(f"forbidden OES edge selected: {e}" for e in edges if e in selected_edges)

    result = {
        "id": fixture.get("id") or "<unknown>",
        "task": fixture.get("task") or "",
        "status": "fail" if errors else "pass",
        "errors": errors,
        "selected_docs": paths,
        "selected_categories": sorted(categories),
        "governance_status": (artifact.get("governance_report") or {}).get("status"),
        "budget_report": artifact.get("budget_report") or {},
    }
    if oes:
        result.update(
            graph_hash=oes["graph_hash"],
            matched_node_ids=oes["matched_node_ids"],
            matched_edge_ids=oes["matched_edge_ids"],
            selected_edge_ids=selected_edges,
        )
    return result


def _fixture_paths(wiki_root: Path, workspace: str) -> List[Path]:
    workspace_dir = cmd_resolve.resolve_workspace_dir(wiki_root, workspace)
    if workspace_dir is None:
        raise ValueError("Invalid evaluation workspace")
    base = workspace_dir / "eval" / "golden-tasks"
    if base.resolve() != base:
        raise ValueError("Golden task directory must stay inside the workspace")
    if not base.is_dir():
        return []
    paths = sorted(base.glob("*.json"))
    if any(p.is_symlink() for p in paths):
        raise ValueError("Golden task files must not be symbolic links")
    return [p for p in paths if p.is_file()]


def _render_text(report: Dict) -> str:
    lines = [
        "# contextd Eval",
        "",
        f"Status: {report['status']}",
        (
            "Summary: "
            f"{report['summary']['passed']}/{report['summary']['tasks']} passed, "
            f"{report['summary']['failed']} failed"
        ),
        "",
    ]
    if "topology_run_id" in report:
        lines.extend([f"Topology run: {report['topology_run_id']}", ""])
    for result in report.get("results") or []:
        lines.append(f"## {result['id']} — {result['status']}")
        if result.get("errors"):
            for error in result["errors"]:
                lines.append(f"- {error}")
        else:
            lines.append("- ok")
        lines.append("")
    return "\n".join(lines)


def run(golden: bool = False, workspace: str | None = None, fmt: str = "json",
        output: str | None = None, cwd: str | None = None,
        as_of: str | None = None, oes_request: oes_context.OESRequest | None = None,
        record: bool = False) -> int:
    if not golden:
        print("Error: only --golden evaluation is supported.", file=sys.stderr)
        return 1
    try:
        return _run_golden(workspace, fmt, output, cwd, as_of, oes_request, record)
    except (ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


def _run_golden(workspace: str | None, fmt: str, output: str | None, cwd: str | None,
                as_of: str | None, oes_request: oes_context.OESRequest | None,
                record: bool) -> int:
    start = Path(cwd).resolve() if cwd else None
    resolved = cmd_resolve.resolve(cwd=start, require_workspace=True)
    if resolved.get("error"):
        print(f"Error: {resolved['error']}", file=sys.stderr)
        return 1
    root_raw = resolved.get("knowledge_root") or resolved.get("wiki_root")
    if not root_raw:
        print("Error: Could not resolve knowledge_root.", file=sys.stderr)
        return 1
    wiki_root = Path(str(root_raw)).resolve()
    ws = workspace or resolved.get("workspace")
    if not ws:
        print("Error: No workspace resolved.", file=sys.stderr)
        return 1
    scoped = record or oes_request is not None
    if scoped and ws != resolved["workspace"]:
        raise ValueError("OES and recorded evaluations require the active workspace")
    project_dir = Path(resolved.get("project_dir") or ".").resolve()
    default_packs = resolved.get("packs") or []
    default_evaluation_date = _parse_evaluation_date(as_of)
    if as_of is not None and default_evaluation_date is None:
        print("Error: --as-of must be an ISO date (YYYY-MM-DD).", file=sys.stderr)
        return 2
    results: List[Dict] = []
    load_errors: List[Dict] = []
    for path in _fixture_paths(wiki_root, ws):
        fixture = _load_fixture(path)
        if fixture is None:
            load_errors.append({"path": path.relative_to(wiki_root).as_posix(), "error": "invalid-json"})
            continue
        fixture_workspace = str(fixture.get("workspace") or ws)
        if scoped and fixture_workspace != ws:
            raise ValueError(f"Golden fixture {path.name} must use the active workspace")
        task = str(fixture.get("task") or "")
        if scoped and (not isinstance(fixture.get("task"), str) or not task.strip()
                       or not isinstance(fixture.get("id"), str) or not fixture["id"].strip()):
            raise ValueError(f"Golden fixture {path.name} requires a task and an ID")
        packs = fixture.get("packs", [])
        if not isinstance(packs, list):
            raise ValueError(f"Invalid pack list in {path.name}")
        packs = packs or default_packs
        if any(not contextd_resolver.is_valid_workspace_name(pack)
               or (wiki_root / "packs").is_symlink()
               or (wiki_root / "packs" / pack).is_symlink() for pack in packs):
            raise ValueError(f"Invalid or unsafe fixture pack in {path.name}")
        fixture_as_of = fixture.get("as_of")
        evaluation_date = (
            _parse_evaluation_date(fixture_as_of)
            if fixture_as_of is not None
            else default_evaluation_date
        )
        if evaluation_date is None:
            load_errors.append({
                "path": path.relative_to(wiki_root).as_posix(),
                "error": "missing-or-invalid-as-of",
                "message": (
                    "Set fixture `as_of` or pass --as-of YYYY-MM-DD so golden "
                    "freshness evaluation is deterministic."
                ),
            })
            continue
        artifact = task_context_engine.build_context_artifact(
            task=task,
            wiki_root=wiki_root,
            workspace=fixture_workspace,
            packs=packs,
            project_dir=project_dir,
            warnings=resolved.get("warnings") or [],
            synapse_as_of=evaluation_date,
            oes_request=oes_request,
        )
        scored = _score_fixture(fixture, artifact)
        scored["fixture_path"] = path.relative_to(wiki_root).as_posix()
        scored["as_of"] = evaluation_date.isoformat()
        results.append(scored)

    if record and load_errors:
        raise ValueError(f"Cannot record incomplete golden evaluation ({len(load_errors)} fixture load errors)")
    if scoped and not results:
        raise ValueError("No valid golden fixtures to evaluate")
    if oes_request is not None:
        hashes = {r.get("graph_hash") for r in results}
        if None in hashes or len(hashes) != 1:
            raise ValueError("OES graph missing or changed during golden evaluation")
    failed = sum(1 for result in results if result["status"] == "fail")
    passed = sum(1 for result in results if result["status"] == "pass")
    status = "error" if failed or load_errors else "ok"
    report = {
        "artifact_type": "contextd_evaluation_report.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "workspace": ws,
        "mode": "golden",
        "evaluation_dates": sorted({result["as_of"] for result in results}),
        "status": status,
        "summary": {
            "tasks": len(results),
            "passed": passed,
            "failed": failed,
            "load_errors": len(load_errors),
        },
        "results": results,
        "load_errors": load_errors,
    }

    if record:
        from lib import topology_store
        report["topology_run_id"] = topology_store.record_golden(
            project_dir, report, knowledge_root=wiki_root,
        )
    rendered = (
        json.dumps(report, indent=2, ensure_ascii=False) + "\n"
        if fmt == "json"
        else _render_text(report)
    )
    if output:
        out_path = Path(output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
        print(f"Eval report written to: {out_path}")
    else:
        print(rendered, end="" if rendered.endswith("\n") else "\n")
    return 1 if status == "error" else 0


def main() -> None:
    configure_stdio()
    import argparse
    parser = argparse.ArgumentParser(description="Evaluate contextd context selection.")
    parser.add_argument("--golden", action="store_true", help="Run golden task fixtures")
    parser.add_argument("--workspace", default=None, help="Workspace name (default: resolved)")
    parser.add_argument("--cwd", default=None, help="Start directory (default: current)")
    parser.add_argument("--format", choices=["text", "json"], default="json")
    parser.add_argument("--output", default=None, help="Output file path")
    parser.add_argument("--as-of", default=None,
                        help="Fallback freshness evaluation date in YYYY-MM-DD format")
    parser.add_argument("--record", action="store_true", help="Record golden results for topology review")
    oes_context.add_arguments(parser)
    args = parser.parse_args()
    sys.exit(run(
        golden=args.golden,
        workspace=args.workspace,
        cwd=args.cwd,
        fmt=args.format,
        output=args.output,
        as_of=args.as_of,
        oes_request=oes_context.request_from_args(args),
        record=args.record,
    ))


if __name__ == "__main__":
    main()
