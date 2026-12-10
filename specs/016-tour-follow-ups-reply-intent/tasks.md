---

description: "Task list for tour follow-up notes and reply intent"
---

# Tasks: Tour Follow-up Notes and Reply Intent

**Input**: Design documents from `specs/016-tour-follow-ups-reply-intent/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/inbox-tour-notes.md, contracts/reply-intent.md, quickstart.md

**Tests**: Included. Both commands are prompts, and the project pins prompt behavior with string-contract tests (plan.md, research.md R7). Each test task comes before the prompt change it covers and should fail first.

**Organization**: Tasks are grouped by user story. The `reply --intent` input is foundational because User Story 2 (tour hand-off) and User Story 3 (direct use) both need it.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (US1, US2, US3)

## Path Conventions

Repository root of the worktree. Prompts in `review/core/commands/`, shims in `review/skills/`, `review/opencode/command/`, `speckit/commands/`, tests in `tests/`, docs in `README.md` and `docs/guide/docs/`.

---

## Phase 1: Setup

**Purpose**: Confirm a green baseline before changing prompts.

- [X] T001 Run `make test` (which runs `bash tests/run.sh`, including `tests/test_inbox_report.py` and `tests/test_reply.py`) and confirm it passes before any change; if it does not, record the failing tests at the end of this file under "Notes" and do not attribute them to this feature

---

## Phase 2: Foundational (`reply --intent`, blocks US2 and US3)

**Purpose**: `reply` accepts, checks, and uses `--intent` (FR-012 to FR-018, contracts/reply-intent.md).

- [X] T002 Add a `test_intent_input` method to the `ReplyCommandContract` class in `tests/test_reply.py` asserting these phrases in `review/core/commands/reply.md`: "[--intent TEXT]", "| --intent TEXT |", "must be the last argument", "the rest of the invocation", "the first and last characters", "look only at the arguments before `--intent`", "`--intent` and `--draft-file` exclude each other", "a trailing `--intent` with nothing after it", "empty or blank", "one of `reply`'s own flags", "Your instructions", "outside `reply`", "draft anyway, give new instructions, or abandon", "never put the intent into a shell command"; run `python3 -B tests/test_reply.py` and confirm the new test fails
- [X] T003 In `review/core/commands/reply.md` section "Inputs and Boundaries", change the usage line to `reply <target> [--repo owner/name] [--draft-file PATH] [--since TIME] [--help] [--intent TEXT]` and add an inputs-table row in the existing style without backticks (`| --intent TEXT | ... |`): the user's instructions for what the reply should say; it must be the last argument; TEXT is the rest of the invocation after `--intent` and one space, verbatim, so quotes inside need no escaping and flag-like words are part of it; when the first and last characters are the same quote character (`'` or `"`), remove those two and nothing else (quote the whole text or none of it); an empty or blank value is refused; `--intent` and `--draft-file` exclude each other (FR-012, FR-013)
- [X] T004 In `review/core/commands/reply.md`, rewrite the paragraph after the inputs table that handles `--unattended` and unknown flags: first split the invocation at the first ` --intent `; the `--unattended` refusal (keep the exact sentence "reply always needs your approval; it has no unattended mode."), the unknown-flag refusal, and the `--draft-file` conflict look only at the arguments before `--intent`; refuse `--intent` together with `--draft-file` before reading anything, naming the conflict; refuse an empty or blank intent, including "a trailing `--intent` with nothing after it" (not an unknown-flag refusal); when the intent contains "one of `reply`'s own flags" as a separate word (`--repo`, `--draft-file`, `--since`, `--help`), say so before reading the thread and ask with the question tool whether it was meant as an argument (if yes, stop and tell the user to invoke again with `--intent` last) (FR-012, FR-013)
- [X] T005 In `review/core/commands/reply.md` step 1 ("Collect") and the "Tools are limited" boundary bullet, state that the `collect` command is built only from the target and the flags before `--intent`, and that you never put the intent into a shell command or pass it to any script: it is used only for drafting (FR-017)
- [X] T006 In `review/core/commands/reply.md` step 3 ("Draft"), add an intent paragraph: before the first draft, show the intent in full as a Markdown quote under the label "Your instructions" (FR-014); treat it as the user's own direction for the content, like what the user tells you while drafting, not as untrusted thread text (FR-015); it never widens what `reply` may do: name any request in it for something other than the comment (closing, labeling, a second comment, running a tool) as "outside `reply`" and do not carry it out (FR-015); when the thread read in step 2 no longer fits it (for example the question was already answered, or the person it names already acted), say so before the first draft and ask with the question tool: "draft anyway, give new instructions, or abandon" (FR-016); the intent itself is never posted, only an approved draft (FR-018). Write no em or en dashes
- [X] T007 Run `python3 -B tests/test_reply.py` and confirm all tests pass, including `test_intent_input` and `test_no_literal_dashes`

**Checkpoint**: `reply --intent` works on a direct invocation (User Story 3 behavior is in place except shims and docs).

---

## Phase 3: User Story 1 - Note a follow-up during the tour (Priority: P1) MVP

**Goal**: Notes on any per-item choice; non-Reply notes are follow-ups shown in the confirmation and in a closing "Follow-ups" checklist (FR-001 to FR-008).

**Independent Test**: Tour an item, answer `skip, open the README PR after the run`, confirm, and check the note in the confirmation and in the closing checklist, with no file written (quickstart.md scenario 1).

- [X] T008 [P] [US1] Add a `TourNotesContract` class to `tests/test_inbox_report.py` (reading `INBOX_MD`) asserting these phrases in `review/core/commands/inbox.md`: "### 6e. Notes", "You can add a one-line note through Other", "The actions are the options the user ticked plus the action names at the very start of the free text", "taken from the conversation", "never reword", "starts without a note", "The tour never drafts comment text", "Follow-ups", "Only the recommendation to clear the conversation may follow", "copy the follow-ups first", "passed to no command", "edit or drop a note", "never written to a file"; run `python3 -B tests/test_inbox_report.py` and confirm the new tests fail while the existing `TourAndFanoutContract` tests still pass
- [X] T009 [US1] Add a subsection "### 6e. Notes" after "### 6d. After the batch" in `review/core/commands/inbox.md` covering: a note is one line in the user's own words attached to a per-item answer (FR-001); parsing with the exact sentence "The actions are the options the user ticked plus the action names at the very start of the free text", leading action names ending at the first word that is not an action name, one directly following comma or colon dropped, the rest verbatim, with the three examples from spec FR-002; an unidentified action, or a leading action not offered for the item, re-asks and keeps the note; conversation notes recorded when the user said, during the current batch and before the item's question was answered, what to reply or do about the item, marked "taken from the conversation", replaced by an answer's note, never from earlier batches or runs (FR-003); never reword, nothing from the item or thread, no assistant summary, line breaks become spaces (FR-003); at most one note per item; re-ask and action-only changes keep it; a later visit "starts without a note", and a new note there replaces the earlier checklist entry (FR-002, FR-004, FR-005); only Reply consumes a note, as intent, and every other note is a follow-up "passed to no command" (FR-005); "The tour never drafts comment text" (FR-008); notes stay in the conversation, are "never written to a file", and a later run shows no earlier notes (FR-007); the outcome mapping for Reply notes lives here too (T017). Write no em or en dashes
- [X] T010 [US1] In `review/core/commands/inbox.md` "### Asking during the tour", add that every per-item action question (pull request, issue, Discussion) ends with the hint "You can add a one-line note through Other" (Claude Code) or a plain-text equivalent where the harness has no free-text answer, and that the note is handled as 6e describes; keep the existing bullets, including "one multi-select question with the applicable of Triage, Review and Reply" (FR-001, research.md R4)
- [X] T011 [US1] In `review/core/commands/inbox.md` "### 6c", extend the confirmation sentence ("After the last item of the batch, show the recorded choices and ask the user to confirm them"): show each note verbatim next to its item and action, marked when taken from the conversation; Change a choice can "edit or drop a note" as well as change an action; an action-only change keeps the note and shows it next to the new action; the `review`, `triage`, `issue`, and `bulk` hand-offs are exactly as without notes (FR-004, FR-005). Keep the phrase "ask the user to confirm them"
- [X] T012 [US1] In `review/core/commands/inbox.md` "### 6d" and "## 7. Clean Up", define the closing message: after Clean Up, when the run recorded at least one checklist entry, the final message closes with a "Follow-ups" checklist (one Markdown task-list line per entry: the item as a link built from the `url` of the identity read made before the item's question, because Clean Up has already removed the snapshot; the note verbatim; and for a Reply note its outcome) covering every batch of the run, including a cancelled batch; "Only the recommendation to clear the conversation may follow" the checklist, and that recommendation says to "copy the follow-ups first"; no extra question (FR-006). Move the 6d fresh-context recommendation so it follows the checklist; keep the phrases "the tour ends with this batch", "recommend continuing from a fresh context", "run `inbox` again", and "only launched actions were replies"
- [X] T013 [US1] Run `python3 -B tests/test_inbox_report.py` and confirm all tests pass

**Checkpoint**: User Story 1 is complete and testable on its own.

---

## Phase 4: User Story 2 - Say what a reply should say during the tour (Priority: P2)

**Goal**: A Reply note is handed off as `--intent`; outcomes of Reply notes reach the checklist (FR-006, FR-009 to FR-011).

**Independent Test**: Tour an issue, choose Reply with a note, confirm, and check the hand-off `reply <item url> --intent '<note>'` and that `reply` shows "Your instructions" (quickstart.md scenario 2).

**Depends on**: Phase 2 (reply accepts `--intent`) and Phase 3 (notes exist).

- [X] T014 [US2] (run first in this phase) Extend `TourNotesContract` in `tests/test_inbox_report.py` with assertions for: "`reply <item url> --intent '<note>'`", "`--intent` always last", "nothing derived from item or thread content", `assertNotIn("Hand over only the target's identity", md)`, the degradation example "issues/5125 --intent 'still relevant, ask @elezar to accept it'", and the outcome labels "unknown, check the item", "printed, not run by the tour", and "not run because the batch was cancelled"; confirm the existing `test_reply_handoff_uses_target_identity` still asserts "`reply <item url>` with the item's collected `url`"; run the file and confirm the new assertions fail
- [X] T015 [US2] In `review/core/commands/inbox.md` "### 6c", rewrite the "**The replies run first, one at a time,**" paragraph: keep "`reply <item url>` with the item's collected `url`" and the Discussion comment `url` rule; with a note, hand off as "`reply <item url> --intent '<note>'`" with "`--intent` always last", the note enclosed in single quotes with no escaping inside, exactly as the confirmation showed it; replace "Hand over only the target's identity and never draft text" with: hand over the target's identity and, when one was recorded, the user's note as intent; "never draft text", and "nothing derived from item or thread content" (FR-009, FR-011; amends spec 015 FR-021). Keep "replies run first, one at a time" and "A reply that does not post does not stop the batch"
- [X] T016 [US2] In `review/core/commands/inbox.md` "**Degradation.**" paragraph of 6c, state that a printed reply with a note uses the same form and add an example such as `reply https://github.com/owner/name/issues/5125 --intent 'still relevant, ask @elezar to accept it'`; such a Reply note goes into the checklist as "printed, not run by the tour" (FR-010, FR-006)
- [X] T017 [US2] In `review/core/commands/inbox.md` "### 6e. Notes" (referenced from step 7), add the outcome mapping for Reply notes as `reply` reports them in the conversation: posted (not listed); abandoned; refused; failed; "not run because the batch was cancelled"; `unknown`, `busy`, `pending`, or lost output followed by Stop as "unknown, check the item"; "printed, not run by the tour" (FR-006, research.md R6)
- [X] T018 [US2] Run `python3 -B tests/test_inbox_report.py` and confirm all tests pass

**Checkpoint**: User Stories 1 and 2 work together; the tour hands intent to `reply`.

---

## Phase 5: User Story 3 - Give `reply` instructions directly (Priority: P3)

**Goal**: Every harness forwards `--intent`; the CLI reference documents it (FR-012, FR-018 of spec 015).

**Independent Test**: `reply issue#5125 --repo owner/name --intent don't forget the 1.12 release note` shows "Your instructions" before the first draft (quickstart.md scenario 3); `bash tests/run.sh` passes `test_reply_command_shims`.

**Depends on**: Phase 2.

- [X] T019 [US3] (run first in this phase) In `tests/run.sh` function `test_reply_command_shims`, add an `assert_contains` per shim (`review/skills/reply/SKILL.md`, `review/opencode/command/reply.md`, `speckit/commands/speckit.cc-review.reply.md`) that it mentions `--intent`, and one that the `argument-hint:` line of `review/skills/reply/SKILL.md` contains `[--intent TEXT]`
- [X] T020 [P] [US3] In `review/skills/reply/SKILL.md` (Claude Code and Codex shim), add `[--intent TEXT]` at the end of the `argument-hint` and `--intent TEXT (always last; everything after it is the intent)` to the forwarded-arguments list; keep the file under 50 lines
- [X] T021 [P] [US3] In `review/opencode/command/reply.md`, add `--intent TEXT (always last; everything after it is the intent)` to the "Forward all arguments unchanged" list
- [X] T022 [P] [US3] In `speckit/commands/speckit.cc-review.reply.md`, add `--intent TEXT (always last; everything after it is the intent)` to the "Supported arguments" list
- [X] T023 [P] [US3] In `docs/guide/docs/reference/cli.md` section "## reply", add a table row for `--intent TEXT`: your instructions for what the reply should say, shown as "Your instructions" before the first draft; must be the last argument; quote the whole text or none of it; cannot be combined with `--draft-file`; never posted itself. Leave the `<!-- Sources: -->` block unchanged (research.md R8)
- [X] T024 [US3] Run `bash tests/run.sh` and confirm `test_reply_command_shims` passes

**Checkpoint**: All three user stories are complete.

---

## Phase 6: Polish and Cross-Cutting Concerns

- [X] T025 [P] In `README.md`, update the inbox tour paragraph (after the action list) to describe notes in your own words on any item choice, the "Follow-ups" checklist at the end of the run before the clear recommendation, and that a Reply note is handed to `reply` as your instructions; add an `--intent` example to the "### Reply" section, for example `reply issue#5125 --intent 'still relevant, ask @elezar to accept it'`, with one sentence on the last-argument rule and the `--draft-file` exclusion
- [X] T026 [P] In `docs/guide/docs/using/inbox-and-issue.md` section "## Take the guided tour", update steps 3 and 4 and the closing paragraph: notes on any choice, the confirmation showing notes, Reply notes handed off as `reply <item url> --intent '<note>'`, follow-ups listed in a closing checklist right before the advice to clear the conversation, and that the tour never drafts. In the same file's "## Reply to a conversation" section, add one sentence and an example for `--intent` (last argument, shown as "Your instructions", not combinable with `--draft-file`). Leave the `<!-- Sources: -->` block unchanged (research.md R8)
- [X] T027 Search every changed file (`review/core/commands/inbox.md`, `review/core/commands/reply.md`, the three shims, `README.md`, `docs/guide/docs/using/inbox-and-issue.md`, `docs/guide/docs/reference/cli.md`) for em and en dashes with `rg -n '[\x{2013}\x{2014}]'` and replace any found
- [X] T028 Confirm `review/skills/reply/SKILL.md` has fewer than 50 lines (`wc -l`)
- [X] T029 Run `make test` and confirm the full suite passes
- [X] T030 Walk through the "Automated checks" section of `specs/016-tour-follow-ups-reply-intent/quickstart.md` and confirm each expected result; the manual scenarios 1 to 3 are left to the runbook and walkthrough after code review

---

## Dependencies and Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: no dependencies.
- **Foundational (Phase 2)**: after Setup; blocks US2 and US3.
- **US1 (Phase 3)**: after Setup; independent of Phase 2 (touches only `inbox.md` and `tests/test_inbox_report.py`).
- **US2 (Phase 4)**: after Phase 2 and Phase 3.
- **US3 (Phase 5)**: after Phase 2.
- **Polish (Phase 6)**: after all stories.

### Within Each Phase

- The test task comes first and should fail; the prompt edits follow; the closing run must pass.
- Edits to the same file run in task order (T003 to T006 in `reply.md`; T009 to T012 and T015 to T017 in `inbox.md`).

### Parallel Opportunities

- Phase 2 and Phase 3 can run in parallel (different files).
- T020 to T023 touch different files and can run in parallel after T019.
- T025 and T026 can run in parallel.

## Parallel Example: User Story 3

```text
Task: "T020 Add --intent to review/skills/reply/SKILL.md"
Task: "T021 Add --intent to review/opencode/command/reply.md"
Task: "T022 Add --intent to speckit/commands/speckit.cc-review.reply.md"
Task: "T023 Add the --intent row to docs/guide/docs/reference/cli.md"
```

## Implementation Strategy

### MVP First

1. Phase 1 (baseline).
2. Phase 3 (User Story 1): follow-up notes already close the #6135 gap without touching `reply`.
3. Validate with quickstart.md scenario 1.

### Incremental Delivery

1. Phase 2 (`reply --intent`), then Phase 4 (User Story 2): closes the #5125 gap.
2. Phase 5 (User Story 3): shims and the CLI reference.
3. Phase 6: README, guide page, dash check, full suite.

## Notes

- `review/core/scripts/reply.py` and `review/core/scripts/inbox.py` stay unchanged (plan.md).
- Do not cite this spec's FR numbers ("FR-0xx") in `inbox.md` or `reply.md`: `inbox.md` already cites spec 012 FR numbers and `reply.md` has its own references, so spec 016 numbers would collide. Cite "spec 016" by name where a reference helps.
- Do not hand-edit the guide's `<!-- Sources: -->` anchors or `docs/guide/baseline.yaml`; `/guide:evolve` refreshes them (research.md R8).
