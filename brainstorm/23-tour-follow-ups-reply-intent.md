# Brainstorm: Tour Follow-up Notes and Reply Intent

**Date:** 2026-12-09
**Status:** spec-created (specs/016-tour-follow-ups-reply-intent, branch 016-tour-follow-ups-reply-intent)
**Related:** #14 (inbox-tour-orchestration, spec 012), #20 (reply-command, spec 015), #21 (inbox-decisive-context), #22 (inbox-labels-triage-state), #24 (inbox-run-context-budget)

## Problem Framing

An inbox tour on ai-openshell/openshell (2026-12-09) hit two gaps that neither the current actions nor `reply` covers.

**No action fits.** The user's issue #6135 had been accepted, and the next step was to open a README PR the user had already prepared. The tour offers Assess (the `issue` command), Reply or Skip for an issue, and none of them opens a PR. The user chose Skip and asked to do the PR "after our run". The tour had nowhere to record that. The follow-up lived only in the conversation, and section 6d recommends clearing the conversation after a batch that launched a bulk run, so the note would be lost.

**Intent gets lost at the reply hand-off.** On the user's issue #5125, the user stated what to say during the briefing: the issue is still relevant, ask a named maintainer (@elezar) for acceptance, offer to send the PR. The assistant then drafted a comment inside the tour, outside any rule. Under the current hand-off, `reply` gets only the target, so the user has to restate the same intent when `reply` starts drafting.

"Intent" here means what the user tells the tour a reply should say, in the user's own words, without writing the comment. `reply` writes the comment from it.

**Success:** every decision the user makes during the tour, including "do this later" and "say this", reaches the place where it is carried out, and nothing gives `inbox` authoring or write authority.

**Anti-goals:** `inbox` drafting comments or posting; text derived from untrusted thread content flowing into a draft as if the user wrote it; a growing to-do system inside cc-review.

## Current Behavior

- `review/core/commands/inbox.md` section 6c: issue choices are Assess, Reply or Skip. Replies are handed off as `reply <item url>`, and the hand-off says "Hand over only the target's identity and never draft text". Spec 015 FR-021 states the same rule ("`inbox` passes no draft text").
- Section 6d: after a bulk run or an issue assessment the tour ends, cleans up and recommends `/clear` or a new session. Section 7 removes the snapshot directory. Nothing records follow-ups.
- "Asking during the tour" uses the question tool with fixed options. Claude Code's `AskUserQuestion` always adds a free-text "Other", which replaces the option buttons.
- `inbox` may run no file-writing command of its own (`inbox.md` Boundaries).
- `review/core/commands/reply.md` inputs: `--draft-file PATH` ("Start from this draft and keep its voice (the issue hand-off uses it)") and `--since TIME`. Nothing carries a user instruction without a draft, and `reply` stops on any unknown flag.
- `brainstorm/attic/20-reply-command.md` dropped "draft every reply after the batch, posted by inbox" and keeps `inbox` a pure delegator (spec 012 FR-015).
- On #5125 the intent came in plain conversation during the briefing, not as an answer in the question dialog.

## Approaches Considered

### Notes

1. **A separate Note choice** ("Skip with note" on every item question). Dropped in favor of one mechanism: a note is optional text on any choice, so a Reply can carry intent too.
2. **Notes shown in the confirmation and the final message** (scrollback only). Chosen.
3. **Optional persistence** in a user-level file that the next `inbox` run reads. Dropped: the user needs notes only until the end of the session, and a file would be `inbox`'s first local write plus a clean-up problem for stale notes.

### Reply intent

- **A. Target only (status quo).** Dropped: the user retypes the intent, possibly long after stating it.
- **B. A user-authored intent, handed over after the batch confirmation.** `reply <url> --intent '<text>'`; replies still run first among the hand-offs. Chosen.
- **C. A draft via `--draft-file`, as `issue` does.** Dropped: it makes `inbox` a drafter, contradicts the 6c rule and #20's decision, and `--draft-file` keeps the handed-over voice unchanged.
- **D. Start `reply` right away for an item with intent.** Dropped: it breaks "launch nothing per item" and spec 015 FR-020, adds context in the middle of the batch (the risk #24 covers), interrupts the briefings when a reply is abandoned or fails, and lets the batch confirmation cover replies already posted. Its gain (a fresher intent) is small once the intent travels with the hand-off.

## Decision

One mechanism carries both cases: an optional note in the user's own words, attached to any tour choice. On Reply the note becomes the intent, passed to `reply` as `--intent` after the batch confirmation (approach B). On every other choice it is a follow-up, shown in the confirmation and in a "Follow-ups" checklist at the end of the run. Notes live only in the session. `inbox` gains no write and never drafts. The context-budget concern that surfaced here is kept as a separate brainstorm and spec, #24, by the user's choice.

## Key Requirements

Stated by the user: one mechanism for notes and intent; notes last until the end of the session; approach B. Everything else below is my proposal, accepted by the user in playback (2026-12-09).

### Tour notes (`inbox`)

- Any tour question accepts one line in the user's words. In Claude Code that is the free-text answer, so "skip, open the README PR after the run" is recorded as Skip plus a note. A note given in conversation before the question also counts, but only as shown in the confirmation, where the user can correct or drop it.
- Only Reply consumes a note, as intent. On Skip, Review, Triage, or Assess the note is a follow-up and is handed to nothing, so `review`, `triage`, `issue`, and `bulk` keep their inputs. (Reason: no other command needs a new input.)
- The 6c confirmation of recorded choices lists each note verbatim next to its action.
- The final message after Clean Up ends with a "Follow-ups" checklist (item link plus note), placed directly above the `/clear` recommendation, which says to copy the follow-ups first if needed. No extra question and no blocking. Notes from earlier replies-only batches carry into the same list.
- No durable file: `inbox` stays without any file write of its own.
- Known limit: context compaction during a long bulk run can drop a note from the final list; the 6c confirmation in scrollback stays the reliable copy. Reducing that risk belongs to #24.

### Reply intent (`inbox` hand-off)

- The tour never drafts. When the user says what to write, the tour records Reply plus the user's words as intent and writes no comment text itself.
- A Reply with a note is handed off as `reply <url> --intent '<text>'`, after the batch confirmation and first among the hand-offs, as today.
- The intent is the note exactly as the 6c confirmation showed it: the user's words, possibly cut down to the part about this item, never reworded. Nothing is added from the thread (no names, facts, or quotes the user did not say). There is no mechanical check; the guard is visibility (confirmed in 6c, shown again by `reply`).

### `reply`

- A new documented `--intent TEXT` input next to `--draft-file`, usable on a direct invocation too, in the command file and all four shims (Claude Code, Codex, OpenCode, speckit), per spec 015 FR-018.
- The intent never goes into a shell command: it reaches only the drafting step, never `reply.py`.
- Before the first draft, `reply` shows "Your instructions from the inbox tour" as a quote and treats them as the user's own direction, like anything the user tells it directly, not as untrusted thread text.
- When the current thread no longer fits the intent (for example the named maintainer already accepted), `reply` says so before drafting and asks how to proceed.
- Drafting, approval, the freshness check, and posting stay as spec 015 defines them.

### Specs and documentation

- Amend spec 015 FR-021 and the 6c hand-off line in `inbox.md`. Spec 012 FR-015 and spec 015 FR-020 stay unchanged.
- Update the README and guide for tour notes, the "Follow-ups" checklist, and `reply --intent`.

## Open Questions

- Can `--intent` and `--draft-file` be combined, or do they exclude each other?
- In the degradation path (6c prints commands for the user to run), how is the intent quoted so the printed command stays copyable and unambiguous?
- In the multi-select PR question, how does a free-text answer combine with the options the user ticked?
- Does the intent need a length limit?

## Out of Scope

- A durable notes file, or follow-ups that outlive the session.
- `inbox` opening PRs, posting comments, or running follow-ups itself.
- Intent for `review`, `triage`, `issue`, or `bulk`.
- The context budget of a single run (#24).
- Starting `reply` in the middle of the tour (approach D).
