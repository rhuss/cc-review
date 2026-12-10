# Contract: Notes in the `inbox` Guided Tour

Behavior that `review/core/commands/inbox.md` must state, pinned by `tests/test_inbox_report.py` (`TourNotesContract`). Phrases in quotes are the wording the tests assert.

## Asking during the tour

- Every per-item action question ends with a hint that a one-line note can be added: "You can add a one-line note through Other" (Claude Code), or the plain-text equivalent where the harness has no free-text answer (FR-001).
- The other tour questions keep their answers; free text on the batch question still means item numbers.

## 6e. Notes (new subsection)

- Parsing: "The actions are the options the user ticked plus the action names at the very start of the free text". Leading action names end at the first word that is not an action name; one comma or colon directly after them is dropped; the rest is the note verbatim (FR-002).
- An unidentified action, or a leading action that was not offered for the item, re-asks the question and keeps the note (FR-002).
- Conversation notes: recorded when the user said, during the current batch and before the item's question was answered, what to reply or do about the item; marked "taken from the conversation" in the confirmation (FR-003).
- Verbatim: "never reword"; nothing from the item or thread; line breaks become spaces (FR-003).
- Lifecycle: at most one note per item; re-ask and action-only changes keep it; a later visit starts without a note (FR-002, FR-004, FR-005).
- Effect: only Reply consumes a note, as intent; every other note is a follow-up passed to no command (FR-005).
- "The tour never drafts comment text" (FR-008).
- Notes stay in the conversation: no file, and a later run does not show earlier notes (FR-007).

## 6c. Confirmation and hand-off

- The confirmation shows each note verbatim next to its item and action; Change a choice can edit or drop a note (FR-004).
- Reply hand-off: "`reply <item url>` with the item's collected `url`" stays; with a note it becomes `reply <item url> --intent '<note>'`, "`--intent` always last" (FR-009, FR-011).
- The amended rule: hand over the target's identity and, when recorded, the user's note as intent; never draft text, and nothing derived from item or thread content (FR-011).
- Degradation: the printed command uses the same form, for example `reply https://github.com/owner/name/issues/5125 --intent 'still relevant, ask @elezar to accept it'` (FR-010).

## 6d and 7. Closing message

- The final message closes with a "Follow-ups" checklist when it has entries: follow-up notes, Reply notes whose reply did not post (abandoned, refused, failed, not run because the batch was cancelled, "unknown, check the item"), and Reply notes whose command was "printed, not run by the tour" (FR-006).
- "Only the recommendation to clear the conversation may follow" the checklist; that recommendation says to copy the follow-ups first (FR-006).
- Existing phrases kept: "the tour ends with this batch", "recommend continuing from a fresh context", "run `inbox` again".
