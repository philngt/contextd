# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## Unreleased — Retrieval fixes found by the example workspace

### Fixed

- Queue and worker degradation is classified as an incident. "consumer lag on
  refunds.v1 and DLQ growing" used to be `implement_feature` ("consumer" was
  the only keyword hit), so runbooks were never candidates. New incident
  signals: `lag`, `consumer lag`, `stuck`, `backlog growing`,
  `growing backlog`, `queue depth`, `degraded`. Bare `dlq`, `dead letter` and
  `timeout` stay out because they also name features to build.
- `pack-web-api` 1.2.0 recognises natural REST phrasing: `endpoint(s)`,
  `GET /`, `POST /`, `PUT /`, `PATCH /`, `DELETE /` route to `rest`, and
  `idempotency`, `idempotency key`, `error response`, `error shape` route to
  `api`. Before, only phrases such as "rest api" or `@PostMapping` activated
  the pack, so its retrieval map was unused for most tasks.

### Added

- Linked contracts: contracts linked from selected anchor docs (pack route,
  OES evidence or a task term in the file name; never index files) are added
  after ranking, up to two per build, even below the relevance floor or past
  the contract budget. When `max_docs` is full they displace the lowest-ranked
  plain doc. Traced as `linked_from`, `displaced_by`,
  `displaced_by_linked_contract`, and counted in `budget_report`.
- `example-payments`: `auth-middleware` pattern (routed by `pack-web-api`'s
  `api` component) and six golden fixtures that pin the three fixes; five of
  them fail before this change.

### Changed

- `example-payments` fixture `refund-endpoint-idempotency` now expects the
  three contracts an endpoint must follow (`idempotency-key`, `money-amount`,
  `api-error-shape`) plus `rest-api`. The refund workflow moved to the new
  `partial-refund-business-rules` fixture: with seven docs maximum, the
  endpoint task now spends its slots on the contracts.

## Unreleased — Realistic example workspace

### Added

- `workspaces/example-payments`: a fictional payments platform ("Acme Pay")
  with contracts (`idempotency-key`, `money-amount`, `api-error-shape`,
  `payment-events`), patterns (`kafka-event-processing`, `transactional-outbox`,
  `rest-api`), three ADRs, a refund workflow, a project map with a service doc,
  a requirement and two runbooks. It enables `pack-event-driven` and
  `pack-web-api`, whose retrieval maps route to its pattern and contract files.
- Seven golden fixtures for it, including one off-domain task.
- CI step "Run golden evals for shipped workspaces" and test
  `test_shipped_workspaces_pass_their_golden_eval`. Before this, no CI job ran
  the repo's own golden fixtures; only synthetic fixtures in unit tests.

### Changed

- Release packages ship `workspaces/example-payments/` next to `default/`.
- `.gitignore` keeps `workspaces/example-payments` tracked; other workspaces
  stay ignored.

## Unreleased — Relevance floor and honest gaps

### Fixed

- Off-domain tasks no longer receive unrelated documents. Before, a task the
  workspace had no knowledge of (e.g. "fix kafka consumer retry duplicate" in
  the default workspace) selected 4–5 docs on category priority alone and
  reported no gaps. Referenced docs now need a pack route, OES evidence, a
  lifecycle replacement, or a non-generic task term in their file name or
  opening; others are dropped with `below_relevance_floor`.

### Added

- `retrieval` gap "No workspace knowledge is relevant to this task" when every
  candidate misses the floor, with `task_terms` and `suggested_packs` (inactive
  packs whose keywords match the task).
- Budget reallocation: slots left free under `max_docs` go to strongly matching
  docs that a full category budget dropped (`budget_reallocated`,
  `budget_report.reallocated_docs`).
- `selection_trace[*].relevance` (`basis`, `term_score`, `matched_terms`) and a
  `relevance=` note in `contextd explain --text`.
- Golden fixtures may set `max_referenced_docs`; three `off-domain-*` fixtures
  pin the empty-selection behaviour.

## Unreleased — Runtime compatibility (2026-12)

### Fixed

- Subagent trace hook: Claude Code v2.1.63 renamed the subagent tool from `Task`
  to `Agent`, so `scripts/emit_trace.py` silently wrote no traces. The hook now
  accepts both names, reads wrapped `tool_response` objects, and the shipped
  `.claude/settings.json` matcher is `Agent|Task`.
- MCP server: `_meta` in request params (for example `progressToken`) is treated
  as protocol metadata instead of being rejected as an unsupported argument.

### Changed

- MCP server is dual-era: it serves stateless MCP `2026-07-28` requests
  (per-request `_meta`, `server/discover`, `resultType`, `ttlMs`/`cacheScope`,
  `-32022` for unsupported versions) while keeping the `initialize` handshake for
  `2025-11-25` and `2025-06-18` clients.
- `contextd export --runtime cursor` writes `.cursor/rules/contextd.mdc` (Project
  Rule, `alwaysApply: true`) instead of the legacy `.cursorrules`. An existing
  `.cursorrules` is left untouched and reported.
- CI: GitHub Actions bumped to Node 24 majors (Node 20 was removed from hosted
  runners), OES tests run on Node 24, and Python 3.14 joins the test matrices.

## Unreleased — Decision-first context

- Add an opt-in manifest-v3 decision-first profile with explicit Strategy/Judgment
  and on-demand Foundation/Procedure sections; required constraints stay core.
- Add exact support requests to context/explain, Python builders and MCP context.
- Bind selected content/requests into profiled materialization identities; keep
  unprofiled behavior compatible and expose loaded/deferred selection reasons.
- Upgrade pack-ui-ux to 0.4.0 and add regression/authoring coverage. No live model
  benchmark or autonomous executor is included.

## [Unreleased]

### Fixed — Windows console encoding and keyword matching

- All CLI/MCP entry points now force UTF-8 on stdin/stdout/stderr (`scripts/lib/stdio.py`), fixing crashes on Windows consoles using a legacy codepage (e.g. cp1252) whenever workspace content contains non-ASCII characters (Vietnamese text, arrows, etc.). Previously `contextd context`, `contextd explain`, `contextd check`, and `contextd mcp-server` could raise `UnicodeEncodeError`/`UnicodeDecodeError` mid-run.
- `detect_intent`/`detect_workstream`/`detect_components`/`_score` in `task_context_engine.py` now match keywords on word boundaries instead of raw substrings, fixing false-positive classifications (e.g. `"api"` no longer matches inside `"rapid"`, `"ui"` no longer matches inside `"build"`, `"check"` no longer matches inside `"checkout"`). Punctuation-heavy keywords (`.proto`, `@RestController`) and multi-word/hyphenated keywords (`drift-check`) still match correctly, and Vietnamese keywords keep correct boundaries.
- `detect_intent`/`detect_workstream` now break keyword-score ties deterministically via an explicit precedence order instead of relying on Python dict iteration order.
- Added `intent.classification` (per-axis scores, runner-up, tie-broken flag) to the `contextd_task_context.v1` artifact and surfaced it in `contextd explain --text` output, for debugging classification decisions.
- Added `"debug"` to the `fix_bug` intent keyword list (previously matched only by accident via the `"bug"` substring inside `"debug"`, which the word-boundary fix above no longer allows).

### Added — Production context diagnostics

Added P0 production-readiness diagnostics and context quality tooling:

- New `contextd doctor --format text|json --cwd PATH?` command for config, workspace, active-pack, retrieval-map, schema, adapter-drift, and secret-path diagnostics.
- New `contextd explain "task" --format text|json --workspace NAME? --cwd PATH?` command for deterministic selection trace, selected/dropped docs, gaps, warnings, source hashes, and budget summary.
- `contextd_task_context.v1` artifacts now include optional `budget_report` with deterministic, model-neutral context budget estimates.
- Runtime retrieval now blocks unsafe retrieval-map paths and secret-like files, and redacts suspicious inline secrets before context enters `referenced_docs`.
- Added `docs/context-quality.md` and a `context-quality-degradation` runbook.

### Added — First-class non-code context

`contextd context` now treats product, BA, QC, UX/design, ops, security, and domain-research context as first-class retrieval targets without breaking `contextd_task_context.v1`.

- Added optional `intent.workstream`, `intent.audience`, and `intent.context_goal` fields.
- Added deterministic pack retrieval-map expansion for active pack components.
- Added non-code referenced-doc categories: `product`, `requirement`, `design`, `quality`, and `evidence`.
- Extended evidence source metadata for non-code sources such as documents, interviews, tickets, analytics, regulations, design notes, and incidents.
- Added lightweight templates for requirements, user flows, and research summaries.

### Added — MCP stdio tools adapter

Added a stdlib-only MCP server surface over the existing contextd runtime:

- `contextd mcp-server --knowledge-root PATH --workspace NAME` runs a newline-delimited stdio JSON-RPC server.
- `contextd mcp-config --client claude|cursor|codex|all --knowledge-root PATH --workspace NAME` prints client snippets without mutating client config files.
- Exposed tools: `contextd.resolve`, `contextd.find`, `contextd.context`, `contextd.contract_path`, and `contextd.bundle`.
- MCP calls are adapter-only: deterministic context artifacts and contracts remain canonical; search remains advisory.

### Changed — Installer knowledge root selection

`scripts/install-to-claude.{sh,py}` now use canonical installer terminology:

- `ENGINE_ROOT` = contextd engine repo used for commands/agents/scripts.
- `KNOWLEDGE_ROOT` = canonical root containing `workspaces/`.
- New `--knowledge-root PATH` flag, with `--knowledge-repo PATH` kept as a compatibility alias.
- New `--default-workspace NAME` and `--print-mcp-config CLIENT` flags.
- Non-interactive installs default `knowledge_root` to the engine repo; interactive shell installs can choose current config root, engine repo root, or a custom path.

### Changed — Release and onboarding MCP guidance

Release installer scripts now print next-step guidance for choosing `knowledge_root`, generating MCP client snippets, and installing source-zip Claude slash-command adapters. Onboarding pages now mention the runtime-neutral CLI and MCP adapter alongside Claude slash commands.

### Changed — Rename three verb commands to `verb-contextd` form

Three slash commands were renamed so the verb leads (matches the legacy `use-wiki / update-wiki / rebase-wiki` aliases the installer already migrates):

| Old | New |
|---|---|
| `/contextd-use` | `/use-contextd` |
| `/contextd-update` | `/update-contextd` |
| `/contextd-rebase` | `/rebase-contextd` |

Other `/contextd-*` commands (setup, detect, eval, trace, viz, report, version, upgrade, backup, restore, explain, admin) are unchanged — they are nouns/admin tools and stay as `contextd-{noun}`.

Definition files renamed under `.claude/commands/`; references updated across pipeline docs, top-level docs (CLAUDE.md, README.md, QUICKSTART.md), pack prompt overrides, onboarding HTML (EN + VI), and the `slash-command-naming.md` contract's evidence list. Installer `LEGACY_MAP` values in `scripts/install-to-claude.{sh,py}` now point to the new names so users upgrading from the `wiki-*` era still land on the right command.

### Changed — Intent + trace schema = single source

`templates/run-trace.schema.json` is now the only place that defines stage payload shape. Removed restated JSON examples from:

- `agents/pipeline/task-to-docs-map.md` — replaced inline intent JSON with a pointer to schema + a clarification that **active packs are not persisted on `intent`** (planner reads `workspace.md ## Packs` directly), eliminating the earlier drift where this doc listed a `packs` field but schema.json didn't.
- `agents/pipeline/multi-agent-pipeline.md` — replaced the Stage 1 intent JSON example with a schema pointer.
- `.claude/agents/contextd-planner.md` — replaced the full output JSON example with a "quick recap" pointing to schema `oneOf[0]`.
- `.claude/agents/contextd-context-selector.md` — same treatment for the `02-context` trace block.
- `.claude/agents/contextd-reviewer.md` — same for the `05-review`.

Effect: adding/renaming a field now requires editing one schema file. Examples that used to drift independently across 5 files are gone.

### Changed — Trim `.claude/commands/code-analyze.md` from 506 → 391 lines

Bước 4 (Build snapshot) was duplicating section structure + config-guard logic already defined in `agents/pipeline/code-snapshot-conventions.md` (4.1–4.9 for `variant=code`, 4.A.1–4.A.10 for `variant=agentic-engine`, plus the 4.3.x config-guard sub-steps). Replaced with a variant dispatch table + a config-guard summary, both pointing at the conventions doc for full detail. The unique 4.10 redaction post-pass was preserved.

Other long command files were reviewed but not trimmed — `evidence-{qa,apply,analyze}.md`, `obsidian-ingest.md`, `contextd-setup.md` carry genuine orchestration logic (state-machine transitions, router tables, checkpoint sub-step maps) that isn't duplicated elsewhere.

### Removed — Orphan pipeline stubs

Deleted two migration stubs in `agents/pipeline/` that only existed to redirect historical evidence-snapshot citations:

- `intent-parser.md` — redirected to `task-to-docs-map.md`.
- `evidence-state-rules.md` — redirected to `evidence-lifecycle.md`.

Both stubs were kept for backward-compatibility with the `2026-05-08-engine-bootstrap-wiki-template` evidence snapshot. That snapshot was removed in the `workspaces/default/` trim above, so the stubs serve no purpose. Removed the leftover breadcrumb in `task-to-docs-map.md` that referenced `intent-parser.md`.

`concurrency-notes.md` was kept — it has a legitimate active reference in `observability.md:214`.

### Changed — Single source of truth for engine constraints

`agents/constraints.md` is now the only file that defines engine baseline rule text. Each rule has a stable ID (`engine-no-hardcoded-config`, `engine-no-new-workflow-state`, ...). Other files reference rules by ID instead of restating prose.

- `agents/constraints.md` — added ID prefix convention (`engine-*` / `pack-{name}-*` / `ws-*`) and assigned IDs to all 12 engine baseline rules (3 Architecture, 2 Code, 3 Domain, 4 Knowledge). Reorganized as "Engine Rule Catalog".
- `CLAUDE.md` — removed the 7-bullet "Engine baseline — never" prose list. Replaced with a one-paragraph pointer to `agents/constraints.md` and the conflict format.
- `agents/pipeline/validator-rules.md` Layer 2 self-check — replaced the prose "Constraints to Check" section with rule-ID references (`engine-no-new-workflow-state`, `engine-no-unlisted-transition`, etc.) that load definitions from `agents/constraints.md`.
- Pack `constraints.md` files reviewed — they add stack-specific rules (Kafka topic names, rate-limit values from config, ...) without restating engine baseline rules. No edits needed.

Effect: changing a baseline rule now requires editing only one file. Pack/workspace layers stay additive on top.

### Changed — Trim `workspaces/default/` from 64 → 28 files

Workspace `default` was carrying three roles (seed library + engine-self-documentation + frozen evidence record), causing drift every time the engine changed. Reduced to a single role: seed library of generic platform patterns + contracts that new workspaces can copy.

Removed:
- `workspaces/default/projects/engine/` — entire subtree (services/*.md, THESIS.md, thesis-audit-report.md, knowledge-map.md). The engine spec already lives in `agents/`, `.claude/agents/`, `.claude/commands/`, `scripts/` — duplicating it as workspace content was the main drift source.
- `workspaces/default/decisions/003-self-referential-engine-workspace.md` — ADR that defined the now-removed self-referential role.
- `workspaces/default/platform/patterns/multi-stage-subagent-pipeline.md` — referenced the old 5-stage pipeline (outdated after the plan-reviewer merge).
- `workspaces/default/reports/*.html` + frozen evidence snapshot `evidence/{sources,analysis,qa,applied}/2026-05-08-engine-bootstrap-wiki-template/` — historical artifacts from before the `wiki-template` → `contextd` rebrand.

Kept (the seed library):
- 7 generic platform patterns: citation-rule, evidence-state-machine, secrets-blocklist-gate, redaction-post-pass, askuser-confirm-preview, variant-discriminated-dispatcher, workspace-resolve-step0.
- 8 generic platform contracts: citation-format, evid-id-format, evidence-file-layout, evidence-state-machine-transitions, raw-md-section-structure, slash-command-naming, source-yaml-schema, sub-agent-frontmatter-schema.
- ADRs 001 (agentic-engine variant), 002 (monolithic code-analysis prompts), 004 (pattern-contract pairing).

Updated `workspace.md`, `patterns-index.md`, `evidence/_index.md`, `reports/INDEX.md` to remove "workspace `wiki`" naming and annotate `default` as a seed library, not a self-documenting engine workspace.

Existing `## Source` lines in remaining patterns/contracts still cite the removed evidence ID as textual provenance — this is intentional attribution, not a broken link.

### Changed — Pipeline 5 → 4 stages (merge `contextd-plan-reviewer` into `contextd-context-selector`)

`contextd-plan-reviewer` subagent and its trace stage `03-plan-review` have been removed. The five plan-review checks (planner verify carry-over, pattern/contract in Referenced Docs, component coverage, conflict, gap severity) now run inside `contextd-context-selector`, which now delegates to the canonical `current-task.json` artifact. Selector emits `verdict: APPROVED|BLOCK` (plus `issues[]` + `checks_summary`) in the same `02-context.json` trace block.

Rationale: planner + plan-reviewer were both verifying pattern existence (duplicate work); selector already knew what it had retrieved and what was missing. Merging saves one LLM call per `/use-contextd` task and removes ~150 lines of overlapping spec.

Impact:
- **Subagent deleted**: `.claude/agents/contextd-plan-reviewer.md`. `install-to-claude.{py,sh}` now remove it from existing `~/.claude/agents/` installs.
- **Schema**: `templates/run-trace.schema.json` — `03-plan-review` stage removed from enum + oneOf; `02-context` extended with `verdict` (required), `issues[]`, `checks_summary` fields and `pitfalls` category in `referenced_docs`.
- **Scripts**: `emit_trace.py`, `render_trace.py` no longer reference `contextd-plan-reviewer` / `03-plan-review.json`. Rollup detects BLOCK from `02-context.verdict`.
- **Docs**: `agents/pipeline/{multi-agent-pipeline,README,PIPELINE-VISUAL,observability}.md`, `.claude/commands/{use-contextd,contextd-trace,contextd-eval,README}.md`, `templates/task-scorecard.md` updated to 4-stage pipeline.
- **Workspace evidence/reports under `workspaces/default/`** still reference the old 5-stage layout (historical snapshots); will be reconciled via `/update-contextd` in a follow-up.

### Changed — Rebrand `workspace-wiki` → `contextd`

This release rebrands the project. Project name and slash-command prefix change; the *content* layer (workspace knowledge base, still called "wiki") and several legacy filenames are kept for v0.x compatibility.

#### Project name & branding
- Display name `Workspace Wiki` → `contextd` in README, CLAUDE.md, onboarding HTML (VI + EN), GitHub Pages redirect title, and `/contextd-upgrade` / `/contextd-version` command docs.
- New tagline: *"A scoped context daemon for AI coding agents."*
- Added `## Project Identity` section to CLAUDE.md so agents read the new naming on every turn.
- GitHub repo URLs intentionally **unchanged** in this version — still `tanphuc16797/workspace-wiki`. Repo rename and release tagging under the new name were deferred to a follow-up (completed in a later release).

#### Default workspace rename
- Folder `workspaces/wiki/` → `workspaces/default/` (full git rename — history preserved).
- `.claude/wiki.json` pointer field updated to `"workspace": "default"`.
- `workspaces/default/workspace.md` title updated.
- Evidence `manifest.yaml` + `source.yaml` `workspace` fields updated.
- `scripts/package-release.sh` staging filter updated to keep `workspaces/default/`.

#### Slash command rename (`/wiki-*` → `/contextd-*`)
All 14 engine slash commands now use the `/contextd-*` prefix:

| Old | New |
|---|---|
| `/wiki-setup` | `/contextd-setup` |
| `/wiki-detect` | `/contextd-detect` |
| `/wiki-eval` | `/contextd-eval` |
| `/wiki-trace` | `/contextd-trace` |
| `/wiki-viz` | `/contextd-viz` |
| `/wiki-report` | `/contextd-report` |
| `/wiki-explain` | `/contextd-explain` |
| `/wiki-backup` | `/contextd-backup` |
| `/wiki-restore` | `/contextd-restore` |
| `/wiki-upgrade` | `/contextd-upgrade` |
| `/wiki-version` | `/contextd-version` |
| `/use-wiki` | `/contextd-use` |
| `/update-wiki` | `/contextd-update` |
| `/rebase-wiki` | `/contextd-rebase` |

Command H1 titles rewritten to `# /contextd-{verb} — <descriptive>` so the skill listing no longer shows mismatched "Wiki Setup" / "Wiki Eval" labels.

#### Subagent rename
5 subagents in `.claude/agents/` renamed (file + YAML `name:` field + cross-references):

| Old | New |
|---|---|
| `wiki-planner` | `contextd-planner` |
| `wiki-context-selector` | `contextd-context-selector` |
| `wiki-plan-reviewer` | `contextd-plan-reviewer` |
| `wiki-curator` | `contextd-curator` |
| `wiki-reviewer` | `contextd-reviewer` |

#### Release artifacts (migration window)
`scripts/package-release.sh` and `.github/workflows/release.yml` now emit **both** naming conventions in parallel so existing installer URLs keep working:

- Canonical (new): `contextd-{ver}.zip`, `contextd-latest.zip`
- Legacy alias (same content): `wiki-template-{ver}.zip`, `wiki-template-latest.zip`

`install.sh` / `install.ps1` in releases download `contextd-latest.zip`. `SHA256SUMS.txt` includes both.

#### Installer migration
`scripts/install-to-claude.{sh,py}` automatically clean up legacy installs:

- Removes 14 legacy `~/.claude/commands/wiki-*.md` / `~/.claude/commands/{use,update,rebase}-wiki.md` files after syncing the new `contextd-*.md` equivalents.
- Removes 5 legacy `~/.claude/agents/wiki-*.md` subagent files.
- Prints a migration notice telling users to update any codebase `<cwd>/.claude/wiki.json` field `"workspace": "wiki"` → `"default"`.

#### Onboarding HTML
Download buttons in `onboarding/install.{html,en.html}` now point to `contextd-latest.zip`. Titles, headings, and footer branding switched to `contextd` (with `formerly Workspace Wiki` notes in source comments for traceability).

### Kept (deferred to v1.0)
Legacy filenames are intentionally **not** renamed in v0.x to avoid breaking existing user installs and pointer files:

- `<cwd>/.claude/wiki.json` (per-codebase pointer)
- `~/.claude/wiki-global.json` (global pointer)
- `~/.claude/wiki-install-meta.json` (install metadata)
- `wiki-template/` (zip root folder name inside release artifacts)
- `scripts/lint-wiki.py`, `scripts/check-patterns-index.py`
- The noun **"wiki"** as the term for *content* (contracts, patterns, domain docs under `workspaces/{ws}/`). `contextd` = engine; "wiki" = content. See CLAUDE.md `## Project Identity` for the boundary.

### Migration guide

Existing users upgrading to this version:

1. Pull the latest source (or download the new release artifact under either `contextd-latest.zip` or the legacy `wiki-template-latest.zip` — same file).
2. Re-run `bash scripts/install-to-claude.sh` (or `python scripts/install-to-claude.py`). The installer will:
   - Sync the new `contextd-*` slash commands and subagents into `~/.claude/`.
   - Remove the 14 legacy `wiki-*.md` / `*-wiki.md` command files and 5 legacy `wiki-*.md` subagent files.
   - Print a migration notice.
3. For each codebase whose `<cwd>/.claude/wiki.json` references the old default workspace name, update the field:
   ```diff
   - "workspace": "wiki"
   + "workspace": "default"
   ```
   Or re-run `/switch-workspace default` from inside that codebase.
4. Restart Claude Code so the new slash commands are picked up.

No data migration is required for evidence, contracts, patterns, decisions, or runbooks — the folder is renamed in place by git mv.

---

For history before this rebrand, see [git log](https://github.com/philngt/contextd/commits/main).
