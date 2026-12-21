# Review context selection with OES

Use a recorded build to answer three questions. Which documents reached the
agent? Which graph matches helped them get there? Which selections did a person
or an agent later flag for review?

## Run the example

Use a source checkout with the [OES CLI](https://github.com/philngt/oes) beside
it. OES must support `recommend-topology` for the last command. From the
contextd checkout with its sample workspace active, run the following in Bash.

```bash
graph=workspaces/default/ontology/consumer-recovery.graph.json
oes=../oes/bin/oes.mjs
task="Investigate ingest-worker lost writes"
python3 scripts/cli.py explain "$task" --oes-graph "$graph" --oes-cli "$oes" --text
python3 scripts/cli.py context "$task" --oes-graph "$graph" --oes-cli "$oes" --record
run=$(python3 -c 'import json; print(json.load(open(".contextd/context/current-task.json"))["topology_run_id"])')
python3 scripts/cli.py feedback --run "$run" --origin agent --rating useful \
  --path workspaces/default/decisions/consumer-write-recovery.md
python3 scripts/cli.py eval --golden --record --oes-graph "$graph" --oes-cli "$oes"
python3 scripts/cli.py topology
python3 scripts/cli.py topology --format recommend --oes-cli "$oes"
```

The example rating is synthetic. In normal use, copy the ID from the build
response before starting the next build. Capture human ratings only when a
person actually supplies them. The origin field records attribution and
provides no authentication.

The example matches the exact ID `ingest-worker`. OES validates the source
and lines 22–23 of the recovery decision. An isolated `retry` in an unrelated
Kafka task is a weak hit. `before` alone is generic. Both appear in
`oes.matches` with `accepted: false` and supply no boost. A matched edge can
still lose a document slot to ranking or a budget.

## What the topology preserves

| Observation | Identity and interpretation |
|---|---|
| ContextBuild | A fresh run ID per recorded invocation. Identical inputs can share a pack hash across runs. Governance status and evaluated rule count stay together. |
| Selected, dropped and static documents | A selected or static document uses its path within the run. Dropped occurrences use ordinals to preserve duplicate paths. Read the lists independently to avoid multiplying rows. |
| Selected workspace knowledge | Resolve the selected node using workspace, Synapse hash and node ID. Preserve the observed lifecycle and freshness. Engine and pack inputs have no implied workspace node. |
| OES citation | Follow the selected document to its graph revision, edge and evidence ID. Bind the locator to the observed source hash, even for a graph without an expected source hash. |
| GoldenResult | Read the fixture's own selected paths, including empty lists. Keep the fixture evaluation date separate from the report timestamp. |
| SemanticMatch and CitationMatch | A matching attempt records its field, strategy, acceptance and term hash. Only accepted seeds can link to citations. |
| QualityFeedback and RouteFeedback | Attribute feedback to the exact build, selected path and source revision. A single rating can be associated with multiple routes. Count each feedback ID once per route. |

## Close the review loop

Rate selected documents `useful` or `irrelevant`. Rate a dropped candidate
`missing` if it should have been selected. Copy its exact path from the
inventory or the original explain trace. A path that never entered the
candidate pool needs a new fixture or a knowledge gap investigation. Retries
with the same run, path, origin and rating are idempotent. A conflicting
second rating from the same origin is rejected. Human and agent observations
remain separate.

`contextd topology` reports counts by build day, drop reasons for reported
omissions and ratings per graph revision, node, edge, strategy and document
revision. A route with an irrelevant rating is marked `check_relevance`. This
association is a lead for investigation. A document may have several
independent reasons for selection.

Use `--since YYYY-MM-DD` and `--until YYYY-MM-DD` to compare inclusive UTC
recording dates. Each cohort retains later feedback about its builds.
Replaying a historical assessment requires saving the exported snapshot.
The needs and inventory formats are directly consumable by OES.

```bash
mkdir -p .contextd/runs/review
python3 scripts/cli.py topology --format needs > .contextd/runs/review/needs.json
python3 scripts/cli.py topology --format inventory > .contextd/runs/review/inventory.json
node ../oes/bin/oes.mjs recommend-topology .contextd/runs/review/needs.json \
  .contextd/runs/review/inventory.json --json
```

Prefer `--format recommend` while new observations are being written. It
derives both inputs from the same in-memory history and invokes OES locally.
Check each returned view status. Views without enough observations can remain
deferred. The following changes to review scope are automatic.

- An irrelevant rating on a cited route expands the route review to include
  the assertion, endpoints, status, source hash and line locator.
- A missing candidate expands the document feedback review to include
  workstream, pack hash, compiled document count and token estimate.
- A failed golden score stays visible. Compare failures with the same fixture
  and graph revision, then add positive and negative regression expectations
  before changing a graph or retrieval rule.

Keep the original graph for comparison. Test a proposed revision with
`eval --golden --oes-graph ... --record`, inspect changed selections and
review the next cohort. The command produces a recommendation for review.
It cannot publish graph changes, silently tune ranking or verify code quality.

## Local history and privacy

History is opt-in for `context --record` and `eval --golden --record`.
Preview, explain and ordinary builds write no topology history. Recording
requires the active workspace and default project output location. Standard
context artifacts still contain the task and selected content.

History under `.contextd/runs/topology/` is scoped by project directory,
resolved knowledge root and workspace. It retains metadata, relative paths,
IDs, hashes, scores and timestamps. Task text and matched terms are hashed.
Document bodies, evidence excerpts and free-form comments are excluded.
Paths and identifiers may still be sensitive, and hashes may be guessable.
Keep exports private. The ignored run directory is excluded from release
packages. Remove local run files when their retention period ends. Neither
the graph nor canonical workspace knowledge depends on them.
