# Implementation Plan: Tour Follow-up Notes and Reply Intent

**Branch**: `016-tour-follow-ups-reply-intent` | **Date**: 2026-12-09 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/016-tour-follow-ups-reply-intent/spec.md`

## Summary

The `inbox` guided tour gains notes: one line in the user's own words attached to a per-item choice. A note on Reply becomes the intent handed to `reply` as `--intent` (always the last argument, rest of the invocation verbatim); a note on any other choice is a follow-up, listed in the confirmation and in a closing "Follow-ups" checklist. `reply` gains the `--intent` input, shows it as "Your instructions" before the first draft, checks that it still fits the thread, and never passes it to a shell command or script. Both commands are prompt-driven, so the work is in the command prompts (`inbox.md`, `reply.md`), the three `reply` shims, the string-contract tests, and the user documentation. No script changes.

## Technical Context

**Language/Version**: Markdown command prompts executed by the agent harness; Bash test runner; Python 3.9+ (stdlib `unittest`) for contract tests

**Primary Dependencies**: none new (existing: `jq`, `gh`, `python3`)

**Storage**: N/A; notes live only in the conversation (FR-007)

**Testing**: `make test` (runs `bash tests/run.sh`, which also runs `tests/test_inbox_report.py` and `tests/test_reply.py`)

**Target Platform**: Claude Code, Codex, OpenCode, and the speckit extension (every harness that ships `reply` and `inbox`)

**Project Type**: CLI plugin (agent commands plus helper scripts)

**Performance Goals**: N/A

**Constraints**: `inbox` keeps its read-only boundary and runs no file-writing command of its own; `reply` keeps its tool limits; SKILL.md shims stay under 50 lines and forward all arguments (project CLAUDE.md); no em or en dashes in command prose (existing `test_no_literal_dashes`)

**Scale/Scope**: two command prompts, three shims, three test files, three documentation pages

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

`.specify/memory/constitution.md` is an unfilled template, so it defines no gates. The project rules in `CLAUDE.md` serve as the gate:

| Rule | Status |
|---|---|
| Shims resolve the core directory, pass through all user arguments, stay under 50 lines | Pass: each `reply` shim only adds `--intent TEXT` to its forwarded-argument list (and the Claude Code argument hint) |
| Shims add no review logic | Pass: all parsing and behavior live in `core/commands/reply.md` and `core/commands/inbox.md` |
| Harness-agnostic core | Pass: no harness-specific behavior beyond the existing "Claude Code: Other" examples |

Post-design re-check: unchanged, pass.

## Project Structure

### Documentation (this feature)

```text
specs/016-tour-follow-ups-reply-intent/
├── plan.md              # This file
├── research.md          # Phase 0 decisions
├── data-model.md        # Note, follow-up, intent
├── quickstart.md        # Validation scenarios
├── contracts/
│   ├── inbox-tour-notes.md   # Behavior contract for inbox.md
│   └── reply-intent.md       # CLI contract for reply --intent
├── checklists/requirements.md
└── tasks.md             # Phase 2 output (/speckit-tasks)
```

### Source Code (repository root)

```text
review/core/commands/
├── inbox.md             # Asking during the tour (hint), new "6e. Notes" rules, 6c confirmation and hand-off, 6d, 7 (Follow-ups)
└── reply.md             # Inputs (--intent), argument checks, collect excludes the intent, step 3 (Your instructions, fit check)

review/skills/reply/SKILL.md                 # Claude Code and Codex shim: argument hint, forwarded arguments
review/opencode/command/reply.md             # OpenCode shim: forwarded arguments
speckit/commands/speckit.cc-review.reply.md  # speckit shim: supported arguments

tests/
├── test_inbox_report.py # new TourNotesContract class; existing tour phrases kept
├── test_reply.py        # ReplyCommandContract: intent phrases
└── run.sh               # test_reply_command_shims: every shim forwards --intent

README.md                                    # tour notes, Follow-ups, reply --intent
docs/guide/docs/using/inbox-and-issue.md     # tour steps 3 and 4, end of tour
docs/guide/docs/reference/cli.md             # reply options table
```

**Structure Decision**: Prompt-and-docs change inside the existing `review/` plugin layout. `review/core/scripts/reply.py` and `review/core/scripts/inbox.py` stay unchanged: the intent never reaches a script (FR-017), and notes never leave the conversation (FR-007).

## Complexity Tracking

No violations; nothing to justify.
