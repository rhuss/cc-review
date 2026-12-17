# Implementation Plan: Inbox Auto Modes

**Branch**: `019-inbox-auto-modes` | **Date**: 2026-12-16 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/019-inbox-auto-modes/spec.md`

## Summary

Two escalation levels above the interactive inbox tour. `--auto` lets cc-review record the action for every attention item itself, by a fixed mapping from the report's own assessments, and asks exactly one confirmation before handing off to the existing interactive commands. `--unattended` runs the whole sweep with no human: the same plan executes through the existing `--unattended` variants of review, triage and issue, plus a new unattended reply mode that posts only Explicit-certainty replies, each carrying a mandatory `Source:` disclosure line, and the run ends with an outcomes report. A per-repository kill-switch, checked at startup by every unattended entry point, is the only config gate. The feature builds on spec 018 phase 1 (posting modes, the config layer, the disclosure definition and constitution amendment 1.0.1).

## Technical Context

**Language/Version**: Bash (POSIX) and Python 3.9+ for scripts, Markdown command files for the prompt layer, `jq` and `yq` for data handling.

**Primary Dependencies**: `gh` (GitHub API access), `jq`, `yq`, the harness question tool (Claude Code: `AskUserQuestion`), spec 018 phase 1 deliverables (`posting_mode.py`, the local record store, the config layer).

**Storage**: `~/.cc-review/config.yml` (posting mode; the kill-switch joins the same file), local run records under the user's state directory (018's local record), private snapshot directories under `$TMPDIR`.

**Testing**: `tests/run.sh` (command-file contract checks plus suites) and Python suites in `tests/test_*.py` run with `python3 -B`.

**Target Platform**: The `review/` distributable across Claude Code, Codex and OpenCode.

**Project Type**: CLI plugin (harness-agnostic command plugin with prompt-level command files).

**Performance Goals**: Collection unchanged (the existing collector, up to about three minutes); the plan is built from the already-collected snapshot with no re-collection; one extra config lookup per unattended run (the kill-switch check).

**Constraints**: Constitution Principle I (minimal posted markers; the `Source:` line is disclosure under amendment 1.0.1); untrusted snapshot text never enters commands; inbox gains no write authority of its own (hand-offs only); the kill-switch is readable from user config only, never from a project checkout.

**Scale/Scope**: Personally related items only (authored, assigned, mentioned, commented, reviewed, review_requested), default 10 items per type, up to 100.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Principle I (Minimal Posted Markers, v1.0.0) governs this feature in one place: the new `Source:` disclosure line on comments that a local run posts without a human approving the text. Under v1.0.0's letter, `_Source:` lines are listed among markers. This feature therefore depends on spec 018 phase 1's constitution amendment 1.0.1, which separates markers (cc-review's own bookkeeping) from disclosure (reader-facing text telling the reader where content came from). Under the amended constitution the new line is disclosure: it exists to tell the reader that a comment was posted without human approval, nothing reads it back, and it carries no cc-review state. The deviation from v1.0.0's letter is recorded in Complexity Tracking below.

Everything else the feature produces stays local: the plan, the confirmation, the outcomes report and the Follow-ups checklist are conversation text; the kill-switch adds configuration, not posted content. No hidden comments are added anywhere. The disclosure line gains its entry in `docs/markers.md` in the same change, per the constitution's documentation requirement.

**Verdict**: passes, conditional on amendment 1.0.1 landing first (a 018 phase 1 deliverable, sequenced ahead of this feature).

**Re-check after Phase 1 design (2026-12-16)**: the design adds exactly one piece of posted text (the disclosure line), and the contracts pin its invariants: never on interactive posts, never on CI posts, present in both posting modes, documented in `docs/markers.md`. The kill-switch adds user-level config only; the plan and outcomes report are conversation text. Verdict unchanged.

## Project Structure

### Documentation (this feature)

```text
specs/019-inbox-auto-modes/
├── plan.md              # This file (/speckit-plan command output)
├── research.md          # Phase 0 output (/speckit-plan command)
├── data-model.md        # Phase 1 output (/speckit-plan command)
├── quickstart.md        # Phase 1 output (/speckit-plan command)
├── contracts/           # Phase 1 output (/speckit-plan command)
└── tasks.md             # Phase 2 output (/speckit-tasks command - NOT created by /speckit-plan)
```

### Source Code (repository root)

```text
review/
├── core/
│   ├── commands/
│   │   ├── inbox.md          # --auto and --unattended: plan building, confirmation, hand-offs, outcomes
│   │   ├── reply.md          # unattended reply mode (replaces the hard refusal)
│   │   └── unattended.md     # shared contract: kill-switch check, disclosure line, inbox modes
│   ├── scripts/
│   │   ├── inbox.py          # --auto/--unattended argument parsing, echoed in the summary line
│   │   ├── reply.py          # unattended post path appending the Source line
│   │   ├── ci.py             # run-kind gate: Source line only for local unattended runs
│   │   └── posting_mode.py   # new unattended-gate subcommand (kill-switch; 018 phase 1 file)
│   └── templates/
│       └── participant-voice.md   # only if the unattended drafting needs its own guidance
├── config/
│   └── config-template.yml   # automation section documenting the kill-switch
├── skills/inbox/SKILL.md     # unchanged (passes user arguments through)
└── docs/markers.md           # disclosure line entry (018 phase 1 document, same repo root)
tests/
├── test_inbox_auto.py        # flag parsing, mapping and outcome fixtures
├── test_reply_unattended.py  # fail-closed conditions, Source line, kill-switch
└── run.sh                    # new suites wired in
```

**Structure Decision**: The feature extends the existing single-distributable layout. The two command files carry the new flows at the prompt level; the four scripts change where behavior must be deterministic (flag parsing, posting, gating); the skill shims stay unchanged because they already forward all user arguments.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| New `Source:` line on unattended posts (a `_Source:`-family line under constitution v1.0.0) | Readers must see that a comment was posted without any human approving it; the spec's owner made that disclosure a condition for unattended posting (FR-012) | Posting without the line fails the feature's own anti-goal (automation under the user's personal login, silently); nothing reads the line back, so it is disclosure rather than bookkeeping; amendment 1.0.1 (018 phase 1) classifies it as disclosure, and `docs/markers.md` gains its entry in the same change |
