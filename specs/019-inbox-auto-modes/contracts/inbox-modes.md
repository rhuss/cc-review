# Contract: Inbox Modes

**Date**: 2026-12-16 | **Plan**: [../plan.md](../plan.md) | **Data model**: [../data-model.md](../data-model.md)

## Flags

| Invocation | Decides the actions | Confirms | Delegated commands run |
|---|---|---|---|
| (none) | the user, per item (tour) | per batch | interactive |
| `--auto` | cc-review | one plan confirmation | interactive |
| `--unattended` | cc-review | nothing | unattended |

`inbox.py` accepts both flags as store_true arguments and echoes them in its summary JSON line; unknown flags are refused exactly as today. `--unattended` implies the auto-decision; giving both flags behaves as unattended. All existing scope flags (`--repo`, `--type`, `--limit`, `--since`) keep their meaning in every mode.

## Mapping (FR-002)

The plan records one action set per attention item, derived only from the item's assessment in the report:

| Assessment (report) | Action |
|---|---|
| A current review request addresses the user | Review |
| Unresolved actionable feedback on the user's own PR | Triage |
| Next step is answering someone | Reply |
| Item is stale (close date or not) | Skip, reason: the decision ("comment before <date> or let it close"); never a reply |
| Acceptance request (Inferred) | Reply in `--auto`; `needs_attention` in `--unattended` |
| Issue in a needs-triage or not-accepted state | Assess in `--auto` only; `needs_attention` in `--unattended` |
| Uncertain, manual-only, or no applicable action | Skip with the reason |

Multi-action combinations stay possible (Reply plus Review or Triage). Without a local checkout of the target repository, actions are Reply or Skip only. In `--unattended`, Triage is always `needs_attention` until the follow-up change that unlocks it (see research R-008); Review hands off because review posts already carry the attribution sentence.

Certainty is copied from the report; only `Explicit` items may receive an auto-posted reply (FR-009). When the assessment identified the specific comment being answered, the plan records that comment's collected `url` as the reply target.

## Plan format (FR-004)

One line per attention item, in report order, in the recorded-choices format:

```markdown
- [PR #109](https://github.com/owner/name/pull/109): Review
- [issue #5125](https://github.com/owner/name/issues/5125): Reply
- [issue #6135](https://github.com/owner/name/issues/6135): Skip (uncertain: check context)
```

No per-item briefings and no notes are collected while building the plan. The report's detail blocks above the plan carry the context.

## Confirmation (FR-005, `--auto` only)

Exactly one question: **Run these**, **Change a choice**, **Cancel**.

- The full plan is in the message text and in the preview of the **Run these** option (the must-see-text rule).
- **Change a choice** re-opens the per-item question only for the items the user names, with full note support (the existing 6e rules); the updated plan is re-shown before the confirmation returns.
- **Cancel** ends the run; the Follow-ups checklist still lists every Skip reason.
- In a non-interactive run there is no question: the plan is printed, nothing is handed off, and the run points at `--unattended` (FR-018).

## Hand-offs (FR-006, FR-008)

On confirmation (`--auto`) or immediately (`--unattended`), in this order:

1. **Replies first**, one at a time: `--auto` invokes `reply <target>` interactively (its own approval per reply); `--unattended` invokes the unattended reply mode (contracts/unattended-reply.md). A reply that fails, is refused, or is abandoned does not stop the run.
2. **Pull requests to bulk**, as one explicit list per command: `review --bulk --prs <list>` (plus `--unattended` in that mode). Triage lists exist only after the gate unlock (research R-008).
3. **Issues one at a time** with the `issue` command: interactively in `--auto`; `issue N --unattended` in that mode.

Where the harness cannot chain a hand-off, print the exact commands as a text hand-off, replies first, exactly as the tour's degradation does today.

## Outcomes report (FR-011, `--unattended` only)

The run's final message lists every attention item exactly once:

```markdown
**Outcomes**

- [issue #5125](https://github.com/owner/name/issues/5125): posted — [comment](https://github.com/owner/name/issues/5125#issuecomment-...)
- [PR #109](https://github.com/owner/name/pull/109): needs attention — review ran, one finding needs a human decision
- [issue #6135](https://github.com/owner/name/issues/6135): needs attention — uncertain: check context
```

Vocabulary is closed: `posted`, `needs attention`, `skipped` (only when a delegated command itself skipped a handed item). Every item not acted on is `needs attention` with its reason.
