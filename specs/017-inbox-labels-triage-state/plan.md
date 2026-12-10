# Implementation Plan: Inbox Labels and Triage State

**Branch**: `017-inbox-labels-triage-state` | **Date**: 2026-12-09 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/017-inbox-labels-triage-state/spec.md`

## Summary

The inbox collector records label facts (item labels with the date and account that added each, a PR's linked closing issues with their labels, the repository's label set, and the viewer's permission level) inside the existing per-item query plus one to five repository requests per run. It derives nothing. `inbox.md` gains the interpretation: a once-per-run acceptance-step inference, a short triage state per item, the stale close date rule (bot comment within 60 seconds before the label, UTC date), new attention rows for the user's own items, display rules, and the briefing inputs. Approach A from brainstorm #22: facts from the collector, judgment in the prompt.

## Technical Context

**Language/Version**: Python 3.9+ (collector), Markdown (command prompt)

**Primary Dependencies**: `gh` CLI (GraphQL API), standard library only

**Storage**: Private temporary snapshot directory (unchanged)

**Testing**: `unittest` via `python3 -B tests/test_inbox.py` and `tests/test_inbox_report.py`, wired into `bash tests/run.sh`

**Target Platform**: macOS and Linux shells used by Claude Code, Codex and OpenCode

**Project Type**: Agent plugin (prompt commands plus helper scripts)

**Performance Goals**: No additional request per item; at most five additional requests per run (SC-004); detail collection keeps its shared 120-second deadline

**Constraints**: Read-only (no label writes); untrusted repository text; no project label names in core (SC-006); snapshot schema stays version 1 (additive)

**Scale/Scope**: Up to 100 items per type; up to 500 repository labels; 20 labels and 20 label events per item; 10 linked issues per PR

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

`.specify/memory/constitution.md` is the unfilled template, so there are no ratified principles to check. The project guidelines in `CLAUDE.md` apply instead:

| Guideline | Status |
|---|---|
| Harness-agnostic core under `review/core/`; shims add no logic | Pass: changes are confined to `core/scripts/inbox.py` and `core/commands/inbox.md`; no shim changes |
| Bash/Python with `jq`/`yq`, no new dependencies | Pass: standard library only |
| Read-only inbox boundary (spec 006/012) | Pass: only GraphQL reads; FR-018 |

Post-design re-check: Pass (no new files outside core scripts, commands, tests and docs).

## Project Structure

### Documentation (this feature)

```text
specs/017-inbox-labels-triage-state/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── snapshot.md
│   └── report.md
└── tasks.md            # created by /speckit-tasks
```

### Source Code (repository root)

```text
review/core/scripts/inbox.py          # detail query, repository query, label join, linked issues, bounds
review/core/commands/inbox.md         # sections 2, 3, 4 and 6b rules
tests/test_inbox.py                   # collector behavior (fake gh answers InboxRepository)
tests/test_inbox_report.py            # report contract and SC-006
tests/fixtures/inbox-snapshot.json    # gains labels, linked issues, repository_context, items #120 and #121
tests/fixtures/inbox-snapshot-empty.json  # gains an empty repository_context and the new bounds
README.md                             # one sentence on triage state in the inbox section
```

**Structure Decision**: Single project; the change touches one collector script, one command prompt, their tests and fixture, and the README.

## Design

### Collector (`inbox.py`)

1. **Detail query** (`detail_query`): add `labels(first: 20)` with `totalCount`, `pageInfo` and `nodes { name description }` to the common fields; add `labelEvents: timelineItems(itemTypes: [LABELED_EVENT], last: 20)` with `createdAt actor { login __typename } label { name }` for issues and PRs; add `linkedIssues: closingIssuesReferences(first: 10)` with `number url repository { nameWithOwner } labels(first: 20) {...}` for PRs. Constants: `LABELS_PER_ITEM = 20`, `LABEL_EVENTS_PER_ITEM = 20`, `LINKED_ISSUES_PER_PR = 10`, `REPOSITORY_LABELS_PER_PAGE = 100`, `REPOSITORY_LABEL_PAGES = 5`; query bounds and `detail_bounds` are built from them.
2. **Normalization** (`normalize_detail`): add `labels`, `labelEvents`, `linkedIssues` to the checked connection names so truncation and missing metadata produce warnings through the existing code path.
3. **Label facts** (new `attach_label_facts(entry, detail, repository)`): after `normalize_detail`, pop the three raw connections from `detail` and set `labels`, `labels_complete`, `label_events_complete` (and `linked_issues`, `linked_issues_complete` for PRs) per [data-model.md](data-model.md). Most recent event per exact label name; `null` event fields when none. Skip malformed nodes with a warning. Runs inside `hydrate` on the success path only.
4. **Repository context** (new `collect_repository_context(github, repository)`): named query `InboxRepository` with `$owner`, `$name`, `$cursor`; up to five pages of 100 labels ordered by name; `viewerPermission` from the first page, validated against the enum (`ADMIN`, `MAINTAIN`, `WRITE`, `TRIAGE`, `MODERATE`, `READ`). Label facts never make an item's `context_complete` false; their warnings stay in the coverage account. Any `InboxError` or malformed response yields a `repository: ...` warning and a partial or empty context, never a failed run. Called in `collect` after identity, stored as `snapshot["repository_context"]`.
5. **Scope**: `detail_bounds` gains `labels`, `label_events`, `linked_issues`, `repository_labels`.

### Command (`inbox.md`)

Per [contracts/report.md](contracts/report.md): section 2 documents the new fields; section 3 gets a "Labels and triage state" subsection with the acceptance-step inference, triage state, stale close date rule, commented-since rule, write-access mapping and untrusted-text rule, plus four table rows; section 4 adds the header line, the `Triage state:` line in the detail block template, the brief-list rule and coverage items; section 6b adds the briefing inputs (acceptance result, permission level, labels with dates, linked issues) and the untrusted-label reminder.

### Tests

- `test_inbox.py`: extend the fake `gh` with `InboxRepository` (fixture key `repository_labels`, with pages and errors); tests for query fields per kind, label join (most recent event, re-added label, missing event, deleted label event ignored, Discussion `null`s), linked issues (same/other repository, truncation), repository context (single page, five-page cap with `labels_complete: false`, failure as warning, invalid permission), bounds in scope, sanitization of label text, request count (one detail request per item, repository requests at most five).
- `test_inbox_report.py`: contract assertions for each documented rule; SC-006 grep over `inbox.md` and `inbox.py`; fixture checks that labeled items, linked issues and `repository_context` are present.

## Sequencing

Brainstorm #21 (inbox decisive context) also edits `detail_query`, `normalize_detail` and the 6b briefing prompt. Whichever lands second rebases onto the first; both are additive.

## Complexity Tracking

No violations.
