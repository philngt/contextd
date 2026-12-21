"""Opt-in, local topology observations. One atomic snapshot per invocation."""
from __future__ import annotations

from collections import defaultdict
from contextlib import contextmanager
from datetime import date, datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
from uuid import uuid4

from . import contextd_resolver, topology
from .atomic_write import LockTimeout, atomic_write_json, with_advisory_lock

RATINGS = ("useful", "irrelevant", "missing")
ORIGINS = ("human", "agent")
RUN_ID = re.compile("[0-9a-f]{32}")
VERSION = "contextd_topology_run.v1"


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _scope(project_dir: Path, workspace: str, knowledge_root: Path) -> Path:
    # Names alone cannot separate two knowledge roots selected in the same project.
    identity = json.dumps([str(knowledge_root.resolve()), workspace]).encode()
    base = project_dir.resolve()
    for segment in (".contextd", "runs", "topology", sha256(identity).hexdigest()):
        base = base / segment
        if base.is_symlink() or (base.exists() and not base.is_dir()):
            raise ValueError("Unsafe topology history directory")
    return base


def _check_active(project_dir, workspace, knowledge_root=None):
    state = contextd_resolver.resolve_request(cwd=Path(project_dir))
    if (state.workspace != workspace or state.project_dir != Path(project_dir).resolve()
            or (knowledge_root is not None and state.knowledge_root != Path(knowledge_root).resolve())):
        raise ValueError("Recording requires the active project, knowledge root and workspace")
    return _scope(state.project_dir, state.workspace, state.knowledge_root)


def _write(directory: Path, run_id: str, data: dict) -> None:
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = directory / (run_id + ".json")
    if target.is_symlink():
        raise ValueError("Unsafe topology run file")
    atomic_write_json(target, data, indent=None)


def _record(directory, workspace, run_id, rows):
    if any(row.get("workspace", workspace) != workspace or row.get("run", run_id) != run_id
           for table in rows.values() for row in table):
        raise ValueError("Topology data belongs to a different run or workspace")
    _write(directory, run_id, {
        "artifact_type": VERSION, "scope": directory.name, "workspace": workspace,
        "run": run_id, "recorded_at": _timestamp(), "rows": rows,
    })
    return run_id


@contextmanager
def recording_build(project_dir: Path, result):
    """Prepare the projection before writing. Publish only after materialization."""
    a = result.artifact
    directory = _check_active(project_dir, a["workspace"], a["knowledge_root"])
    run_id = uuid4().hex
    rows = topology.build_rows(result, run_id)
    yield run_id
    _record(directory, a["workspace"], run_id, rows)


def record_golden(project_dir: Path, report: dict, *, knowledge_root: Path) -> str:
    directory = _check_active(project_dir, report["workspace"], knowledge_root)
    run_id = uuid4().hex
    return _record(directory, report["workspace"], run_id, topology.golden_rows(report, run_id))


def _read(path: Path, workspace: str) -> dict:
    if path.is_symlink() or not path.is_file() or not RUN_ID.fullmatch(path.stem):
        raise ValueError("Unknown or unsafe topology run")
    data = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or data.get("artifact_type") != VERSION
            or data.get("workspace") != workspace or data.get("scope") != path.parent.name
            or data.get("run") != path.stem or not isinstance(data.get("rows"), dict)
            or not isinstance(data.get("recorded_at"), str)):
        raise ValueError("Invalid topology record or scope")
    for table in data["rows"].values():
        if not isinstance(table, list) or any(
            not isinstance(row, dict) or row.get("workspace", workspace) != workspace
            or row.get("run", path.stem) != path.stem for row in table
        ):
            raise ValueError("Invalid topology rows or scope")
    seen = set()
    for row in data["rows"].get("feedback", []):
        key = (row.get("path"), row.get("origin"))
        if (row.get("rating") not in RATINGS or row.get("origin") not in ORIGINS
                or not isinstance(row.get("path"), str) or key in seen
                or not isinstance(row.get("feedback_id"), str)
                or not RUN_ID.fullmatch(row["feedback_id"])
                or not isinstance(row.get("recorded_at"), str)):
            raise ValueError("Invalid or duplicate feedback")
        datetime.fromisoformat(row["recorded_at"])
        expected = _observation(data, row["path"], row["rating"], row["origin"])
        if row != dict(expected, feedback_id=row["feedback_id"], recorded_at=row["recorded_at"]):
            raise ValueError("Feedback does not match the recorded document")
        seen.add(key)
    return data


def _observation(data, path, rating, origin):
    rows = data["rows"]
    if not rows.get("builds"):
        raise ValueError("Feedback requires a recorded context build")
    selected = [row for row in rows["selected"] if row["path"] == path]
    candidates = selected or [row for row in rows["dropped"] if row["path"] == path]
    if not candidates:
        raise ValueError("Path was not a candidate in this build")
    if (rating == "missing") == bool(selected):
        raise ValueError("Rate selected documents useful/irrelevant and dropped candidates missing")
    if len({(row["source_hash"], row["selection_reason"]) for row in candidates}) != 1:
        raise ValueError("Candidate is ambiguous in this build")
    doc = candidates[0]
    build = rows["builds"][0]
    return {
        "workspace": data["workspace"], "run": data["run"], "path": path,
        "origin": origin, "rating": rating, "source_hash": doc["source_hash"],
        "selection_reason": doc["selection_reason"],
        **({"graph_hash": build["graph_hash"]} if build.get("graph_hash") else {}),
    }


def feedback(state, run_id, path, rating, origin):
    if not RUN_ID.fullmatch(run_id) or rating not in RATINGS or origin not in ORIGINS:
        raise ValueError("Invalid run ID, rating or origin")
    directory = _scope(state.project_dir, state.workspace, state.knowledge_root)
    target = directory / (run_id + ".json")
    if not target.is_file() or target.is_symlink():
        raise ValueError("Unknown or unsafe topology run")
    try:
        with with_advisory_lock(target):
            data = _read(target, state.workspace)
            entry = _observation(data, path, rating, origin)
            ratings = data["rows"].setdefault("feedback", [])
            for prior in ratings:
                if prior["path"] == path and prior["origin"] == origin:
                    if prior["rating"] != rating:
                        raise ValueError("A different rating already exists for this path and origin")
                    return prior
            entry.update(feedback_id=uuid4().hex, recorded_at=_timestamp())
            ratings.append(entry)
            _write(directory, run_id, data)
            return entry
    except LockTimeout as exc:
        raise ValueError("Concurrent feedback in progress. Retry the same rating.") from exc


def history(state, since: date | None = None, until: date | None = None) -> dict:
    """Select complete runs by recording day, retaining subsequent feedback."""
    if since and until and since > until:
        raise ValueError("--since cannot follow --until")
    directory = _scope(state.project_dir, state.workspace, state.knowledge_root)
    rows = defaultdict(list)
    for path in sorted(directory.glob("*.json")):
        data = _read(path, state.workspace)
        day = datetime.fromisoformat(data["recorded_at"]).date()
        if (since and day < since) or (until and day > until):
            continue
        for name, table in data["rows"].items():
            rows[name].extend(table)
    return topology.inventory(rows)
