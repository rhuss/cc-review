# Data Model: Inbox Auto Modes

**Date**: 2026-12-16 | **Plan**: [plan.md](plan.md)

## Run mode

The behavior of one inbox run, derived only from its flags.

| Field | Values | Rules |
|---|---|---|
| mode | `tour`, `auto`, `unattended` | no flags: `tour`; `--auto`: `auto`; `--unattended`: `unattended`; both flags: `unattended` (implies the auto-decision); unknown flags are refused exactly as today |
| interactive | boolean | `tour` and `auto` require a person who can answer prompts; a non-interactive `--auto` run prints the plan and stops; `unattended` never prompts |

The collector (`inbox.py`) parses both flags and echoes them in its one-line JSON summary; the command flow trusts that summary and never re-parses arguments.

## Plan

One recorded decision per attention item. Lives only in the conversation of the run; never written to a file, never posted.

| Field | Type | Rules |
|---|---|---|
| item | `{type, number, url}` | every attention item from the report's "Needs your attention" group, exactly once, in report order |
| actions | list of `Review`, `Triage`, `Reply`, `Assess`, `Skip` | from the fixed mapping (contracts/inbox-modes.md); `Skip` is exclusive and carries `skip_reason`; without a local checkout only `Reply` and `Skip` are possible |
| skip_reason | text or absent | present exactly when `Skip`; names the reason (a decision, an uncertain-context note, or a manual-only next step) |
| certainty | `Explicit`, `Inferred`, `Uncertain` | copied from the report, never recomputed; gates auto-posted replies (`Explicit` only) |
| comment_target | collected comment `url` or absent | recorded when the assessment identified the specific comment being answered (Discussions), taken from the snapshot only |

Validation: no attention item is dropped or duplicated; no plan line exists for items outside the attention group; the mapping is exactly the report's next steps (FR-019). The rendered plan line is one line per item in the recorded-choices format (contracts/inbox-modes.md).

## Outcome

The unattended run's record of what happened to one attention item.

| Field | Type | Rules |
|---|---|---|
| item | `{type, number, url}` | every attention item exactly once |
| outcome | `posted`, `needs_attention`, `skipped` | closed vocabulary; every item not acted on is `needs_attention` |
| reason | text | one line; for `needs_attention` it names what the maintainer must decide or check; for `posted` it links the comment; for `skipped` it names the delegated command's own skip |

`skipped` appears only when a delegated command itself skipped an item it was handed (for example an unattended bulk run excluding a PR); an item the plan did not act on is never `skipped`.

## Kill-switch entry

A per-repository configuration value that forbids unattended posting.

| Field | Type | Rules |
|---|---|---|
| repository | `owner/name` | must match the existing repository pattern; the entry applies to the target repository of the run, not the checkout |
| unattended | `never` | the only accepted value; there is no `always` and no global default; absence of the entry means the flag governs |
| source | user config | `~/.cc-review/config.yml` only; project-layer config is never read for this key |

Path in config: `automation.repositories.<owner/name>.unattended`. Checked at startup, before any collection or read, by every unattended entry point (contracts/kill-switch.md).

## Disclosure line

The fixed text appended to comments posted without human approval.

| Field | Value |
|---|---|
| text | `_Source: cc-review unattended run_` |
| placement | final line of the comment, separated by a blank line |
| applied by | `reply.py` post (unattended runs only), `ci.py` finish (local unattended runs only); a follow-up change adds the unattended triage reply path |
| invariants | present in both posting modes; never on interactive posts; never configurable; nothing reads it back; documented in `docs/markers.md` |

## State transitions of a run

```text
collect -> report -> plan -> [confirm] -> hand-offs -> outcomes
```

- `confirm` exists only in `--auto` (one question; Change a choice loops back into per-item questions for named items; Cancel ends the run with the checklist).
- hand-offs run in the fixed order replies, bulk review/triage, issues; a delegated command that stops early ends only that command.
- `--auto` ends with the Follow-ups checklist (Skips and unposted replies); `--unattended` ends with the outcomes report.
- The kill-switch check precedes `collect`; on refusal the run stops before any read.
