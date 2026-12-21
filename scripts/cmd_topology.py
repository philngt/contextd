"""Record explicit document feedback and review OES topology over time."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from lib import contextd_resolver, oes_context, topology, topology_store


def add_commands(sub):
    feedback = sub.add_parser("feedback", help="Rate one recorded document or dropped candidate")
    feedback.add_argument("--run", required=True, help="topology_run_id from context --record")
    feedback.add_argument("--path", required=True, help="Exact knowledge-root-relative candidate path")
    feedback.add_argument("--rating", choices=topology_store.RATINGS, required=True)
    feedback.add_argument("--origin", choices=topology_store.ORIGINS, required=True)
    feedback.set_defaults(func=run)

    review = sub.add_parser("topology", help="Review recorded builds and quality signals")
    review.add_argument("--since", type=date.fromisoformat, help="First UTC recording day (YYYY-MM-DD)")
    review.add_argument("--until", type=date.fromisoformat, help="Last UTC recording day (YYYY-MM-DD)")
    review.add_argument("--format", choices=("review", "inventory", "needs", "recommend"), default="review")
    review.add_argument("--oes-cli", type=Path, help="Trusted OES entrypoint for --format recommend")
    review.set_defaults(func=run)


def _quality(inventory):
    """Keep denominators separate. One rating can be associated with several routes."""
    rows = {s["id"]: s["rows"] for s in inventory["sources"]}
    builds = {b["run"]: b for b in rows["builds"]}
    matches = {(m["run"], m["ordinal"]): m for m in rows["matches"]}
    ratings = {(r["run"], r["feedback_id"]): r for r in rows["feedback"]}
    per_day = defaultdict(Counter)
    for b in builds.values():
        daily = per_day[b["generated_at"][:10]]
        daily["builds"] += 1
        daily["unchecked"] += int(b["rules_evaluated"] == 0)
    for result in rows["golden"]:
        per_day[result["generated_at"][:10]]["golden_" + result["status"]] += 1
    for item in ratings.values():
        day = builds[item["run"]]["generated_at"][:10]
        per_day[day][item["origin"] + "_" + item["rating"]] += 1

    # One rating per route even if the edge cites multiple spans or several
    # matching keywords identify the same node in one document.
    routes = defaultdict(set)
    for route in rows["route-feedback"]:
        run = route["run"]
        match = matches[run, route["ordinal"]]
        key = (route["graph_hash"], route["node_id"], route["edge_id"], match["strategy"],
               route["path"], route["source_hash"])
        routes[key].add((run, route["feedback_id"]))
    signals = []
    for (graph, node, edge, strategy, path, source), ids in sorted(routes.items()):
        counts = Counter(ratings[i]["origin"] + "_" + ratings[i]["rating"] for i in ids)
        signals.append({
            "graph_hash": graph, "node_id": node, "edge_id": edge, "strategy": strategy,
            "path": path, "source_hash": source, "ratings": counts,
            "review": "check_relevance" if any(ratings[i]["rating"] == "irrelevant" for i in ids)
                      else "monitor",
        })
    return {
        "builds": len(builds), "selected": len(rows["selected"]),
        "dropped": len(rows["dropped"]), "feedback": len(ratings),
        "accepted_matches": sum(m["accepted"] for m in matches.values()),
        "rejected_matches": sum(not m["accepted"] for m in matches.values()),
        "by_build_day": dict(sorted(per_day.items())), "routes": signals,
        "missing_by_reason": Counter(r["selection_reason"] for r in ratings.values()
                                     if r["rating"] == "missing"),
    }


def _recommend(inventory, cli):
    request = oes_context.OESRequest(cli=cli)
    command = oes_context.cli_command(request)
    with TemporaryDirectory(prefix="contextd-topology-") as tmp:
        needs_path = Path(tmp) / "needs.json"
        inventory_path = Path(tmp) / "inventory.json"
        needs_path.write_text(json.dumps(topology.needs(inventory)), encoding="utf-8")
        inventory_path.write_text(json.dumps(inventory), encoding="utf-8")
        try:
            proc = subprocess.run(
                command + ["recommend-topology", str(needs_path), str(inventory_path), "--json"],
                capture_output=True, encoding="utf-8", timeout=request.timeout_seconds, check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ValueError("OES topology recommendation timed out") from exc
    try:
        report = json.loads(proc.stdout)
    except ValueError as exc:
        raise ValueError("The selected OES CLI must support recommend-topology --json") from exc
    if (proc.returncode or not isinstance(report, dict) or report.get("passed") is not True
            or report.get("command") != "recommend-topology"
            or not isinstance(report.get("recommendation"), dict)):
        raise ValueError("OES could not recommend a topology. Check the OES version and inventory.")
    return report["recommendation"]


def run(args):
    try:
        state = contextd_resolver.resolve_request()
        if args.command == "feedback":
            value = topology_store.feedback(state, args.run, args.path, args.rating, args.origin)
        elif args.oes_cli and args.format != "recommend":
            raise ValueError("Use --oes-cli with --format recommend")
        else:
            inventory = topology_store.history(state, args.since, args.until)
            if args.format == "needs":
                value = topology.needs(inventory)
            elif args.format == "inventory":
                value = inventory
            else:
                value = {
                    "artifact_type": "contextd_topology_review.v1",
                    "workspace": state.workspace, "quality": _quality(inventory),
                }
                if args.format == "recommend":
                    value["recommendation"] = _recommend(inventory, args.oes_cli)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except (KeyError, TypeError):
        print("Error: Malformed topology history", file=sys.stderr)
        return 1
    print(json.dumps(value, ensure_ascii=False, indent=2))
    return 0
