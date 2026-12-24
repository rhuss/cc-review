# Implementation Plan: Inbox Decisive Context

**Branch**: `022-inbox-decisive-context` | **Date**: 2026-12-24 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/022-inbox-decisive-context/spec.md`

## Summary

GitHub already returns full texts; `normalize_detail` in the collector shortens them by path. A new pure function decides, on the raw answer and before the shortening, which nodes belong to the decisive window and what the window misses. `normalize_detail` keeps those nodes whole and flags them; `hydrate` records the completeness per item. The command file turns the flag into the reporting, tour and plan rules.

## Technical Context

**Language/Version**: Python 3.9+ (collector, standard library only), Markdown (command file)

**Primary Dependencies**: `gh`, `jq` (both already required)

**Storage**: the private per-run `snapshot.json`, removed at the end of the run

**Testing**: `unittest` through `bash tests/run.sh`, with the fake `gh`

**Target Platform**: Linux and macOS, all three harnesses

**Project Type**: CLI plugin

**Performance Goals**: no additional GitHub request; the window is computed in memory in linear time

**Constraints**: activity limits unchanged; no marker, no configuration; no change to `reply.py`, `assess_issue.py`, `pr_actions.py` or the review, triage and bulk files

**Scale/Scope**: one script, one command file, two test fixtures, three test files, two documentation passages

## Global Constraints

- Human text in the window: whole. Bot text: 1,000 characters (a description: 2,000), inside the window too.
- Outside the window: description 2,000 characters, every other text 1,000.
- No em dash or en dash in any file.

## Constitution Check

**I. Minimal Posted Markers**: PASS. Nothing is posted. The `decisive` field exists only in the local snapshot. The window does not read markers either (FR-010).

Re-check after design: PASS, unchanged.

## Project Structure

### Documentation (this feature)

```text
specs/022-inbox-decisive-context/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── checklists/requirements.md
├── contracts/snapshot.md
├── contracts/command.md
└── tasks.md
```

### Source Code (repository root)

```text
review/core/scripts/inbox.py              window, completeness, whole texts, scope bounds
review/core/commands/inbox.md             reading, assessment, report, tour, plan and coverage rules
tests/test_inbox.py                       collector behavior, both example shapes
tests/test_inbox_report.py                contract of report and tour rules
tests/test_inbox_auto.py                  contract and fixture row of the plan rule
tests/fixtures/inbox-auto-snapshot.json   an item with incomplete decisive text
tests/fixtures/inbox-snapshot*.json       the new fields and bound
README.md, docs/guide/docs/using/inbox-and-issue.md   what is shortened and what is not
```

**Structure Decision**: the window lives in `inbox.py` beside `normalize_detail`, its only consumer.
