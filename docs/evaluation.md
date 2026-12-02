# Evaluation

contextd evaluation measures context selection quality with golden tasks. It does not run agents, generate code, or judge implementation output.

## Golden Task Fixtures

Fixtures live under:

```text
workspaces/{workspace}/eval/golden-tasks/*.json
```

Template: `templates/golden-task.json`.

Fields:

- `id`: stable fixture id
- `task`: task prompt to classify and retrieve context for
- `workspace`: optional workspace override
- `as_of`: required ISO evaluation date for deterministic lifecycle/freshness
- `packs`: optional pack override for this fixture
- `expected_docs`: path globs that must be selected
- `expected_categories`: categories that must appear
- `forbidden_docs`: path globs that must not be selected
- `expected_gaps`: substrings that must appear in gaps
- `max_referenced_docs`: optional upper bound on selected referenced docs; use
  `0` for off-domain tasks where the workspace has no relevant knowledge and the
  correct output is a gap, not unrelated documents
- `policy_expectation`: expected governance status, usually `ok`

### Negative (off-domain) fixtures

Selection quality includes not selecting anything when nothing is relevant.
Referenced docs must clear a relevance floor: a pack retrieval route, OES
evidence, a lifecycle replacement, or a non-generic task term in the file name
or opening (`RELEVANCE_MIN_TERM_SCORE` in `scripts/lib/context_defaults.py`).
When every candidate falls below it, the artifact carries a `retrieval` gap that
names the task terms and any inactive packs whose keywords match the task.
Fixtures named `off-domain-*` pin that behaviour with `max_referenced_docs: 0`.

## CLI

```bash
contextd eval --golden --workspace default --format json
contextd eval --golden --workspace default --format text --output .contextd/runs/eval.txt
contextd eval --golden --workspace default --as-of 2026-08-20 --format json
```

Eval builds each task context with materialization disabled, runs policy checks through the normal artifact path, then emits `contextd_evaluation_report.v1`.

Each fixture should pin `as_of`. `--as-of` is a migration fallback for older
fixtures that do not yet contain the field. An invalid or missing effective
date is a load error rather than silently using the wall-clock date.

Result files are runtime artifacts. Keep them under `.contextd/runs/` or another ignored path, not in workspace knowledge.

## Shipped workspaces in CI

The repo ships two workspaces with golden fixtures: `default` (contextd's own
seed library) and `example-payments` (a fictional payments platform with REST
and Kafka knowledge). CI runs both suites (`Run golden evals for shipped
workspaces`), and `test_shipped_workspaces_pass_their_golden_eval` fails if any
fixture of either workspace stops passing. A change to ranking, budgets or
keywords therefore has to keep a realistic workspace green, not only the
self-describing `default` one.

## Interpreting Failures

- Missing expected docs usually means retrieval-map, keywords, or category budgeting drifted.
- Forbidden docs selected usually means a path rule is too broad or safety filtering is incomplete.
- Policy expectation mismatch means the context may be valid structurally but violates workspace governance.
- Unexpected gaps mean either the fixture should accept the gap or the workspace/pack source is missing required docs.
