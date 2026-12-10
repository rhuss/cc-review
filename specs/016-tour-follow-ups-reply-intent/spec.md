# Feature Specification: Tour Follow-up Notes and Reply Intent

**Feature Branch**: `016-tour-follow-ups-reply-intent`

**Created**: 2026-12-09

**Status**: Draft

**Input**: Brainstorm `brainstorm/23-tour-follow-ups-reply-intent.md`. During the `inbox` guided tour the user can attach a one-line note in their own words to any item choice. On Reply the note becomes the intent that `reply` drafts from (`reply <target> --intent '<text>'`, handed off after the batch confirmation). On every other choice it is a follow-up, shown in the confirmation and in a "Follow-ups" checklist at the end of the run. Notes live only in the session; `inbox` gains no write and never drafts.

## Clarifications

### Session 2026-12-09

- Q: When a note was stated in conversation and the item's answer also carries a note, which one is recorded? → A: The answer's note; it replaces the conversation note (FR-003).
- Q: Can one item carry both an intent and a separate follow-up note? → A: No; an item has at most one note, and on Reply the whole note is the intent (FR-005).
- Q: When an item gets a new note later in the same run (for example in a re-run of the tour), what happens to the earlier note? → A: The later note replaces the earlier one. An answer on a later visit in the run starts without a note, so an earlier note never becomes the intent of a later Reply; changing the action at the confirmation keeps the note (FR-002, FR-004; refined after spec review).
- Q: How does a note with quote characters reach `reply` as one exact argument? → A: `--intent` is always the last argument and takes the rest of the invocation verbatim; one enclosing pair of matching quotes is removed, and the tour always encloses the note in single quotes (FR-009, FR-010, FR-012; decided after spec review).
- Q: Does a Reply whose command was only printed (harness cannot launch it) appear in the "Follow-ups" checklist? → A: Yes, marked "printed, not run by the tour", because `inbox` cannot know whether it posted (FR-006; decided after spec review).
- Q: Must a note the user stated in conversation be recorded? → A: Yes, when the user said what to reply or what to do about the item; other remarks may be recorded (FR-003; decided after spec review).
- Q: How does the user learn that a note can be added? → A: Each per-item action question says so, in the way the harness allows (FR-001; decided after spec review).
- Q: Which words of a free-text answer name actions? → A: Only the ticked options and the action names at the very start, ending at the first word that is not an action name or at the first comma or colon (refined during implementation so the "skip, reply after 1.12 ships" example holds); the rest, without one directly following comma or colon, is the note, verbatim (FR-002; decided by the user after the third spec review).
- Q: What happens to a note when the user changes the item's action at the confirmation? → A: It stays with the item and is shown again next to the new action, where the user can edit or drop it (FR-004; decided after second spec review).
- Q: Which conversation words can become a note? → A: Only words from the current batch, said before the item's question was answered (FR-003; decided after second spec review).

### Session 2026-12-10

- Q: OpenCode runs `` !`...` `` in a command's arguments as a local shell command before the command prompt sees them. How does that affect an intent? → A: `reply` itself never places the intent in a shell command; the expansion a harness performs before the command runs is outside `reply` and is documented, and the tour does not hand off or print a Reply note that contains an exclamation mark directly followed by a backtick: at the confirmation it shows the note, explains why, and asks the user to reword it (FR-017; decided by the user after code review).
- Q: How do the confirmation, the note hint, and a question asked again help the user keep track of notes? → A: The confirmation shows each toured item as a link, which the "Follow-ups" checklist reuses (FR-004); on the single-select issue and Discussion questions the hint says to start the note with the action, because the free-text answer replaces the option there (FR-001); a question asked again because its answer was unclear shows the kept note (FR-002) (decided by the user after code review).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Note a follow-up during the tour and find it at the end (Priority: P1)

A maintainer tours their attention items. One issue was accepted, and the next step is a pull request they prepared elsewhere; no tour action fits. They skip the item and add one line: "open the prepared README PR after the run". The confirmation of the batch shows that note next to Skip. After the batch's hand-offs and the clean-up, the run's final message ends with a "Follow-ups" checklist that lists the item link and the note, directly above the advice to clear the conversation.

**Why this priority**: Without it, a "do this later" decision lives only in the conversation, and the tour itself recommends clearing that conversation. It is also the base mechanism the reply intent builds on.

**Independent Test**: Run a tour, skip an item with a note, confirm the batch, and check that the note appears verbatim in the confirmation and in the final "Follow-ups" checklist with the item link, and that no file was written.

**Acceptance Scenarios**:

1. **Given** a toured issue, **When** the user answers the action question with "skip, open the README PR after the run", **Then** the tour records Skip and the note "open the README PR after the run", and the confirmation shows both.
2. **Given** a batch with a follow-up note that launched a bulk run, **When** the run ends, **Then** the final message ends with a "Follow-ups" checklist holding the item link and the note, placed directly before the recommendation to clear the conversation, and the recommendation says to copy the follow-ups first.
3. **Given** a pull request where the user chose Review and added a note, **When** the batch is handed off, **Then** the `review --bulk` invocation is unchanged and the note appears only in the "Follow-ups" checklist.
4. **Given** a run whose notes are all on items in earlier replies-only batches, **When** the tour ends, **Then** the final checklist lists the notes of every batch of the run.

---

### User Story 2 - Say what a reply should say during the tour (Priority: P2)

During a briefing the maintainer says what they want to answer: "still relevant, ask @elezar to accept it, offer to send the PR". The tour does not draft anything. It records Reply with those words as the note, shows them in the confirmation, and after the user confirms the batch, hands the reply off as `reply <item url> --intent '<the words>'`. `reply` shows the user's instructions as a quote before the first draft and drafts from them, so the user does not restate them.

**Why this priority**: It removes the retyping at the hand-off and closes the gap that let a draft appear inside the tour, outside the reply rules. It depends on the note mechanism of User Story 1.

**Independent Test**: Tour an issue, choose Reply with a note, confirm, and check that `reply` receives the note character for character as `--intent`, shows it before the first draft, and that the tour itself produced no comment text.

**Acceptance Scenarios**:

1. **Given** a toured item, **When** the user chooses Reply with a note, **Then** the confirmation shows the note verbatim next to Reply, and after confirmation the reply is handed off with that note as its intent, before any bulk run or issue assessment.
2. **Given** the user states during a briefing what a reply should say, **When** the item's question comes, **Then** the tour writes no draft, and the stated words appear in the confirmation as a note taken from the conversation, which the user can correct or drop.
3. **Given** a Reply with a note whose reply the user abandons, **When** the run ends, **Then** the "Follow-ups" checklist lists that item, the note, and that the reply was not posted.
4. **Given** a harness that cannot launch commands from the tour, **When** the batch is confirmed, **Then** the printed `reply` command carries the note as one argument and can be copied and run unchanged.

---

### User Story 3 - Give `reply` instructions directly (Priority: P3)

A maintainer runs `reply issue#5125 --intent 'thank them, say the fix ships in 1.12'` without the tour. `reply` reads the thread, shows "Your instructions" as a quote, notes if the thread no longer fits them, and drafts from them. Approval and posting work exactly as before.

**Why this priority**: The tour needs the input; a documented input is also useful on its own and keeps the tour hand-off an ordinary invocation.

**Independent Test**: Invoke `reply` with `--intent` on a test item and check that the instructions are shown before the first draft, that the draft follows them, and that nothing is posted without approval.

**Acceptance Scenarios**:

1. **Given** `reply <target> --intent '<text>'`, **When** `reply` starts drafting, **Then** it shows the text in full as a quote labeled "Your instructions" before the first draft.
2. **Given** an intent that asks for something other than the comment (for example "and close the issue"), **When** `reply` drafts, **Then** it names that request as outside `reply` and does not carry it out; it still posts at most one approved comment.
3. **Given** `--intent` together with `--draft-file`, **When** `reply` starts, **Then** it refuses before reading anything and names the conflict.
4. **Given** an intent that no longer fits the current thread (for example the named maintainer already accepted the issue), **When** `reply` has read the thread, **Then** it says so before the first draft and asks how to proceed.

---

### Edge Cases

- The answer carries a note but no action can be identified (nothing ticked, no action named): the tour asks the question again and keeps the note.
- The answer selects Skip together with an action: the existing rule applies and the tour asks again; the note is kept.
- On a pull request with Reply plus Review or Triage and a note: the note is the reply's intent and is not repeated as a follow-up.
- On an issue with Assess and a note: the note is a follow-up; `issue` receives nothing new.
- The user's note spans several lines: line breaks become spaces, and the confirmation shows the result.
- The user cancels the batch at the confirmation: its actions are dropped, and its notes still appear in the final "Follow-ups" checklist, because a note is the user's reminder, not an action.
- No local checkout of the target repository: only Reply and Skip are offered (as today), and notes work the same way.
- A non-interactive run: there is no tour, so there are no notes.
- The note contains quote characters: the hand-off and the printed degradation command still deliver the exact text as one argument.
- A context compaction during a long bulk run drops a note from the assistant's working memory: the confirmation in the scrollback remains the reliable copy (a known limit; reducing it belongs to brainstorm #24).
- `--intent ''` (empty) or an intent of only spaces: `reply` refuses it as an input error.
- An intent containing an apostrophe or text that looks like a flag (for example "don't mention --draft-file"): it arrives unchanged, because `--intent` is last and takes the rest of the invocation verbatim. When the flag-like word is one of `reply`'s own flags, `reply` asks before reading the thread whether it was meant as an argument (for example `--intent 'x' --repo a/b` typed by mistake).
- On a harness that prints the hand-off commands instead of running them, a Reply note appears in the "Follow-ups" checklist marked "printed, not run by the tour".
- The intent text addresses the assistant with tool or command requests: `reply` treats it as the user's direction for the comment's content only; it runs nothing because of it and keeps its tool limits.
- A note or intent contains OpenCode's shell form `` !`...` ``: OpenCode runs it as a local shell command before the command prompt sees the arguments, so `reply` cannot prevent it. The `reply` documentation warns against the form, and the tour does not hand off or print a Reply note that contains an exclamation mark directly followed by a backtick; at the confirmation it shows the note, explains why, and asks the user to reword it (FR-017).

## Requirements *(mandatory)*

### Functional Requirements

**Tour notes (`inbox`)**

- **FR-001**: Every per-item action question of the tour (pull request, issue, Discussion) MUST accept an optional note given with the answer: one line in the user's own words. In Claude Code this is the free-text answer of the question tool. Each such question MUST tell the user that a one-line note can be added, in the way the harness allows (with the answer, or in a message before it). On the single-select issue and Discussion questions, where the free-text answer replaces the option, the hint MUST say to start the note with the action, for example "skip, open the README PR after the run". The other tour questions (tour offer, batch selection, confirmation, bulk order, next batch) keep their current answers; free text on the batch question still means item numbers.
- **FR-002**: When an answer carries a note, the tour MUST record the chosen action or actions and the note separately. The actions are the options the user ticked plus the action names at the very start of the free text; they end at the first word that is not an action name, or at the first comma or colon, whichever comes first. Everything after them, without one comma or colon directly following them, is the note, verbatim. Action words later in the text belong to the note. For example, "skip, reply after 1.12 ships" gives Skip and the note "reply after 1.12 ships"; "reply asking for a rebase" gives Reply and "asking for a rebase"; "skip this, it's stale" gives Skip and "this, it's stale". Free text that does not start with an action name is a note in full. When no action can be identified, or the start of the free text names an action that was not offered for this item, the tour MUST ask the question again and keep the note; the question asked again MUST show the kept note. The existing rule for contradictory answers (Skip together with an action) stays. When the same item is answered again on a later visit in the run (for example in a re-run of the tour), that answer starts without a note: an earlier note is never carried forward and never becomes the intent of a later Reply. The earlier note stays in the "Follow-ups" checklist unless the later answer carries a new note, which replaces it.
- **FR-003**: When the user said in conversation, during the current batch and before the item's question was answered, what to reply or what to do about that item, the tour MUST record those words as the item's note; other remarks about the item from the same window MAY be recorded. Words from earlier batches or earlier runs MUST NOT be recorded. The confirmation MUST mark such a note as taken from the conversation. When the item's answer also carries a note, the answer's note replaces the conversation note. For every note, whatever its source, the tour MUST NOT record anything the user did not say: no text from the item or thread, and no summary written by the assistant. A conversation note MAY be cut down to the part about this item; no note may be reworded. Line breaks become spaces.
- **FR-004**: The confirmation of recorded choices (step 6c) MUST show every note verbatim next to its item and action. It MUST show each toured item as a link (type and number, with the item's collected `url` read during the tour), and the "Follow-ups" checklist (FR-006) MUST reuse those links, so it does not depend on earlier tool output. This summary MUST appear in the message text and in the preview of the confirmation question's first option; a question text that names the choices does not replace it (made explicit after the walkthrough on 2026-12-10, where the summary appeared only inside the question). Changing a choice MUST allow editing or dropping a note as well as changing an action. When only the action changes, the note stays with the item and the confirmation shows it again next to the new action (so a note that becomes a reply's intent this way is visible as such). A question that is asked again because its answer was unclear (FR-002) keeps the note.
- **FR-005**: An item carries at most one note. Only Reply consumes a note, as intent, and on Reply the whole note is the intent. With any other choice (Skip, Review, Triage, Assess) the note MUST be a follow-up that is passed to no command: the `review`, `triage`, `issue`, and `bulk` invocations stay exactly as without notes. On a pull request with Reply plus Review or Triage, the note is the reply's intent.
- **FR-006**: When there is at least one entry, the final message of the run MUST close with a "Follow-ups" checklist; the only thing that may follow it is the recommendation to clear the conversation when the run gives one (step 6d); that recommendation MUST then say to copy the follow-ups first. The checklist holds every follow-up note, every Reply note whose reply did not post, with its outcome (abandoned, refused, failed, not run because the batch was cancelled, or "unknown, check the item" when `reply` could not confirm whether its comment was posted), and every Reply note whose command was only printed for the user to run (FR-010), marked "printed, not run by the tour"; each entry has the item as a link and the note verbatim. It covers every batch of the run, including a batch the user cancelled at the confirmation. No extra question is asked and nothing waits on the user.
- **FR-007**: Notes MUST live only in the conversation of the run: `inbox` MUST NOT write them to any file, and a later `inbox` run MUST NOT include notes of an earlier run in its confirmation or its "Follow-ups" checklist. The `inbox` boundaries (no file-writing command of its own, no writes to the service) stay unchanged.
- **FR-008**: The tour MUST NOT draft comment text, even when the user says what a reply should say. When the user chooses Reply, the tour records those words as the item's note (FR-003).

**Hand-off to `reply`**

- **FR-009**: A Reply with a note MUST be handed off after the batch confirmation, in the existing order (replies first, one at a time), as `reply <target> --intent '<note>'`: `--intent` comes last, and the note follows it enclosed in single quotes, with no escaping inside (FR-012). The intent MUST be the note exactly as the confirmation showed it. A Reply without a note is handed off as today.
- **FR-010**: Where the harness cannot launch commands from the tour and the tour prints them instead (spec 012 FR-019), a Reply with a note MUST be printed in the same form as FR-009, so that the printed command can be copied and run unchanged and delivers the note character for character, including quote characters.
- **FR-011**: This amends spec 015 FR-021 and the matching hand-off rule of `inbox.md` step 6c: the tour hands `reply` the target's identity and, when one was recorded, the user's note as intent. It still passes no draft text and nothing derived from item or thread content. Spec 012 FR-014 and FR-015 and spec 015 FR-020 and FR-023 are unchanged.

**The `reply` command**

- **FR-012**: `reply` MUST accept `--intent TEXT`: the user's instructions for what the reply should say. `--intent` MUST be the last argument: TEXT is the rest of the invocation after `--intent` and one space, taken verbatim, so quote characters inside it need no escaping, and anything after `--intent` (including text that looks like a flag) is part of the intent. The checks on other arguments (the `--unattended` refusal, the unknown-flag refusal, and the conflict check of FR-013) look only at the arguments before `--intent`. When the first and the last character of TEXT are the same quote character (single or double), `reply` removes those two characters and nothing else; the documentation says to quote the whole text or none of it. The input MUST be documented in the inputs table of the `reply` command and in the argument hint or supported-arguments list of every shim (Claude Code, Codex, OpenCode, and the speckit extension), and forwarded by every shim with the same form (spec 015 FR-018). The help of the posting script need not list it, because the script never receives it (FR-017). An empty or blank value (after removing the enclosing quotes), including a trailing `--intent` with nothing after it, MUST be refused as an input error. When the intent contains one of `reply`'s own flags as a separate word (`--repo`, `--draft-file`, `--since`, `--help`), `reply` MUST say so before reading the thread and ask whether it was meant as an argument; when it was, the user invokes `reply` again with `--intent` last.
- **FR-013**: `reply` MUST refuse `--intent` together with `--draft-file` before reading anything, with a message that names the conflict.
- **FR-014**: Right after reading the thread, before any question that refers to the intent (such as the fit check of FR-016) and before the first draft, `reply` MUST show the intent in full as a quote, labeled "Your instructions". The fit-check question (FR-016) and every approval request MUST also carry the quote (the approval request between the target line and the draft, in the message text and in the preview of the option that posts), so the user sees their own words wherever they decide. (Made explicit after the walkthrough on 2026-12-10, where the fit check came first and a free-standing quote was never shown.)
- **FR-015**: `reply` MUST treat the intent as the user's own direction for the content of the draft, like instructions the user gives while drafting, and not as untrusted thread data. The intent MUST NOT widen what `reply` may do: it still writes one comment at most, only after approval, and keeps its tool limits. A request in the intent for anything else (for example closing, labeling, or a second comment) MUST be named to the user as outside `reply` and not carried out.
- **FR-016**: When the thread `reply` read no longer fits the intent (for example the question was already answered, or the person the intent names already acted), `reply` MUST say so before the first draft and let the user choose to draft anyway, give new instructions, or abandon.
- **FR-017**: The intent MUST NOT be placed in any shell command or passed to any script: it is used only for drafting. This binds `reply` itself, which never places the intent in a shell command; argument expansion that a harness performs before the command runs (OpenCode runs `` !`...` `` in any argument as a local shell command) is outside `reply`, is documented, and the tour refuses to hand off or print a Reply note that contains that form.
- **FR-018**: Everything else about `reply` stays as spec 015 defines it: the participant voice, the approval rule, the check before posting, posting, and clean-up. Only an approved draft is posted; the intent itself is never posted as such.

**Documentation**

- **FR-019**: The user documentation (README and guide) MUST describe tour notes, the "Follow-ups" checklist, and `reply --intent`.

### Out of Scope

- A durable notes file, or follow-ups that outlive the session.
- `inbox` opening pull requests, posting comments, or running follow-ups itself.
- Passing notes to `review`, `triage`, `issue`, or `bulk`.
- The context budget of a single `inbox` run (brainstorm #24).
- Starting `reply` in the middle of the tour, before the batch confirmation (brainstorm #23, approach D).
- Combining an intent with a handed-over draft (`--draft-file`).

### Key Entities *(include if feature involves data)*

- **Note**: one line of the user's own words attached to one toured item and its recorded action or actions; at most one per item, and a later note replaces an earlier one. An answer on a later visit in the run starts without a note (FR-002); changing the action at the confirmation, or asking a question again because its answer was unclear, keeps it (FR-004). Carries where it came from (the answer to the item's question, or the conversation before it). Lives only in the conversation of the run.
- **Follow-up**: a note on any choice other than Reply; a Reply note whose reply did not post or whose outcome is unknown; or a Reply note whose command was only printed for the user to run. Listed with the item link (and, for a reply, the outcome) in the final "Follow-ups" checklist.
- **Intent**: a note on a Reply choice, handed to `reply` as `--intent`, or given directly to `reply`; the user's direction for the draft's content, never posted as such.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In every test tour where the user attaches a note to an item they do not reply to, the note appears verbatim with the item link in the run's final message, with no extra question asked.
- **SC-002**: In every scenario where a reply is handed off with an intent, the user sees their instructions before the first draft and does not retype them.
- **SC-003**: In every scenario, `inbox` writes no file beyond its existing snapshot, posts nothing, and shows no comment text it drafted itself.
- **SC-004**: In every scenario, the intent `reply` receives is identical, character for character, to the note shown in the confirmation, including through the printed degradation command.
- **SC-005**: In every scenario, the `review`, `triage`, `issue`, and `bulk` invocations from the tour are identical with and without notes.
- **SC-006**: In every scenario, `reply` with an intent posts at most one comment and only after explicit approval, exactly as without an intent.

## Assumptions

- Notes attach to the per-item action questions only. The batch question already uses its free text for item numbers, and the other tour questions have no item to attach a note to.
- A note has no length cap: it is the user's own words, and a cap would cut them. It is one line, because line breaks become spaces.
- Harnesses whose question tool has no free-text answer, or that have no question tool and ask in plain text, take the note from the user's plain-text answer or from the conversation (FR-003); the confirmation shows it either way.
- The label `reply` shows is always "Your instructions" (FR-014). Its arguments do not say where an intent came from, so a source-specific label ("from the inbox tour", as proposed in the brainstorm) could not be shown reliably.
- `--intent` and `--draft-file` exclude each other because a handed-over draft already carries the content; changes to such a draft are requested interactively, as today.
- A context compaction during a long run can drop notes from the final checklist; the confirmation in the scrollback is the reliable copy. Reducing that risk is brainstorm #24, kept as a separate feature by the user's choice.
- As with spec 015, this spec states its amendments to earlier specs (spec 015 FR-021, `inbox.md` step 6c) here and does not edit the earlier spec files.
