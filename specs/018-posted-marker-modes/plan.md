# Implementation Plan: Posted Marker Modes

**Branch**: `018-posted-marker-modes` | **Date**: 2026-12-16 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/018-posted-marker-modes/spec.md`

## Summary

cc-review gets two posting modes. Marker-free (the default for local runs) posts no hidden text and keeps cc-review's state in a local record per target repository; marker mode (always in CI) posts only one-line markers that some reader uses. Approach A from brainstorm #26: one resolver decides the mode (`posting_mode.py`), one store keeps local state in both modes (`local_record.py`), and each posting path asks both what to append and what to remember. Delivery follows three phases: (1) mode, configuration, local record, `issue`, `issue --bulk`, `issue --unattended`, `reply`, the constitution amendment and `docs/markers.md`; (2) review; (3) triage, bulk review and triage, and the CI trims. The per-marker decisions are in [research.md](research.md) R10, confirmed by the maintainer on 2026-12-16.

## Technical Context

**Language/Version**: Python 3.9+ (scripts), Bash (helpers and tests), Markdown (command prompts)

**Primary Dependencies**: `gh` CLI (REST and GraphQL), `yq` (YAML), `jq`; standard library only in Python

**Storage**: local record JSON files under `${XDG_STATE_HOME:-~/.local/state}/cc-review/records/<host>/<owner>/<name>/<login>.json`; posting settings in `~/.cc-review/config.yml`; existing run state unchanged

**Testing**: `unittest` suites run as `python3 -B tests/test_*.py`, wired into `bash tests/run.sh`, plus contract tests in `tests/run.sh` that pin command text

**Target Platform**: macOS and Linux shells used by Claude Code, Codex and OpenCode; GitHub Actions for CI

**Project Type**: Agent plugin (prompt commands plus helper scripts)

**Performance Goals**: at most one extra GitHub request per posted item (the `createdAt` text match runs only when an attempt is unsettled); mode resolution without network access

**Constraints**: no marker in marker-free output (SC-001); posted text equals the approved text byte for byte after the existing normalization; untrusted issue and thread text never reaches a shell literal; record writes are atomic and locked; harness shims stay under 50 lines and add no logic

**Scale/Scope**: records of thousands of items per repository stay in the order of megabytes (assumption in spec); 9 scripts, 8 commands, 2 new scripts, 2 new test suites, 1 new document

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Constitution v1.0.0, Principle I (Minimal Posted Markers) and Governance:

| Rule | Status |
|---|---|
| New features MUST NOT add markers | Pass: no new marker. The review line of phase 2 merges three existing markers into one (a shrink), and the CI result line absorbs an unnamed existing line. |
| Existing markers MAY stay until a spec removes, shrinks or replaces them | Pass: this spec does exactly that, per R10. |
| A change that needs state on GitHub designs a marker-free alternative first, with pros and cons and the maintainer's explicit approval | Pass: every marker has a marker-free alternative (the local record); R10 lists readers, effect and decision; confirmed by the maintainer on 2026-12-16. |
| One marker document lists every marker; a change that alters a marker updates it in the same change | Pass: `docs/markers.md` lands in phase 1 with the full inventory and is updated in phases 2 and 3; a contract test checks completeness. |
| Amendments go through `/speckit-constitution` with explicit approval and a version bump | Pass: amendment 1.0.1 (definition of markers versus disclosure) is a phase 1 task run through `/speckit-constitution`. Until it lands, `_Source:` lines and the attribution sentence count as pre-existing markers that may stay, so nothing in this plan conflicts with v1.0.0. |

`CLAUDE.md` guidelines: core changes stay under `review/core/`; shims only forward the new flags (they already pass all arguments through); no new dependency beyond `yq`, which `ci.py` already uses.

Post-design re-check: Pass. The design adds no marker, documents all of them, and the marker-free path posts none.

## Project Structure

### Documentation (this feature)

```text
specs/018-posted-marker-modes/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── posting-mode.md      # settings, flags, resolver CLI, first line, errors, CI
│   ├── local-record.md      # file layout, schema, API and CLI, damage handling
│   └── posted-text.md       # exact posted text per command and mode, marker grammar
└── tasks.md                 # created by /speckit-tasks
```

### Source Code (repository root)

```text
review/core/scripts/posting_mode.py        # NEW: resolve mode, header line, still-posts table (phase 1)
review/core/scripts/local_record.py        # NEW: record store, attempts, posts, assessments (phase 1; reviews phase 2; threads phase 3)
review/core/scripts/assessment.py          # render per mode, bare marker, no payload (phase 1)
review/core/scripts/assess_issue.py        # adds viewerPermission to the collector query (phase 1)
review/core/scripts/issue_bulk.py          # no run marker, local record, createdAt match, recorded mode (phase 1)
review/core/scripts/reply.py               # posts recorded in the local record, handed-over assessment (phase 1)
review/core/scripts/ci.py                  # local-run path without status and result markers; CI notice (phase 1); trims (phase 3)
review/core/scripts/review_draft.py        # one-line review marker (phase 2)
review/core/scripts/review_scope.py        # baseline from local record and new line, old formats still read (phase 2)
review/core/scripts/post-review.sh         # dedup through local record (phase 2)
review/core/scripts/pr_actions.py          # reads new line and old markers (phase 2)
review/core/scripts/bulk-select.sh         # same (phase 2)
review/core/scripts/reviewer_activity.py   # owned_root reads new line; reply ids instead of activity marker (phases 2, 3)
review/core/scripts/reviewer_summary.py    # summary id from local record (phase 3)
review/core/scripts/bulk-apply.sh          # posts through local record, no signatures (phase 3)
review/core/scripts/triage_preview.py      # still strips old signatures (phase 3)
review/core/scripts/triage-state.sh        # moves to the local record (phase 3)
review/core/commands/issue.md              # header, mode-specific render and hand-off (phase 1)
review/core/commands/issue-bulk.md         # header, mode recorded, resume text (phase 1)
review/core/commands/reply.md              # header, hidden-block wording per mode (phase 1)
review/core/commands/unattended.md         # resolves mode for the issue path (phase 1)
review/core/commands/init.md               # asks for the mode, writes the user config (phase 1)
review/core/commands/review.md             # header with still-posts line (phase 1); conversion (phase 2)
review/core/commands/triage.md             # header with still-posts line (phase 1); conversion (phase 3)
review/core/commands/bulk.md               # header with still-posts line (phase 1); conversion (phases 2, 3)
review/core/templates/issue-assessment.md  # describes the trimmed block (phase 1)
review/config/config-template.yml          # commented posting section, user config only (phase 1)
.specify/memory/constitution.md            # 1.0.1 via /speckit-constitution (phase 1)
docs/markers.md                            # NEW marker document (phase 1, updated in 2 and 3)
README.md, docs/CI.md, docs/guide/docs/using/*.md   # mode, costs, stale "### Assessment" text
tests/test_posting_mode.py                 # NEW
tests/test_local_record.py                 # NEW
tests/test_assessment.py, test_issue_bulk.py, test_issue_assessment.py, test_reply.py, test_ci.py   # updated pins (phase 1)
tests/test_review_scope.py, test_review_draft.py, test_pr_actions.py, test_review_continuity.py   # phase 2
tests/test_reviewer_summary.py, test_triage_preview.py   # phase 3
tests/run.sh                               # wiring, header contract per command, markers.md completeness
```

**Structure Decision**: single project; the engine stays harness-agnostic under `review/core/`, two new scripts follow the existing `run_state.py` and `reviewer_activity.py` patterns, and docs live in `docs/`.

## Design

### Phase 1: modes, local record, issue and reply

1. **Resolver** (`posting_mode.py`, [contracts/posting-mode.md](contracts/posting-mode.md)): reads `posting.mode` and `posting.repositories` from `~/.cc-review/config.yml` with `yq -o=json`; precedence flag, repository, global, default; validates values; warns about `posting` keys in the project config or the command's `--config` file (bundled profiles carry none, pinned by a test); prints the JSON line with `header` and `still_posts`. No network call. The CLI exits 2 on an unknown value and 1 on an unreadable user config, and the command stops before anything is posted.
2. **Local record** (`local_record.py`, [contracts/local-record.md](contracts/local-record.md)): load (damaged means missing, reported once), `begin`, `finish`, `settle` (text match with `createdAt >= started_at - 120 s`), `settle_by_user`, `retry`, `posted`, `assessment`, `put_assessment`; flock plus atomic replace; damaged files moved aside on the next write. An attempt that neither the record nor the text match settles is `unsettled`: interactive commands ask the user, unattended runs skip and report (FR-010).
3. **Issue comment** (`assessment.py`): `render --mode --assessment-marker`; marker-free returns the reply; marker mode returns the reply, the trimmed `<details>` block and the bare marker line when the poster counts ([contracts/posted-text.md](contracts/posted-text.md)). `validate` and `repair` unchanged. `ci.py` calls the same function.
4. **Single `issue`** (`issue.md`, `assess_issue.py`): step 1 resolves the mode and prints the header; the collector adds `viewerPermission`; step 5 renders for the mode, writes `assessment.json` for the hand-off, and passes `--markers`/`--no-markers` and `--assessment-file` to `reply`.
5. **`reply`** (`reply.md`, `reply.py`): prints the header; `collect` copies the assessment file next to the draft; `post` keeps its in-run attempt logic, then also checks the local record for an unsettled attempt with the same body hash, and on success writes the post and, for a hand-off, the assessment to the local record. The approval text names the hidden line only when the draft carries one.
6. **`issue --bulk`** (`issue_bulk.py`, `issue-bulk.md`): `validate` accepts `--markers`/`--no-markers`; `issue-bulk.md` resolves the mode once and passes it to `start --posting-mode`, which stores it as `options.posting_mode`; resume reuses it. `render` drops the run marker; `cmd_post` calls `begin` before the POST and `finish` after it; `recheck_verdict` and `without_own_comment` use the item's recorded attempt and comment id, with the `createdAt` match for an unsettled attempt (the GraphQL comment fields gain `createdAt` and `databaseId`). `classify` counts old and new assessment markers by maintainers or bots and local assessments.
7. **`issue --unattended`** (`unattended.md`, `ci.py`): `prepare` and `finish` accept `--mode`; outside `GITHUB_ACTIONS` they skip the status comment and result marker, use the local record for "already assessed" (fingerprint) and for the post, render like `issue` (in marker mode with the assessment marker only for `viewerPermission` TRIAGE or higher), and skip and report an unsettled earlier attempt instead of asking. Under `GITHUB_ACTIONS` the argument is ignored and the step summary states it.
8. **Unconverted commands** (`review.md`, `triage.md`, `bulk.md`): step 1 runs the resolver with `--command` and prints its header, which in marker-free mode names the markers the command still posts (FR-025). No other change.
9. **Setup** (`init.md`): after the reviewer and test sections, one question "How should cc-review post on GitHub?" with the two modes explained in one sentence each (marker-free recommended); writes `posting.mode` into `~/.cc-review/config.yml` with `yq` (creating the file with mode 0600 if missing, keeping other keys); on re-run the current value is the default answer.
10. **Docs and governance**: `/speckit-constitution` amendment 1.0.1; `docs/markers.md` with all 14 R10 entries plus the "not markers" section; README configuration section (setting, override, flags, costs of marker-free mode per FR-016, record location and the cost of deleting it per FR-009a); stale `### Assessment` text fixed in `issue.md`, `assessment.py`, the guide page and `docs/CI.md`.

### Phase 2: review

`review_draft.py` writes the single line `<!-- cc-review:run-id:<id> base=<oid> cov=<key> parent=<run>[ incomplete] -->` in marker mode and nothing in marker-free mode. `post-review.sh` deduplicates through the local record (`begin`/`finish`/`settle`), keeping the old FOUND check for markers already posted. Readers (`review_scope.py`, `pr_actions.py`, `bulk-select.sh`, `reviewer_activity.owned_root`) accept the new line and the old three markers; `review_scope.select_baseline` also reads `reviews.<pr>` from the local record and takes the most recent review (FR-010a), and without either it reviews the whole PR and says why (FR-015). Continuation replies drop their marker; `review.md` retry dedup uses the local record. `still_posts` loses the review entries.

### Phase 3: triage, bulk and CI trims

Triage replies, deferred replies, reviewer replies and the triage summary carry no marker in either mode. Own replies and handled threads move from `.cc-review/.triage-state.json` and the bulk `actions` maps into `threads.<pr>` in the local record (read once from the old file for migration). The rule "never resolve a thread without a signed reply" becomes "without a reply recorded by this triage" (FR-014); without a record, own threads come from authorship (spec assumption, #21 B). `reviewer_activity.fingerprint` drops own replies by the reply ids in its cache instead of by marker. `ci.py` drops `run_id` from the status JSON, folds the thread digest into the result line, and stops writing the result marker into fix commit messages. `still_posts` becomes empty, and FR-025's header note disappears.

## Testing Strategy

- **Unit**: `test_posting_mode.py` (precedence, case-insensitive repository match, unknown values in each level and in the flag, warnings for project config, profile and `--config`, header strings, CI override); `test_local_record.py` (create, lock, atomic write, damaged file treated as missing and moved aside, begin/finish/settle with fake comment lists, assessments, two logins kept apart).
- **Posting paths**: `test_assessment.py` pins both layouts and the absence of the payload; `test_issue_bulk.py` replaces the run-marker crash tests with record-plus-createdAt tests at the three interruption points (SC-003) and adds mode recorded on resume; `test_reply.py` pins the record writes and the hand-off with each mode; `test_ci.py` pins the local-run path and the CI notice; `test_issue_assessment.py` allows the extended query.
- **Contracts** (`tests/run.sh`): each posting command prints the resolver `header` first; `docs/markers.md` lists every marker string found in `review/core` (SC-004); marker-free fixtures contain no `<!--` from cc-review (SC-001).
- **Live**: [quickstart.md](quickstart.md) on a test repository.

## Complexity Tracking

No violations.
