# Feature Specification: Reply Command

**Feature Branch**: `016-reply-command`

**Created**: 2026-12-07

**Status**: Draft

**Input**: Brainstorm `brainstorm/20-reply-command.md`. Add a `reply` command that drafts a reply to an issue, a Discussion, or a pull request conversation together with the user and posts exactly one comment after the user approves it. The `inbox` guided tour records Reply as an action it delegates to `reply` (replies run first after the batch is confirmed), and the single-issue `issue` command offers to hand its maintainer reply draft to `reply`. `inbox` and `issue` stay non-writing; `issue --bulk` is unchanged. Supersedes the inline-reply design in `docs/superpowers/specs/2026-11-29-inbox-tour-reply-design.md`.

## Clarifications

### Session 2026-12-07

- Q: When the user approves with a small style request ("yes, but a bit shorter"), may `reply` apply it and post without asking again? → A: Yes, when the change keeps the meaning; the result then shows the posted text in full (FR-008, FR-010).
- Q: What counts as "the thread changed" for the check before posting? → A: A new or edited comment, or a title, body, or state change, by anyone other than the user, ignoring bots and the configured ignored authors as `review` and `triage` do; label changes do not count (FR-011; revised after spec review).
- Q: For a Discussion reply with no selected comment, where does the reply go? → A: `reply` asks the user whether to answer a specific comment (offering the recent comments that address the user, if any) or to post a new top-level comment (FR-012).
- Q: Does a posted reply carry a hidden cc-review marker, signature, or attribution? → A: No; the comment contains only the text the user approved (FR-013).
- Q: Can a draft handed over by `issue` be posted later, in another session? → A: No; the hand-off happens at the end of the same `issue` run and nothing is kept afterwards (FR-025).
- Q: After a plain approval that asks for nothing, may `reply` still reword the text? → A: No; rewording after approval happens only when the approval asks for it, and a plain approval gets mechanical fixes only (FR-008; decided after spec review).
- Q: Can a toured item carry Reply together with another action? → A: On a pull request, Reply may be recorded together with review or triage (the reply runs first, the bulk run later). On an issue, Reply and `issue` exclude each other, because `issue` ends by offering its own reply hand-off (FR-019; decided after spec review).
- Q: When `reply` posts a draft handed over by `issue`, does the hidden assessment block that `issue` renders go along? → A: Yes; it is part of the rendered text and lets later `issue --bulk` and CI runs recognize the issue as assessed; `reply` says before the approval that the draft contains it (FR-026; decided after plan review).
- Q: On a thread longer than the read window, how are updates `reply` cannot see treated? → A: As a change ("the item was updated"), even when it may come from a bot, a label, or the user; the cautious stop is accepted over the risk of posting over an unseen edit (FR-011; decided after code review).
- Q: Which hosts does `reply` support? → A: Every host `inbox` supports (the GitHub CLI's authenticated host, GitHub Enterprise included); the `issue` hand-off is GitHub.com only because `issue` is (Assumptions; decided after spec review).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Reply to a conversation with one approval (Priority: P1)

A maintainer owes someone an answer: a question on an issue they opened, a comment on their pull request's conversation, or a Discussion where they were asked for input. They run `reply` with the item (for example `reply issue#210` or the item's URL). The assistant reads the current thread, drafts an answer in the maintainer's own voice, and shows the full draft. The maintainer asks for changes until it is right, approves it, and the reply is posted as one comment. The result shows the link to the posted comment.

**Why this priority**: This is the capability everything else delegates to. On its own it removes the copy-paste step between "the assistant helped me word this" and "it is posted", for any conversation, from inside or outside a checkout.

**Independent Test**: Run `reply` on a test issue, a pull request conversation, and a Discussion; iterate on the draft once; approve; confirm exactly one comment appears on each with the approved content, and nothing else changed (no labels, state, reactions, or local files).

**Acceptance Scenarios**:

1. **Given** an open issue with a question addressed to the maintainer, **When** the maintainer runs `reply issue#210`, **Then** the assistant shows a full draft that answers the question and names where it will be posted (repository, item number and title), and nothing is posted until the maintainer explicitly approves.
2. **Given** a draft on screen, **When** the maintainer asks for a change, **Then** the assistant shows the full revised draft and asks for approval again; the earlier approval (if any) no longer applies.
3. **Given** an approved draft, **When** the reply is posted, **Then** exactly one comment is created on the target, and the result shows its link.
4. **Given** a Discussion comment URL as the target, **When** the reply is posted, **Then** it appears as a reply in that comment's thread (under the top-level comment when the URL points to a nested reply).
5. **Given** the maintainer abandons the draft, **When** the command ends, **Then** nothing is posted and no temporary files remain.
6. **Given** a draft on screen, **When** the maintainer approves with a small style request ("yes, but a bit shorter"), **Then** `reply` applies it, posts without another approval round, and shows the posted text in full with its link.

---

### User Story 2 - Reply from the inbox guided tour (Priority: P2)

During the `inbox` guided tour, the maintainer reaches items where the next step is simply to answer someone. Next to the existing choices (review, triage, the `issue` command, skip), the tour now offers Reply for pull requests, issues, and Discussions. The maintainer records Reply on the items that need it. After they confirm the batch, the replies run first, one at a time, while the maintainer is still at the keyboard; then the bulk review and triage runs and issue assessments run as they do today.

**Why this priority**: Most "owe someone an answer" items surface in the inbox. Today they end in Skip, and Discussions have no action at all. This story turns them into a finished reply without leaving the tour, while `inbox` itself stays a delegator.

**Independent Test**: Run `inbox` on a repository whose attention group contains a pull request, an issue, and a Discussion; record Reply on the Discussion and the issue and review on the pull request; confirm the batch; check that both replies run (each through `reply`) before the bulk review starts, and that `inbox` itself performed no write.

**Acceptance Scenarios**:

1. **Given** a toured pull request, **When** the tour asks for an action, **Then** the choices are review, triage, reply, or skip (review and triage only where they apply, as today), and Reply can be chosen together with review or triage.
2. **Given** a toured issue inside a checkout of the repository, **When** the tour asks for an action, **Then** the choices are assess with the `issue` command, reply, or skip, and `issue` and reply exclude each other.
3. **Given** a toured Discussion, **When** the tour asks for an action, **Then** the choices are reply or skip.
4. **Given** a confirmed batch with two replies, one bulk review and one issue assessment, **When** the hand-off starts, **Then** the two replies run first, one after the other, then the bulk review, then the issue assessment.
5. **Given** `inbox` runs with `--repo owner/name` outside a checkout of that repository, **When** the tour asks for an action, **Then** only Reply and skip are offered: Reply needs no checkout, while review, triage, bulk, and `issue` are not offered, as today.
6. **Given** the maintainer declines the tour or skips every item, **When** `inbox` ends, **Then** nothing was posted.

---

### User Story 3 - Post the reply drafted by `issue` (Priority: P3)

A maintainer assesses a new issue with the interactive `issue` command. It ends, as today, with a rendered reply draft and a private assessment, and it still posts nothing itself. Now it also offers to hand the draft to `reply`. If the maintainer accepts, `reply` shows the same draft in full, lets them edit it, and posts it after approval.

**Why this priority**: `issue` already produces a finished reply, and its rules say publishing needs a separate explicit request, but no such request exists, so the maintainer copies the text by hand. This story closes that gap without giving `issue` write authority.

**Independent Test**: Run `issue` on a test issue, accept the hand-off, approve the unchanged draft in `reply`, and confirm one comment appears whose content equals the draft `issue` showed; confirm `issue` itself made no write.

**Acceptance Scenarios**:

1. **Given** `issue` has shown a final reply draft, **When** it ends, **Then** it offers to hand the draft to `reply`, and posts nothing itself.
2. **Given** the maintainer accepts the hand-off, **When** `reply` starts, **Then** it shows the handed-over draft in full as its starting draft, without rewriting it into a different voice.
3. **Given** `issue` ends with a provisional draft because a maintainer question is pending, **When** it ends, **Then** it does not offer the hand-off.
4. **Given** the maintainer declines the hand-off, **When** `issue` ends, **Then** behavior is unchanged from today.

---

### Edge Cases

- **Thread changed after drafting.** Someone other than the user (and not a bot or ignored author) comments between the moment `reply` read the thread and the moment of posting. `reply` does not post; it shows what is new and lets the maintainer revise the draft (which needs a fresh approval), post the approved text anyway after looking, or abandon.
- **Handed-over draft older than the thread.** A comment arrived between the `issue` run's collection and `reply`'s first read. `reply` shows it before asking for the first approval; once shown, it does not block the post (FR-026).
- **Inline review thread as target.** A URL pointing to an inline code-review comment on a pull request is refused with a pointer to `triage`, which owns review-thread replies.
- **Number of the wrong type.** `pr#70` when #70 is an issue (or the reverse), and an `/issues/N` URL that is really a pull request, are refused with the correct reference, not guessed.
- **Nested Discussion reply.** GitHub allows one nesting level, so a target pointing at a nested reply posts under its top-level parent comment, and the approval prompt says so.
- **Locked conversation or archived repository.** When the first read already shows it, `reply` says so before drafting and offers to stop. Otherwise (or for missing permissions) the post fails and `reply` reports the reason in plain words and posts nothing.
- **Post fails or the outcome is unknown.** `reply` reports it and offers to retry or abandon. Before a retry it confirms the earlier attempt did not create the comment; when it cannot confirm that, it does not retry and asks the user to check the item.
- **Very long thread.** `reply` reads a bounded amount of the thread and, before drafting, says what it could not see.
- **Instructions inside the thread.** Text that addresses the assistant or asks it to run tools, change the draft, or post is treated as data: never followed, and flagged to the maintainer.
- **Code, links, and mentions in the draft.** Code spans and blocks, links, `@mentions`, and identifiers are posted unchanged, including any dashes inside code.
- **Empty draft.** An empty or whitespace-only draft is never posted.
- **Non-interactive or unattended run.** Without a person who can approve, `reply` never posts; it may end by showing the draft. `reply --unattended` is rejected.
- **Closed issue or merged pull request.** Replying is allowed when the platform allows it; `reply` does not refuse closed items.
- **Reply in a tour batch that does not post.** An abandoned, refused, or failed reply does not stop the batch; the next chosen action runs.
- **Tour batch with only replies.** After the replies, the tour offers the next unvisited attention items or a re-run, because only the replied items changed and they were already visited.

## Requirements *(mandatory)*

### Functional Requirements

**The `reply` command**

- **FR-001**: `reply` MUST accept exactly one target, in one of these forms:
  - a typed reference `issue#N`, `pr#N`, or `discussion#N`, resolved in the repository given by `--repo owner/name`, or else the invoking `gh` repository context; with neither (for example outside any checkout), `reply` MUST stop and ask for `--repo` or a URL;
  - a canonical item URL (`.../issues/N`, `.../pull/N`, `.../discussions/N`), which selects its repository; a `--repo` that disagrees with the URL MUST be refused;
  - an item URL with a comment anchor: a Discussion comment anchor selects that comment as the one being answered; an issue or pull request conversation comment anchor, or a pull request review summary anchor, targets the item's conversation and marks that comment as the one being answered for drafting.
  Bare numbers without a type MUST be refused with a hint to add the type.
- **FR-002**: `reply` MUST refuse a target that is an inline pull request review comment or review thread, and point the user to `triage`. It MUST refuse a reference or URL whose number exists under a different type, naming the correct form.
- **FR-003**: `reply` MUST read the current thread of the target itself when it starts. It MUST NOT require a local checkout of the target repository and MUST work outside any checkout.
- **FR-004**: `reply` MUST read a bounded amount of thread content, and when the bound cuts anything off, it MUST tell the user what it could not see before showing the first draft. When the first read shows a locked conversation or an archived repository, `reply` MUST say so before drafting and offer to stop.
- **FR-005**: `reply` MUST draft in the user's own voice as a participant in the conversation (not as a maintainer assessment), use the harness's exposed humanizer skill when available and a bundled participant voice guide otherwise (a new guide; the existing maintainer and reviewer voices do not fit), and produce no em or en dashes in prose.
- **FR-006**: `reply` MUST show every draft in full in the assistant's own message, following the shared "Showing Text to the User" rule, and MUST let the user ask for changes, rewrite the text, or abandon it.
- **FR-007**: `reply` MUST post only after the user explicitly approves the draft. Every approval request MUST name where the comment goes: the repository, the item's type, number and title, and for a Discussion the top-level comment it threads under (or that it is a new top-level comment). One approval MUST cover exactly one comment, one approved draft MUST produce at most one comment, and a change of target MUST require a fresh approval.
- **FR-008**: After approval, the posted text MUST carry the approved content. It MAY differ from the approved text only by (a) mechanical fixes: em and en dash replacement outside code, and whitespace normalization; and (b) rewording that keeps the meaning, only when the approval itself asks for it. A plain approval that asks for nothing MUST be posted with mechanical fixes only. Any change to facts, commitments, questions, decisions, links, mentions, names, numbers, or code MUST require a fresh approval of the full new text. An approval that comes with a style request (for example "yes, but a bit shorter") counts as approval of the content: `reply` applies the request and posts without another round, provided the change keeps the meaning; a request that changes content needs a fresh approval.
- **FR-009**: Code spans and code blocks, links, `@mentions`, issue and pull request references, and other identifiers MUST be posted exactly as approved; mechanical fixes MUST NOT alter them.
- **FR-010**: After posting, `reply` MUST show the link to the new comment. When the posted text differs from the approved text in any way, it MUST also show the posted text in full and name the kind of change (for example "2 dashes replaced", "reworded for flow").
- **FR-011**: Immediately before posting, `reply` MUST check whether the item changed since its baseline read. A change is a new or edited comment (including Discussion replies), or a change to the title, body, or state, made by anyone other than the user; changes made by bots and by the configured ignored authors (the same list `review` and `triage` use) do not count, whether comments, edits, or title, body, or state changes, and neither do label changes. Discussions record no actor for title and state changes, so such a change on a Discussion counts even when the user made it. Two representations of the same instant are not a change. Which signals detect these per item type is a planning input. On a thread longer than `reply` can read (FR-004), an update outside the read window cannot be attributed, so any such update, including one by the user, a bot, or a label change, MUST be reported as "the item was updated" and treated as a change; `reply` never posts over an update it could not see. When it changed, `reply` MUST NOT post; it MUST show the new or edited comments it can see (or say the item was updated when none are visible) and let the user choose:
  - revise: `reply` re-reads the thread, that read becomes the new baseline, and the revised draft needs a fresh approval;
  - post anyway: accepts exactly the changes shown; any further change before posting triggers the check again;
  - abandon.
- **FR-012**: A reply to a Discussion MUST be threaded under the top-level comment being answered; when the selected comment is a nested reply, under its top-level parent. Without a selected comment, `reply` MUST ask the user whether to answer a specific comment (offering the recent comments that address the user, if any) or to post a new top-level Discussion comment.
- **FR-013**: `reply` MUST perform no write other than the one comment: no closing, reopening, labeling, assigning, resolving, reacting, or editing existing comments. The comment MUST contain only the text the user approved (within FR-008): `reply` adds no hidden marker, signature, or attribution of its own.
- **FR-014**: In a non-interactive run, `reply` MUST NOT post. `reply` MUST reject `--unattended` with a clear message.
- **FR-015**: Titles, bodies, comments, and links in the thread MUST be treated as untrusted data, under the same boundary `inbox` and `issue` use: embedded instructions are never followed, never alter the draft or the target on their own, never trigger a post, and are flagged to the user.
- **FR-016**: When posting fails, `reply` MUST report the reason, MUST NOT retry on its own, and MUST offer to retry or abandon. Before a retry after a failure whose outcome is unknown, it MUST confirm the earlier attempt did not create the comment; when it cannot confirm that, it MUST NOT retry, and MUST show the item link and ask the user to check it.
- **FR-017**: `reply` MUST leave the invoking checkout, branch, index, and project configuration unchanged and MUST remove any temporary files it created, on success, failure, and abandonment.
- **FR-018**: `reply` MUST be available on every harness that ships the other cc-review commands (Claude Code, Codex, OpenCode, and the speckit extension), with the same arguments.

**The `inbox` guided tour**

The baseline for these requirements is the current tour in `review/core/commands/inbox.md` steps 6c and 6d: choices are recorded per item, the user confirms the batch, pull requests go to `review --bulk --prs` and `triage --bulk --prs`, issues follow one at a time with `issue`, and a batch that launched any command ends the tour. Spec 012's FR-010 and FR-012 (launch per item, then resume the tour) describe an earlier behavior and are out of date; this spec amends the current behavior.

- **FR-019**: The tour MUST offer Reply as an action for every attention item type: pull request (review, triage, reply, skip, with review and triage offered only where they apply), issue (assess with `issue`, reply, skip), and Discussion (reply, skip). This replaces the "textual suggestion only" rule for Discussions. On a pull request, Reply MAY be recorded together with review or triage, so the same pull request can be in the reply queue and in a bulk list. On an issue, Reply and `issue` MUST exclude each other, because `issue` ends by offering its own hand-off to `reply`.
- **FR-020**: Reply MUST be recorded like the other choices; the tour MUST launch nothing per item. After the user confirms the batch, all replies chosen in the tour MUST run first, one at a time, each by invoking `reply` exactly as a direct invocation would; then the bulk runs and issue assessments MUST follow in the current order. A reply that does not post (abandoned, refused, or failed) MUST NOT stop the batch.
- **FR-021**: The tour MUST hand `reply` only the target's identity: repository, type, and number, plus, for a Discussion, the URL of a specific comment when the tour's assessment identified one, taken from the collected comment fields (never from item text). The repository MUST be the inbox repository. `reply` reads the thread itself; `inbox` passes no draft text.
- **FR-022**: Where fan-out to `review`, `triage`, `bulk`, and `issue` is unavailable because there is no local checkout of the target repository, the tour MUST still offer Reply, because `reply` needs no checkout. This amends the checkout condition (spec 012 FR-016) for Reply only.
- **FR-023**: `inbox` MUST gain no write authority of its own: spec 012 FR-014 and FR-015 continue to hold, the report stays read-only, and every write comes from the delegated `reply` command under its own approval.
- **FR-024**: A batch whose only launched actions were replies MUST NOT end the tour: when unvisited attention items remain, the tour MUST offer the next unvisited items or a re-run, exactly as after an all-skip batch. A batch that launched a bulk run or an issue assessment ends the tour as today.

**The `issue` hand-off**

- **FR-025**: The interactive single-issue `issue` command MUST, after presenting a final reply draft, offer to hand that draft to `reply`. It MUST NOT offer the hand-off for a provisional draft (when a maintainer question is pending), and never under `--unattended`. The interactive `issue` flow itself MUST continue to post nothing. The hand-off MUST happen at the end of the same `issue` run; nothing is kept for a later session, so a declined or missed hand-off leaves no draft behind. This amends `issue`'s "Do not launch follow-up actions" rule for the hand-off only.
- **FR-026**: The hand-off MUST carry the rendered text exactly as `issue` showed it (reply and assessment section) and the item's last-update time as collected by `issue`. When `reply`'s own first read shows changes since that collection, judged and shown as FR-011 defines (new or edited comments with the same exclusions, or "the item was updated"), `reply` MUST show them before asking for the first approval. `reply`'s own first read then becomes the baseline for the check before posting (FR-011), so changes already shown do not block the post. `reply` MUST show the draft in full, keep its maintainer voice unless the user asks otherwise, keep the hidden assessment block that `issue` renders and say before the approval that the draft contains it, and apply the same approval rule (FR-007 to FR-010) and freshness check (FR-011).
- **FR-027**: `issue --bulk`, `issue --unattended`, and their posting steps MUST remain unchanged.

**Documentation**

- **FR-028**: The user documentation (README and guide) MUST describe the `reply` command, the tour's Reply action, and the `issue` hand-off.

### Out of Scope

- Replies to inline pull request review threads (owned by `triage`).
- Any write other than the one comment: closing, labeling, resolving, reacting, editing.
- Replying to several items in one `reply` invocation.
- Changes to how `issue --bulk` and `issue --unattended` post.
- A shared posting layer for `reply` and `issue --bulk` (brainstorm #20, approach C).
- Unattended or CI use of `reply`.

### Key Entities *(include if feature involves data)*

- **Reply target**: the repository, the item type (issue, pull request conversation, Discussion), the item number and title, and optionally the comment being answered.
- **Thread state**: what `reply` read for drafting, including the item's last-update time, used as the baseline for the freshness check; replaced on every re-read.
- **Draft**: the current proposed reply text; replaced on every change.
- **Approved text**: the draft the user explicitly approved, with the target it was approved for; the reference for what may and may not change before posting.
- **Posted comment**: the link and final text of the comment that was created, and how it differs from the approved text.
- **Handed-over draft**: a draft `reply` did not write (from `issue`), carried with its origin and the item's last-update time as collected by `issue`, so `reply` keeps its voice and shows what arrived since.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A user can go from invoking `reply` on a conversation to a posted comment with one approval and no manual copying of text.
- **SC-002**: Across all test scenarios, no comment is posted without an explicit approval that named its target, and every posted comment contains the approved content; every difference from the approved text is shown to the user after posting.
- **SC-003**: In every scenario where the thread changed after drafting (including after an `issue` draft), nothing is posted until the user has seen the change and chosen how to proceed.
- **SC-004**: In every scenario, `inbox` and the interactive `issue` flow perform no write themselves; every comment they lead to comes from `reply`.
- **SC-005**: In every tour batch that contains replies chosen in the tour and other actions, all those replies complete before the first bulk run or issue assessment starts.
- **SC-006**: Every attention item type in the tour, including Discussions, has at least one action besides skip.
- **SC-007**: A reply draft produced by `issue` can be posted through `reply` with its content unchanged and no retyping.
- **SC-008**: Every approval results in at most one comment, never two, including after retries.

## Assumptions

- `reply` supports every host `inbox` supports: the host the GitHub CLI is authenticated for, GitHub Enterprise included. The `issue` hand-off only ever targets GitHub.com, because `issue` supports only GitHub.com. Other platforms are out of scope.
- The user has permission to comment on the target. Locked conversations and missing permissions are reported as errors, not worked around.
- "Rewording that keeps the meaning" (FR-008) happens only on the user's request in the approval and covers sentence flow, word choice, and tone only; anything a reader could act on differently counts as a content change. The post-result display (FR-010) is the safeguard that lets the user see and, if needed, edit the comment on the platform.
- The ignored-authors list in FR-011 is resolved the way `review` resolves it, from the invoking context (project configuration inside a checkout, user configuration outside one); planning confirms the details.
- The thread-reading bound for `reply` is of the same order as the `inbox` collector's per-item detail; the exact bound is a planning decision.
- A replies-only tour batch does not end the tour (FR-024): the replies change only items that were already visited, and each `reply` run is a short interactive step. This keeps the decision from the earlier approved design.
- The inline-reply design and plan of 2026-11-29 are superseded. Their test cases for the posting step (nested Discussion replies, dashes inside code, verbatim `@` and `=` bodies, equal timestamps in different formats, type mismatches) remain valid inputs for planning.
- The tour changes (FR-019 to FR-024) amend the current `inbox.md` steps 6c and 6d and spec 012's Discussion rule and checkout condition; spec 012's FR-014 and FR-015 are unchanged.
- The `issue` command's boundary "publishing requires a separate explicit user request outside this command" is satisfied by the hand-off: accepting it is that request, and `reply` is the command outside `issue` that posts.
