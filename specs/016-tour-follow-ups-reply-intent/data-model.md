# Data Model: Tour Follow-up Notes and Reply Intent

All entities live in the conversation of one `inbox` run. Nothing is written to a file or sent to the service.

## Note

| Field | Meaning |
|---|---|
| item | The toured attention item (type, number, collected `url`) |
| actions | The recorded action or actions for the item (Skip, Review, Triage, Assess, Reply) |
| text | One line of the user's own words; line breaks become spaces; never reworded |
| source | `answer` (free-text answer of the item's question) or `conversation` (said during the current batch before the question was answered) |
| batch | The batch in which it was recorded |

Rules:

- At most one note per item at a time (FR-005).
- An answer's note is the free text after the leading action names, without one comma or colon directly following them (FR-002).
- A conversation note is recorded when the user said what to reply or do about the item; it may be cut to the part about this item (FR-003).
- An answer's note replaces a conversation note for the same item (FR-003).
- Re-asking an unclear question keeps the note; changing only the action at the confirmation keeps it and shows it next to the new action (FR-004).
- A later visit to the item in the same run starts without a note; a new note there replaces the earlier entry in the checklist (FR-002).

State transitions:

```text
(none) --answer with note / conversation words--> recorded
recorded --re-ask (unclear answer)--> recorded (kept)
recorded --Change a choice: action only--> recorded (kept, shown next to new action)
recorded --Change a choice: edit/drop--> recorded (edited) | (none)
recorded --later visit, new note--> replaced
recorded --later visit, no note--> stays in checklist, not attached to the new answer
recorded (Reply) --hand-off--> intent
```

## Intent

A note on a Reply choice, or text given directly to `reply`.

| Field | Meaning |
|---|---|
| text | The note exactly as the confirmation showed it, or the direct `--intent` value after removing one enclosing quote pair |
| target | The reply target (`<item url>` or a Discussion comment `url`) |

Rules: passed as the last argument `--intent '<text>'` (FR-009, FR-012); shown as "Your instructions" before the first draft (FR-014); the user's direction for content only, never widening what `reply` may do (FR-015); never in a shell command or script (FR-017); never posted as such (FR-018).

## Follow-up entry

One line in the closing "Follow-ups" checklist (FR-006).

| Field | Meaning |
|---|---|
| item | Type and number as a link to the collected `url` |
| note | The note verbatim |
| outcome | Only for Reply notes: `abandoned`, `refused`, `failed`, `not run because the batch was cancelled`, `unknown, check the item`, or `printed, not run by the tour` |

Included: every note on a non-Reply choice; every Reply note whose reply did not post or whose outcome is unknown; every Reply note whose command was only printed. Excluded: Reply notes whose reply posted.
