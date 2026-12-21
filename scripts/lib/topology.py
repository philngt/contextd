"""Project retained context builds and golden reports into OES review inputs.

No file reads, prompt text, document bodies, evidence excerpts or free-form
feedback. A build is an observation, not a new source of workspace knowledge.
"""
from __future__ import annotations

import hashlib
from collections import defaultdict
from typing import TYPE_CHECKING

from . import context_payload, synapse_engine
from .contextd_resolver import is_valid_workspace_name

if TYPE_CHECKING:
    from .task_context_engine import BuildResult

Rows = dict[str, list[dict]]


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _identity(workspace: str, run: str) -> dict:
    if not is_valid_workspace_name(workspace) or not isinstance(run, str) or not run.strip():
        raise ValueError("Invalid topology workspace or run")
    return {"workspace": workspace, "run": run}


def _path(path: str, workspace: str | None = None) -> str:
    if (not isinstance(path, str) or "\\" in path or ":" in path
            or any(part in ("", ".", "..") for part in path.split("/"))):
        raise ValueError("Invalid or foreign topology source path")
    if workspace and not path.startswith((f"workspaces/{workspace}/", "packs/", "agents/", "templates/")):
        raise ValueError("Invalid or foreign topology source path")
    return path


def _candidate(identity: dict, item: dict) -> dict:
    return {
        **identity, "path": _path(item["path"], identity["workspace"]),
        "source_hash": item["source_hash"], "category": item["category"],
        "selection_reason": item["selection_reason"], "selection_score": item["selection_score"],
        "oes_score_adjustment": item.get("oes_score_adjustment", 0),
    }


def _cite(rows: Rows, build: dict, doc: dict, citation: dict, accepted: dict) -> None:
    prefix = f"workspaces/{build['workspace']}/"
    path = doc["path"]
    if (not path.startswith(prefix) or citation["source_path"] != path
            or citation["source_hash"] != doc["source_hash"]
            or citation["graph_hash"] != build.get("graph_hash")
            or citation["evidence_check"] != "matched"):
        raise ValueError("Citation does not match the selected source and graph")
    graph = {"graph_hash": citation["graph_hash"]}
    edge = {**graph, "edge_id": citation["edge_id"]}
    rows["assertions"].append({
        **edge, "type": citation["relation"], "assertionStatus": citation["assertion_status"],
        "from": citation["from_node"]["id"], "to": citation["to_node"]["id"],
    })
    # A graph may omit the expected source hash. Keep two observed source
    # versions distinct even if the same graph still validates the same lines.
    version = {**graph, "source_hash": doc["source_hash"]}
    rows["sources"].append({
        **version, "source_id": citation["source_id"], "uri": path.removeprefix(prefix),
    })
    rows["evidence"].append({
        **version, "evidence_id": citation["evidence_id"], "source_id": citation["source_id"],
        "locator": citation["locator"],
    })
    key = {**edge, **version, "workspace": build["workspace"], "run": build["run"],
           "path": path, "evidence_id": citation["evidence_id"]}
    rows["citations"].append({
        **key, "relation": citation["relation"], "evidence_check": citation["evidence_check"],
        "matched_node_ids": list(citation["matched_node_ids"]),
    })
    for node in citation["matched_node_ids"]:
        if node not in accepted:
            raise ValueError("A selected citation has no accepted match for its seed")
        for ordinal in accepted[node]:
            rows["citation-matches"].append({**key, "node_id": node, "ordinal": ordinal})


def build_rows(result: BuildResult, run_id: str) -> Rows:
    """Retain only selected Synapse state, using the build's in-memory snapshot."""
    a, snapshot, trace = result.artifact, result.synapse, result.selection_trace
    workspace = a["workspace"]
    identity = _identity(workspace, run_id)
    documents = a["referenced_docs"]
    synapse_hash = snapshot["synapse_hash"]
    if (snapshot["workspace"] != workspace or synapse_hash != a["synapse"]["synapse_hash"]
            or snapshot["knowledge_root"] != a["knowledge_root"]
            or snapshot["as_of"] != a["synapse"]["as_of"]
            or snapshot["policy_version"] != a["synapse"]["policy_version"]
            or synapse_engine.compute_synapse_hash(snapshot) != synapse_hash
            or a["context_projection"] != context_payload.project_synapse(snapshot, documents)):
        raise ValueError("Topology snapshot does not match the context build")

    budget = a["budget_report"]
    policy = a["governance_report"]
    oes = a.get("oes", {})
    build = {
        **identity, "task_hash": _digest(a["task"]), "generated_at": a["generated_at"],
        "workstream": a["intent"]["workstream"], "pack_hash": a["contextPack"]["sourceHash"],
        "synapse_hash": synapse_hash, "as_of": snapshot["as_of"],
        "compiled_docs": budget["compiled_docs"], "estimated_tokens_total": budget["estimated_tokens_total"],
        "status": policy["status"], "rules_evaluated": policy["summary"]["rules_evaluated"],
        "violations": policy["summary"]["violations"],
    }
    if oes:
        build["graph_hash"] = oes["graph_hash"]
    rows = {name: [] for name in (
        "selected", "dropped", "static", "projection", "nodes", "matches",
        "citations", "assertions", "evidence", "sources", "citation-matches",
    )}
    rows["builds"] = [build]
    accepted = defaultdict(list)
    for ordinal, match in enumerate(oes.get("matches", [])):
        rows["matches"].append({
            **identity, "ordinal": ordinal, "graph_hash": oes["graph_hash"],
            "node_id": match["node_id"], "field": match["field"],
            "strategy": match["strategy"], "accepted": match["accepted"],
            "term_hash": _digest(match["term"]),
        })
        if match["accepted"]:
            accepted[match["node_id"]].append(ordinal)
    for doc in a["static_context"]:
        rows["static"].append({
            **identity, "path": _path(doc["path"], workspace), "source_hash": doc["source_hash"],
        })
    for ordinal, dropped in enumerate(trace["dropped_docs"]):
        rows["dropped"].append({**_candidate(identity, dropped), "ordinal": ordinal})

    nodes = synapse_engine.nodes_by_path(snapshot)
    for doc, item in zip(documents, trace["selected_docs"], strict=True):
        if doc["path"] != item["path"] or doc["source_hash"] != item["source_hash"]:
            raise ValueError("Selection trace does not match retained documents")
        rows["selected"].append(_candidate(identity, item))
        if doc.get("synapse"):
            node = nodes.get(doc["path"])
            if (not node or node["workspace"] != workspace or node["source_hash"] != doc["source_hash"]
                    or context_payload.synapse_state(node) != doc["synapse"]):
                raise ValueError("Selected node does not match the retained snapshot")
            state = {"workspace": workspace, "synapse_hash": synapse_hash,
                     "node_id": node["id"], "path": node["path"]}
            rows["projection"].append({**state, "run": run_id})
            rows["nodes"].append({**state, "lifecycle": node["lifecycle"],
                                  "freshness": node["freshness"], "source_hash": node["source_hash"]})
        for citation in doc.get("oes_evidence", []):
            _cite(rows, build, doc, citation, accepted)
    return rows


def golden_rows(report: dict, run_id: str) -> Rows:
    """Use selected_docs on each scored result. Empty selections still have a result."""
    workspace = report["workspace"]
    identity = _identity(workspace, run_id)
    rows = {"golden": [], "golden-docs": []}
    for result in report["results"]:
        fixture = _path(result["fixture_path"], workspace)
        if (not fixture.startswith(f"workspaces/{workspace}/")
                or result.get("workspace", workspace) != workspace):
            raise ValueError("Golden result belongs to another workspace")
        key = {**identity, "fixture_path": fixture}
        row = {
            **key, "id": result["id"], "task_hash": _digest(result["task"]),
            "as_of": result["as_of"], "generated_at": report["generated_at"], "status": result["status"],
        }
        if result.get("graph_hash"):
            row.update(
                graph_hash=result["graph_hash"], selected_edge_ids=list(result["selected_edge_ids"]),
                matched_edges=len(result["matched_edge_ids"]), selected_edges=len(result["selected_edge_ids"]),
            )
        rows["golden"].append(row)
        for ordinal, path in enumerate(result["selected_docs"]):
            rows["golden-docs"].append({**key, "ordinal": ordinal, "path": _path(path, workspace)})
    return rows


def _schemas() -> dict[str, dict]:
    """All references reuse column names and the full ordered parent key."""
    sources = {}

    def source(name, concept, domain, key, parents=(), **fields):
        entry = {
            "id": name, "concept": concept, "domain": domain,
            "source": f"contextd.topology/v1#{name}", "key": key.split(),
            "fields": fields, "rows": [],
        }
        if parents:
            entry["references"] = [{"to": p, "columns": sources[p]["key"]} for p in parents]
        sources[name] = entry

    build = "workspace run"
    doc = build + " path"
    cite = doc + " graph_hash edge_id evidence_id"
    fixture = build + " fixture_path"
    source("builds", "ContextBuild", "Build", build,
           workspace="workspace", taskHash="task_hash", builtAt="generated_at", workstream="workstream",
           compiledDocs="compiled_docs", estimatedTokens="estimated_tokens_total", packHash="pack_hash",
           buildSnapshot="synapse_hash", buildDate="as_of", buildGraph="graph_hash",
           governanceStatus="status", rulesEvaluated="rules_evaluated", violations="violations")
    source("selected", "SelectedDocument", "Build", doc, ("builds",),
           selectedPath="path", selectedHash="source_hash", selectedCategory="category",
           selectedScore="selection_score", selectionReason="selection_reason",
           selectedBoost="oes_score_adjustment")
    source("dropped", "DroppedCandidate", "Build", build + " ordinal", ("builds",),
           droppedPath="path", droppedHash="source_hash", droppedCategory="category",
           score="selection_score", dropReason="selection_reason", droppedBoost="oes_score_adjustment")
    source("static", "StaticDocument", "Build", doc, ("builds",), staticPath="path", staticHash="source_hash")
    source("nodes", "SynapseNode", "Knowledge", "workspace synapse_hash node_id",
           lifecycle="lifecycle", freshness="freshness", nodePath="path", nodeHash="source_hash")
    source("projection", "SelectedWorkspaceNode", "Build", doc, ("selected", "nodes"),
           nodeId="node_id", synapseHash="synapse_hash")
    source("assertions", "Assertion", "Ontology", "graph_hash edge_id",
           relation="type", assertionStatus="assertionStatus", fromNode="from", toNode="to")
    source("sources", "EvidenceSource", "Ontology", "graph_hash source_id source_hash",
           sourceHash="source_hash", sourceUri="uri")
    source("evidence", "Evidence", "Ontology", "graph_hash evidence_id source_hash", ("sources",),
           locator="locator")
    source("citations", "OESCitation", "Build", cite, ("selected", "assertions", "evidence"),
           evidenceCheck="evidence_check", graphHash="graph_hash", edgeId="edge_id",
           citedRelation="relation", matchedNodes="matched_node_ids")
    source("golden", "GoldenResult", "Evaluation", fixture,
           fixtureId="id", taskHash="task_hash", evaluationDate="as_of", resultStatus="status",
           evaluatedAt="generated_at", evalGraph="graph_hash", selectedEdges="selected_edges",
           matchedEdges="matched_edges", selectedEdgeIds="selected_edge_ids")
    source("golden-docs", "GoldenDocument", "Evaluation", fixture + " ordinal", ("golden",),
           selectedPath="path")
    source("matches", "SemanticMatch", "Build", build + " ordinal", ("builds",),
           matchGraph="graph_hash", matchNode="node_id", matchField="field",
           matchStrategy="strategy", termHash="term_hash", matchAccepted="accepted")
    source("citation-matches", "CitationMatch", "Build", cite + " ordinal", ("citations", "matches"),
           routedNode="node_id", routedHash="source_hash")
    source("feedback", "QualityFeedback", "Evaluation", build + " feedback_id", ("builds",),
           feedbackPath="path", feedbackHash="source_hash", feedbackGraph="graph_hash",
           rating="rating", origin="origin", recordedAt="recorded_at", finalReason="selection_reason")
    source("route-feedback", "RouteFeedback", "Evaluation",
           build + " feedback_id path graph_hash edge_id evidence_id ordinal",
           ("feedback", "citation-matches"), ratedHash="source_hash", ratedNode="node_id")
    return sources


def _route_feedback(rows: Rows) -> list[dict]:
    # Do not attach a rating to other documents or seeds in the same build.
    routes = defaultdict(list)
    for row in rows.get("citation-matches", []):
        routes[row["workspace"], row["run"], row["path"], row["source_hash"]].append(row)
    return [
        {**route, "feedback_id": f["feedback_id"]}
        for f in rows.get("feedback", [])
        for route in routes[f["workspace"], f["run"], f["path"], f["source_hash"]]
        if route["graph_hash"] == f.get("graph_hash", route["graph_hash"])
    ]


def inventory(rows: Rows) -> dict:
    """Normalize repeated immutable observations. Conflicting keys fail closed."""
    sources = _schemas()
    if rows.keys() - sources.keys() or "route-feedback" in rows:
        raise ValueError("Unexpected source in topology history")
    indexes = {}
    workspaces = set()
    for name, source in sources.items():
        key = source["key"]
        references = source.get("references", [])
        columns = set(key).union(source["fields"].values(), *(r["columns"] for r in references))
        indexes[name] = unique = {}
        data = _route_feedback(rows) if name == "route-feedback" else rows.get(name, [])
        for row in data:
            if row.keys() - columns or any(row.get(k) in (None, "") for k in key):
                raise ValueError(f"Unexpected columns or missing identity in {name}")
            if "uri" in row:
                _path(row["uri"])
            if "workspace" in row:
                if not is_valid_workspace_name(row["workspace"]):
                    raise ValueError("Invalid topology workspace")
                workspaces.add(row["workspace"])
                if len(workspaces) > 1:
                    raise ValueError("Cannot combine topology observations across workspaces")
                for column in ("path", "fixture_path"):
                    if column in row:
                        _path(row[column], row["workspace"])
            for ref in references:
                parent = tuple(row.get(k) for k in ref["columns"])
                if parent not in indexes[ref["to"]]:
                    raise ValueError(f"Unmatched topology reference from {name} to {ref['to']}")
            if name == "citation-matches":
                match = indexes["matches"][row["workspace"], row["run"], row["ordinal"]]
                citation = indexes["citations"][tuple(row[k] for k in sources["citations"]["key"])]
                if (match["accepted"] is not True or match["node_id"] != row["node_id"]
                        or row["graph_hash"] != match["graph_hash"]
                        or row["node_id"] not in citation["matched_node_ids"]
                        or row["source_hash"] != citation["source_hash"]):
                    raise ValueError("Invalid semantic route in topology history")
            identity = tuple(row[k] for k in key)
            if unique.setdefault(identity, row) != row:
                raise ValueError(f"Conflicting topology rows in {name}")
        source["rows"] = list(unique.values())
    return {"apiVersion": "oes.inventory/v1", "sources": list(sources.values())}


def needs(observations: dict | None = None) -> dict:
    """Questions that can be checked using only the exported observations."""
    questions = []
    rows = {s["id"]: s["rows"] for s in (observations or {}).get("sources", [])}
    ratings = {r["feedback_id"]: r["rating"] for r in rows.get("feedback", [])}
    investigate_route = any(
        ratings[row["feedback_id"]] == "irrelevant" for row in rows.get("route-feedback", [])
    )
    investigate_drops = "missing" in ratings.values()

    def ask(name, subject, question, rule, lookup, lists=""):
        requires = {term: "lookup" for term in lookup.split()}
        requires.update({term: "list" for term in lists.split()})
        questions.append({
            "id": name, "question": question, "owner": "Context maintainer",
            "subject": subject, "requires": requires, "rule": rule,
        })

    ask("selection", "ContextBuild", "Which documents were selected or dropped for each build?",
        "Keep empty builds. Preserve each path/hash pair and each dropped occurrence separately.",
        "taskHash workspace builtAt",
        "selectedPath selectedHash droppedPath dropReason staticPath staticHash")
    ask("memory", "SelectedWorkspaceNode", "What was the selected node's state at build time?",
        "Use the retained snapshot. Unknown freshness does not imply staleness.",
        "taskHash nodeId synapseHash lifecycle freshness")
    ask("evidence", "OESCitation", "Which assertion and source lines support a selected document?",
        "Use the cited source revision and retain the assertion status. Count only selected copies.",
        "taskHash selectedPath relation fromNode toNode assertionStatus sourceHash locator")
    ask("policy", "ContextBuild", "How many rules were evaluated and what was the governance result?",
        "Keep builds with zero evaluated rules separate from checked builds.",
        "taskHash governanceStatus rulesEvaluated violations")
    ask("golden", "GoldenResult", "Did the selected documents meet the fixture expectations?",
        "Read each result's own list, including empty selections. Exclude fixture load failures.",
        "fixtureId taskHash evaluationDate resultStatus", "selectedPath")
    ask("matches", "SemanticMatch", "Why was a semantic seed accepted or rejected?",
        "Keep each attempted match, including rejected terms, scoped to its build and graph.",
        "taskHash matchGraph matchNode matchField matchStrategy termHash matchAccepted")
    # A negative observation changes the information needed for the next
    # review, without rewriting an assertion or learning from an unverified label.
    ask("feedback", "QualityFeedback",
        "Which workstreams, packs and budgets accompany reported omissions?" if investigate_drops
        else "Which document revisions received quality feedback?",
        "Separate missing documents from irrelevant selections and human ratings from agent ratings.",
        "taskHash feedbackPath feedbackHash finalReason rating origin recordedAt"
        + (" workstream packHash compiledDocs estimatedTokens" if investigate_drops else ""))
    ask("route-feedback", "RouteFeedback",
        "Which assertion and source span should be reviewed for a reported irrelevant route?"
        if investigate_route else "Which rated documents were reached by each semantic route?",
        "Only match the same build, path and source revision. Count a rating once per feedback ID "
        "across routes. Co-occurrence alone does not attribute blame to any route.",
        "rating origin feedbackPath matchStrategy matchNode termHash edgeId"
        + (" assertionStatus fromNode toNode relation sourceHash locator" if investigate_route else ""))
    return {
        "apiVersion": "oes.needs/v1",
        "decision": "Review retrieval routes, evidence and policy coverage before changing topology.",
        "needs": questions,
    }
