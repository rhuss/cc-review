# Quickstart: Validate Tour Notes and Reply Intent

## Prerequisites

- A checkout of this branch, Python 3.9+, `jq`, and `make`.
- For the manual scenarios: an authenticated `gh`, and a test repository where you may comment (or stop before approving).

## Automated checks

```bash
make test
```

Expected: the suite passes, including:

- `test_inbox_report` with the new `TourNotesContract` (see [contracts/inbox-tour-notes.md](contracts/inbox-tour-notes.md));
- `test_reply` with the intent assertions (see [contracts/reply-intent.md](contracts/reply-intent.md));
- `test_reply_command_shims`, which checks that every `reply` shim forwards `--intent`.

## Manual scenario 1: a follow-up note (User Story 1)

1. Run `inbox` in a repository with at least one attention item and start the tour.
2. At an item's question, answer through the free-text option: `skip, open the README PR after the run`.
3. Expected: the confirmation lists Skip with the note `open the README PR after the run`; no command receives the note; the run's final message closes with a "Follow-ups" checklist holding the item link and the note, followed only by the clear recommendation when the batch launched a bulk run or an issue assessment.

## Manual scenario 2: reply intent from the tour (User Story 2)

1. In the tour, during an issue's briefing, say what to reply, for example "still relevant, ask @elezar to accept it, offer to send the PR".
2. Choose Reply at the item's question.
3. Expected: the tour writes no draft; the confirmation shows the note marked as taken from the conversation; after confirmation the hand-off is `reply <item url> --intent '<note>'`; `reply` shows the note under "Your instructions" before its first draft.
4. Abandon the reply. Expected: the final "Follow-ups" checklist lists the item, the note, and "abandoned".

## Manual scenario 3: direct use (User Story 3)

```text
reply issue#5125 --repo owner/name --intent don't forget the 1.12 release note
```

Expected: the intent `don't forget the 1.12 release note` is shown under "Your instructions" before the first draft; nothing is posted without approval.

```text
reply issue#5125 --repo owner/name --draft-file d.md --intent 'x'
```

Expected: refused before reading the thread, naming the `--intent` and `--draft-file` conflict.
