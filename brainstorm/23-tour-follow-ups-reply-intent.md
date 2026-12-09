# Brainstorm: Tour Follow-up Notes and Reply Intent

**Date:** 2026-12-09
**Status:** idea
**Related:** #14 (inbox-tour-orchestration, spec 012), #20 (reply-command), #21 (inbox-decisive-context), #22 (inbox-labels-triage-state)

## Problem Framing

An inbox tour on ai-openshell/openshell (2026-12-09) hit two gaps that neither the current actions nor `reply` covers.

**No action fits.** The user's issue #6135 had been accepted, and the next step was to open a README PR the user had already prepared. The tour offers Assess (the `issue` command), Reply or Skip for an issue, and none of them opens a PR. The user chose Skip and asked to do the PR "after our run". The tour had nowhere to record that. The follow-up lived only in the conversation, and section 6d recommends clearing the conversation after a batch that launched a bulk run, so the note would be lost.

**Intent gets lost at the reply hand-off.** On the user's issue #5125, the user stated what to say during the briefing: the issue is still relevant, ask a named maintainer (@elezar) for acceptance, offer to send the PR. The assistant then drafted a comment inside the tour, outside any rule. Under the current hand-off, `reply` gets only the target, so the user has to restate the same intent when `reply` starts drafting.

**Success:** every decision the user makes during the tour, including "do this later" and "say this", reaches the place where it is carried out, and nothing gives `inbox` authoring or write authority.

**Anti-goals:** inbox drafting comments or posting; text derived from untrusted thread content flowing into a draft as if the user wrote it; a growing to-do system inside cc-review.

## Current Behavior

- `review/core/commands/inbox.md` section 6c: issue choices are Assess, Reply or Skip. Replies are handed off as `reply <item url>`, and the hand-off says "Hand over only the target's identity and never draft text".
- Section 6d: after a bulk run or an issue assessment the tour ends, cleans up and recommends `/clear` or a new session. Section 7 removes the snapshot directory. Nothing records follow-ups.
- "Asking during the tour" uses the question tool with fixed options. Claude Code's `AskUserQuestion` always adds a free-text "Other".
- `review/core/commands/reply.md` inputs: `--draft-file PATH` ("Start from this draft and keep its voice (the issue hand-off uses it)") and `--since TIME`. Nothing carries a user instruction without a draft.
- `brainstorm/attic/20-reply-command.md` dropped "draft every reply after the batch, posted by inbox" and keeps inbox a pure delegator (spec 012 FR-015).

## Ideas: Follow-up Notes

1. **A Note choice.** Add "Skip with note" to every item question, or map the question tool's free-text answer to a note. The user's one line (for example "open the prepared README PR") is recorded with the item link. It launches nothing and writes nothing.
2. **Show notes in the confirmation and the final message.** The 6c recorded-choices summary lists notes next to actions, and the message after Clean Up ends with a "Follow-ups" checklist with links. That keeps them in scrollback before any `/clear`.
3. **Optional persistence.** Append notes to a user-level file (for example under `~/.cc-review/`) that the next `inbox` run shows next to the report. This adds a write and a cleanup question. Weigh it against the scrollback-only version.

## Ideas: Reply Intent

- **A. Target only (status quo).** Inbox never carries text, and `reply`'s voice and untrusted-data rules stay simple. The cost: the user retypes intent, possibly long after stating it.
- **B. A user-authored intent note.** `reply <url> --intent '<text>'` (or a file in the run directory). The text must be the user's own words, verbatim, never assembled by the assistant from thread content. `reply` shows it as "Your instructions" before the first draft and drafts from it. Inbox still writes nothing on GitHub.
- **C. A draft via `--draft-file`, as `issue` does.** The mechanism exists, but it makes inbox a drafter, contradicts the 6c rule and #20's decision, and `--draft-file` keeps the handed-over voice unchanged.
- **D. Run a reply right away for an item whose intent was stated.** The intent is still fresh. This breaks 6c's "launch nothing per item", although a replies-only batch already keeps the tour going under 6d.

## Decisions So Far

- **One mechanism for notes and intent (decided 2026-12-09).** A note is optional text in the user's own words, attached to any tour choice. On Skip it is a follow-up note. On Reply it is the intent handed to `reply`. It is not a separate tour choice.
- **Which rule passing intent touches (finding, confirmed).** Not spec 012 FR-015, which is about write authority and stays true because `reply` still drafts, gets approval and posts. The rule in the way is spec 015 FR-021 ("`inbox` passes no draft text") and its mirror in `inbox.md` 6c ("Hand over only the target's identity and never draft text"). Both need an amendment.
- **Constraints found while reading the code:**
  - `inbox` may run no file-writing command of its own (`inbox.md` Boundaries). A durable notes file would be its first local write, which is a boundary change.
  - `reply.md` stops on any unknown flag, so carrying intent changes `reply` (command file and shim) as well as `inbox`.
  - On #5125 the intent came in plain conversation during the briefing, not as an answer in the question dialog.
- **Notes last until the end of the session (decided 2026-12-09).** No durable file and no read by a later `inbox` run. Idea 3 (optional persistence) is dropped. `inbox` gains no local write, and stale notes need no clean-up because nothing outlives the session.
- **How notes behave (agreed 2026-12-09; the details are my proposals, accepted in playback):**
  - *Capture.* Any tour question accepts one line in the user's words. In Claude Code that is the free-text "Other" answer, which replaces the option buttons, so "skip, open the README PR after the run" is recorded as Skip plus a note. A note given in conversation before the question (as on #5125) counts too, but only as shown in the confirmation, where the user can correct or drop it.
  - *Effect.* Only Reply consumes a note, as intent. On Skip, Review, Triage, or Assess the note is a follow-up and is handed to nothing, so `review`, `triage`, `issue`, and `bulk` keep their inputs.
  - *Display.* The 6c confirmation of recorded choices lists each note verbatim next to its action. The final message after Clean Up ends with a "Follow-ups" checklist (item link plus note), placed directly above the `/clear` recommendation. Notes from earlier replies-only batches carry into the same list.
  - *The `/clear` question.* No extra question and no blocking: the list sits directly above the recommendation, which says to copy the follow-ups first if needed.
  - *Known limit.* Context compaction during a long bulk run can drop a note from the final list; the 6c confirmation in scrollback stays the reliable copy. Reducing that risk belongs to #24 (inbox-run-context-budget), kept as a separate brainstorm and spec by the user's choice.

- **How intent behaves (agreed 2026-12-09; my proposals, accepted in playback):**
  - *The tour never drafts.* When the user says what to write, the tour records Reply plus the user's words as intent and writes no comment text itself. This rules out what happened on #5125.
  - *Transport.* `reply <url> --intent '<text>'`, a documented `reply` input next to `--draft-file`, so it also works on a direct invocation. `reply` never puts the text into a shell command: it reaches only the drafting step, never `reply.py`.
  - *Verbatim.* The intent is the note exactly as the 6c confirmation showed it: the user's words, possibly cut down to the part about this item, never reworded. Nothing is added from the thread (no names, facts, or quotes the user did not say). There is no mechanical check; the guard is visibility (confirmed in 6c, shown again by `reply`).
  - *In `reply`.* Before the first draft, `reply` shows "Your instructions from the inbox tour" as a quote and treats them as the user's own direction, like anything the user tells it directly, not as untrusted thread text. When the current thread no longer fits them (for example the named maintainer already accepted), `reply` says so before drafting and asks.
  - *Rules touched.* Amends spec 015 FR-021 and the 6c hand-off line in `inbox.md`. Spec 012 FR-015 is unchanged.
- **When a reply with intent runs: approach B (decided 2026-12-09).** The tour records the intent with the Reply choice, and the reply runs with `--intent` after the batch confirmation, first among the hand-offs as today. Approach D (start `reply` right away) was rejected: it breaks "launch nothing per item" and spec 015 FR-020, adds context in the middle of the batch (#24), and lets the batch confirmation cover replies already posted.

## Open Questions

- Can `--intent` and `--draft-file` be combined, or do they exclude each other?

## Out of Scope

- Inbox opening PRs, posting comments or running follow-ups itself.
