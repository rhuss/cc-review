# Feature Specification: Inbox Decisive Context

**Feature Branch**: `022-inbox-decisive-context`

**Created**: 2026-12-24

**Status**: Draft

**Input**: User description: "Keep the decisive comments whole in the cc-review inbox. The inbox cuts long comments; sometimes the cut text is what decides who acts next, and the inbox recommends something on the strength of a fragment. The comments that decide the next action must be complete, and when they cannot be, the inbox says so and recommends nothing." Source: brainstorm/21-inbox-decisive-context.md (section "Decisions") and the maintainer's decisions of 2026-12-24.

## Definitions

- **User**: the authenticated GitHub user the inbox runs for.
- **Conversation**: an item's comments, a Discussion's comments, replies and accepted answer, and a pull request's review summaries. Inline review threads are not part of it.
- **Latest comment**: the newest comment, reply or accepted answer the user wrote in the conversation. A review summary is not a comment in this sense.
- **Collected**: read by the inbox within its existing activity limits (20 comments, 20 reviews, 20 review threads, 10 comments per thread plus the thread's first, 10 replies per Discussion comment).
- **Decisive window**: the set of texts of one item that decide who acts next (FR-002 to FR-005).
- **Bot text**: text whose author GitHub reports as a bot, or whose login ends in `[bot]`.
- **Decisive text incomplete**: the decisive window reaches past what was collected (FR-008).

## Clarifications

### Session 2026-12-24

- Q: What is the window when the user wrote the item but never commented? → A: The description counts as their latest text, so the window is the whole collected conversation.
- Q: What does spec 019's plan do with incomplete decisive text? → A: The item is `Uncertain`. The plan records no reply, and `--unattended` lists the item as needs attention with what is missing.
- Q: Does the `issue` command change? → A: No. It keeps its limit of 4,000 characters; lifting it is a possible follow-up.
- Q: May the feature add GitHub requests, markers or configuration? → A: No.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The follow-up to my comment is complete (Priority: P1)

The user commented on an issue with feedback. The author answers weeks later with a long, numbered follow-up. The inbox reads both comments in full, so its assessment says whether the follow-up answers the user's points instead of guessing from the first 1,000 characters.

**Why this priority**: this is the case that produced a wrong recommendation (the #4268 shape).

**Independent Test**: collect an issue where the user's comment and a later follow-up are both several thousand characters long, and compare the collected text with the original.

**Acceptance Scenarios**:

1. **Given** a long comment by the user and a longer human comment after it, **When** the inbox collects the item, **Then** both are complete to the last character.
2. **Given** a long human comment before the user's latest comment, **When** the inbox collects the item, **Then** it keeps today's limit of 1,000 characters.
3. **Given** a short later ping by the user ("any update?") after their long request, **When** the inbox collects the item, **Then** the long request is still complete.
4. **Given** a long bot comment after the user's latest comment, **When** the inbox collects the item, **Then** the bot comment keeps 1,000 characters and the decisive text still counts as complete.
5. **Given** a user who was only mentioned, assigned or asked for review and never commented, or who wrote the item and never commented, **When** the inbox collects the item, **Then** the description and every collected human comment are complete.

---

### User Story 2 - My review finding is complete (Priority: P1)

The user left a long inline review comment on somebody's pull request, and the requested fix is at its end. The author answers in the thread. The inbox shows the finding with the fix and the answer, both complete.

**Why this priority**: hand-written review comments have no other place in the tour where they are shown in full (the #5858 shape).

**Independent Test**: collect a pull request with an unresolved thread the user joined, whose requested fix sits after character 1,000.

**Acceptance Scenarios**:

1. **Given** an unresolved review thread the user wrote in, **When** the inbox collects the pull request, **Then** every collected human comment of that thread is complete, however the user's comment got there.
2. **Given** a resolved thread the user wrote in, **When** the inbox collects the pull request, **Then** the user's own comments are complete and the other comments keep 1,000 characters.
3. **Given** an unresolved thread the user never wrote in, also on the user's own pull request, **When** the inbox collects it, **Then** its comments keep 1,000 characters.
4. **Given** a long review summary the user wrote, **When** the inbox collects the pull request, **Then** the summary is complete.

---

### User Story 3 - No recommendation on a fragment (Priority: P1)

A busy issue has more than 20 comments since the user's last one. The inbox cannot know what the user said. It says so, names what is missing, links the item and recommends nothing. In the unattended sweep, nothing is posted for the item.

**Why this priority**: a confident recommendation on missing text is the failure this feature removes, and an unattended run could otherwise act on it.

**Independent Test**: collect an item whose latest comment by the user was not collected, and check the item's flag, its reason, and the documented report, tour and plan rules.

**Acceptance Scenarios**:

1. **Given** a user who commented before the 20 collected comments, **When** the inbox reports the item, **Then** it is an attention item with certainty `Uncertain`, "My take" recommends no action (neither Skip nor Reply), and the report names what is missing and links the item.
2. **Given** the same item in the tour, **When** its question is asked, **Then** no option is labelled "(Recommended)" and Skip is offered.
3. **Given** the same item with `--auto`, **When** the plan is built, **Then** the item is Skip with the missing text as the reason.
4. **Given** the same item with `--unattended`, **When** the run ends, **Then** nothing was posted for it and the outcomes list it as needs attention with what is missing.
5. **Given** an item that was not read before the shared time limit ran out, **When** the inbox reports it, **Then** the same rules apply.

### Edge Cases

- The user never commented and the conversation is longer than what was collected: the window is the whole collected conversation and the decisive text is complete. The existing notice about older comments stays.
- The inbox cannot tell whether the user commented earlier, because the search for the user's comments failed, lost a match, or was capped before it reached the item: with unread earlier comments, the decisive text is incomplete.
- A Discussion comment has more replies than were collected, and unread ones may be newer than the user's latest comment: incomplete.
- A pull request has more reviews than were collected, and unread ones may be newer than the user's latest comment: incomplete.
- A thread the user joined has comments between its first and its collected last ones: incomplete.
- More review threads exist than were collected, and the user has reviewed or may have reviewed the pull request: incomplete, because an unread unresolved thread may hold the user's comment. When all reviews were collected and all the user's inline comments are among the collected ones, nothing of theirs is unread and the text is complete.
- A resolved thread has unread comments: no effect. A resolved thread no longer decides who acts next.
- A person edits an older text after the user's latest comment: the window goes by the time a text was written, so the existing notice about shortened text is the only sign.
- A comment, the accepted answer, or a description that belongs to the window could not be read at all: incomplete.
- A deleted account's comment is human text.
- An item's decisive texts are too long to be read to the end: the assistant treats the item as incomplete instead of assessing a part. Nothing is shortened for it.
- The same comment appears twice in the collected data (a thread's first comment, a Discussion's answer): both copies are complete. A review summary repeated inside review threads is complete once and shortened elsewhere.
- Comments with the same timestamp as the user's latest comment belong to the window.
- An item that is stale and whose decisive text is incomplete is `Uncertain`; the close date is still shown as a fact.
- A Discussion with more top-level comments than were collected may have newer replies under an unread old comment. GitHub gives no sign of them without another request, so this stays the existing notice about unread activity and does not by itself make the decisive text incomplete.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Human text inside the decisive window MUST be kept whole, up to GitHub's own limit for one text (65,536 characters).
- **FR-002**: Everything the user wrote as a comment, reply, review summary or review-thread comment MUST be in the window, wherever it sits, including resolved threads.
- **FR-003**: When the user commented in the conversation, every conversation text from their latest comment on MUST be in the window. The description then keeps its limit of 2,000 characters.
- **FR-004**: When the user never commented in the conversation, the description and the whole collected conversation MUST be in the window. This includes items the user wrote.
- **FR-005**: Every unresolved review thread the user wrote in MUST be in the window as a whole. Threads the user never wrote in and other people's comments in resolved threads MUST stay outside.
- **FR-006**: Bot text MUST keep today's limits inside and outside the window, and a shortened bot text MUST NOT make the decisive text incomplete.
- **FR-007**: Text outside the window MUST keep today's limits, so that the total size stays bounded by the unchanged activity limits.
- **FR-008**: Each item MUST carry whether its decisive text is complete and, when it is not, a list of plain sentences naming what is missing. It is incomplete exactly when the window reaches, or may reach, past what was collected: the user's latest comment or later conversation texts were not collected, a review thread the user joined or may have joined was not collected in full, no review summary by the user was collected although an unread one may exist, or the item's conversation could not be read (including an expired time limit).
- **FR-009**: The decisive texts MUST be recognizable in the collected data, so that a briefing can quote exactly those.
- **FR-010**: The window MUST be decided only from the author, the bot test, timestamps, the resolved state, and the inbox's own search results; never from text content or cc-review markers.
- **FR-011**: An item with incomplete decisive text MUST be reported in "Needs your attention" with certainty `Uncertain`, ahead of every other assessment rule. Its "My take" MUST recommend no action, neither Skip nor Reply nor any other, name what is missing and link the item.
- **FR-012**: In the tour, the question for such an item MUST NOT label any option "(Recommended)"; Skip stays available along with the actions that apply.
- **FR-013**: In a plan, such an item MUST be Skip with what is missing as the reason in `--auto`, and needs attention with the same reason in `--unattended`. No reply, review, triage or assessment is recorded for it.
- **FR-014**: A briefing MUST state in one line whether the decisive text is complete, quote the decisive texts instead of paraphrasing them, and summarize the rest. Long decisive texts MUST be read completely, in parts when needed, before an item is assessed.
- **FR-015**: The coverage account MUST describe the window rule together with the existing limits.
- **FR-016**: The feature MUST add no GitHub request, no marker and no configuration, and MUST NOT change the `issue` and `reply` commands' own limits.

### Key Entities

- **Decisive window**: per item, the texts kept whole and recognizable as decisive.
- **Decisive completeness**: per item, a yes/no value with the list of missing parts.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In both example shapes (the long follow-up and the cut review finding), 100% of the human text in the window equals the original text.
- **SC-002**: 100% of items whose window reaches past the collected data are flagged, each with at least one sentence that names what is missing.
- **SC-003**: No text outside the window and no bot text is longer than before.
- **SC-004**: A run sends exactly as many GitHub requests as before.
- **SC-005**: An unattended run records no reply for any item with incomplete decisive text.

## Assumptions

- GitHub already returns full texts; the shortening happens only in the inbox.
- GitHub's search for "commented by the user" may also count review comments. A long pull request conversation can therefore be flagged although the user only commented inline. Saying "cannot be ruled out" is preferred to guessing.
- Every inline review comment belongs to a review by the same author, so a complete list of reviews with their numbers of inline comments shows whether a comment by the user is unread.

## Out of Scope

- The limits of the `reply` and `issue` commands. Lifting the 4,000 characters of `issue` is a possible follow-up.
- Reading more comments, or reading anything again during the tour.
- A "read in full" action in the tour.
- Marker policy.
