# Feature Specification: Inbox Auto Modes

**Feature Branch**: `019-inbox-auto-modes`

**Created**: 2026-12-16

**Status**: Draft

**Input**: User description: "Inbox auto modes: two new flags for cc-review:inbox. --auto replaces the guided tour with an automatically decided plan (mapping each attention item's assessment to Review/Triage/Reply/Assess/Skip, stale items Skip with their decision, acceptance requests Reply in --auto and needs_attention in --unattended, issues in a needs-triage or not-accepted state map to Assess in --auto only) shown once for a single confirmation (Run these / Change a choice / Cancel), then hands off to the existing interactive commands for all attention items at once. --unattended runs the whole sweep with no human: hands off to the existing --unattended variants (review and triage bulk, issue), posts replies through a new unattended reply mode (Explicit-certainty items only, drafts from the thread alone, mandatory Source: disclosure line that is never configurable away, repository-level kill-switch checked by every unattended entry point at startup, triage hand-offs gated until spec 018 phase 3, CI output unchanged), and ends with an outcomes report (posted / needs_attention / skipped with reasons). Delivered as spec 019, built on spec 018 phase 1." Source: brainstorm/27-inbox-auto-modes.md.

## Definitions

- **Auto mode** (`--auto`): an inbox run in which cc-review itself records the action for every attention item (the plan), shows the plan once for a single confirmation, then hands off to the existing interactive commands.
- **Unattended mode** (`--unattended`): an inbox run that needs no human: the plan is decided as in auto mode and executed through the unattended variants of the delegated commands, including replies posted without approval.
- **Plan**: the recorded decision for one attention item: the item, its action or actions (Review, Triage, Reply, Assess, Skip), and, for Skip, the reason.
- **Attention item**: an item in the report's "Needs your attention" group, with the certainty (Explicit, Inferred, Uncertain) the report derives for it.
- **Disclosure line**: a visible `Source:` line appended to a comment that a local run posts without a human approving its text. It is disclosure in the sense of spec 018 (reader-facing, present in both posting modes, never configurable away), not a marker.
- **Kill-switch**: a per-repository configuration entry whose presence stops every unattended posting path for that repository.
- **Outcomes report**: the summary that ends an unattended run: one line per attention item with its outcome (posted, needs_attention, skipped) and a one-line reason.

## Clarifications

### Session 2026-12-16

- Q: Where does the user re-enter in `--auto`? → A: At exactly one confirmation of the whole plan; the delegated commands keep their own approvals.
- Q: Which gate controls where replies may be posted unattended? → A: The `--unattended` flag itself is the consent; each inbox run targets exactly one repository, so per-run consent is per-repository consent. A per-repository kill-switch, checked at startup by every unattended entry point, is the only exception.
- Q: Which items may be auto-answered? → A: Only items whose certainty is Explicit; Inferred and Uncertain items become needs_attention with reasons.
- Q: May an issue assessment run from an auto plan? → A: In `--auto` only, for issues whose triage state is needs-triage or not accepted; the user confirms the plan and the issue command still asks its own approvals. `--unattended` never executes Assess.
- Q: What happens to stale items? → A: They are never auto-replied. In `--auto` they map to Skip with the decision as the reason; in `--unattended` they surface in the outcomes as needs_attention.
- Q: Are triage hand-offs unattended? → A: Not yet: triage thread replies carry no visible disclosure today, so until spec 018 phase 3 lands, triage items in `--unattended` are needs_attention. Review hand-offs are unaffected because reviews already carry the attribution sentence.
- Q: Does the disclosure line change CI output? → A: No. It covers local runs posting under the user's own login; CI posts as the bot account and is unchanged.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - One-question sweep (Priority: P1)

The user runs `inbox --auto` after a few days away. The report looks exactly as always. Where the tour would ask one question per item, cc-review has already recorded an action per attention item from the report's own assessments and shows the whole plan at once: the PR with a current review request as Review, the PR with unresolved feedback as Triage, the two direct questions as Reply, the needs-triage issue as Assess, and the stale issue as Skip with "comment before <date> or let it close". One confirmation (Run these / Change a choice / Cancel); the user corrects one item through Change a choice, confirms, and the replies run first one at a time with their own approval prompts, then the bulk runs, then the issue.

**Why this priority**: it removes the tour's N+1 meta-questions while keeping every write approval, and it has no dependency on unattended posting or on spec 018 landing first.

**Independent Test**: run `inbox --auto` on a repository with attention items of every type; exactly one question is asked; the hand-offs behave exactly like the tour's.

**Acceptance Scenarios**:

1. **Given** a nonempty attention group, **When** the report ends, **Then** a plan lists one line per attention item in the recorded-choices format (link, action or actions, Skip reason) in report order, followed by one confirmation offering Run these, Change a choice and Cancel.
2. **Given** the confirmation, **When** the plan is shown, **Then** the full plan is in the message text and in the preview of the option that runs it, per the must-see-text rule.
3. **Given** Change a choice, **When** the user names an item, **Then** only that item's per-item question re-opens with note support, and the confirmation shows the updated plan.
4. **Given** Run these, **When** the hand-offs run, **Then** replies run first one at a time each with reply's own approval, then bulk review and triage, then issues one at a time; the Follow-ups checklist covers Skips and unposted replies.
5. **Given** a run in which no person can answer the confirmation, **When** the plan is ready, **Then** the plan is printed, nothing is handed off, and the run points at `--unattended`.

### User Story 2 - Nightly unattended sweep (Priority: P1)

The user schedules `inbox --repo owner/name --unattended` on their own repository. Overnight the run collects, assesses, decides the same plan, and executes it: it posts answers to the direct questions (each with the `Source:` line), sends eligible PRs to review in bulk unattended mode, records the needs-triage issue as needs_attention (no auto-assessment), and leaves the stale issue as a decision. In the morning the user reads the outcomes report: every attention item with posted, needs_attention or skipped and a one-line reason.

**Why this priority**: this is the fully unattended goal; scheduled sweeps are impossible today because reply refuses to post without approval.

**Independent Test**: run `inbox --repo <sandbox> --unattended` against a sandbox repository with seeded attention items; no question is asked; the outcomes report accounts for every item; every posted comment carries the `Source:` line.

**Acceptance Scenarios**:

1. **Given** an attention item with Explicit certainty whose next step is answering someone, **When** the run executes, **Then** a reply is drafted from the thread alone and posted with the `Source:` line.
2. **Given** items with Inferred or Uncertain certainty, **When** the run executes, **Then** no reply is posted for them and they appear in the outcomes as needs_attention with reasons.
3. **Given** a stale item, **When** the run executes, **Then** nothing is posted and the outcomes surface the decision (comment with substance or let it close).
4. **Given** PRs eligible for review, **When** the run executes, **Then** they are handed to review in bulk unattended mode; triage items stay needs_attention until spec 018 phase 3 lands.
5. **Given** no local checkout of the target repository, **When** the run executes, **Then** review, triage and issue items are needs_attention with reasons, while replies still run.
6. **Given** a repository with the kill-switch set, **When** the run starts, **Then** it stops with a clear error before any collection or posting.
7. **Given** the run finishes, **When** the outcomes are reported, **Then** every attention item appears exactly once with posted, needs_attention or skipped and a one-line reason, and every item not acted on is needs_attention.

### User Story 3 - Honest automation disclosure (Priority: P1)

Anyone reading a comment cc-review posted unattended can see that it was automated: the `Source:` line is always there, in both posting modes, and a repository that forbids AI disclosure never receives an auto-posted comment at all (the kill-switch exists for exactly that). CI bot comments keep their existing form.

**Why this priority**: automation without disclosure is an anti-goal of this feature; the disclosure line is what makes unattended posting acceptable at all.

**Independent Test**: run the unattended path against a sandbox and inspect every posted comment for the `Source:` line; then set the kill-switch and verify the run refuses to start.

**Acceptance Scenarios**:

1. **Given** a reply posted by an unattended local run in marker-free mode, **When** the comment is read, **Then** it carries the `Source:` line.
2. **Given** the same in marker mode, **When** the comment is read, **Then** the `Source:` line is equally present.
3. **Given** an unattended issue assessment comment (the single-item unattended issue path), **When** the comment is read, **Then** it carries the `Source:` line, while CI-posted comments are unchanged.
4. **Given** the kill-switch entry for the repository, **When** any unattended posting command starts (inbox unattended, directly invoked unattended reply, review, triage, issue), **Then** it stops with a clear error before posting anything.

### User Story 4 - Needs-triage issues reach the assessment command (Priority: P2)

In `--auto`, an issue whose triage state is needs-triage or not accepted maps to Assess, so the plan names the obvious maintainer action. The user still confirms the plan, and the issue command still asks its own approvals; nothing is assessed or labeled without that approval.

**Why this priority**: it completes the `--auto` mapping, but nothing else depends on it, so it can land after the P1 stories.

**Independent Test**: run `--auto` on a repository with a needs-triage issue; the plan says Assess; confirm and verify the issue command runs with its own approval flow; run `--unattended` and verify the same item appears as needs_attention.

**Acceptance Scenarios**:

1. **Given** `--auto` and an issue whose triage state is needs-triage or not accepted, **When** the plan is built, **Then** the issue's action is Assess.
2. **Given** `--unattended` and the same issue, **When** the run executes, **Then** no assessment is posted or labeled and the item is needs_attention with its reason.

### Edge Cases

- An empty attention group builds no plan; the report ends as today in both modes.
- Giving both flags behaves as unattended, because `--unattended` implies the auto-decision.
- A delegated command that stops early (a Stop, a rate-limit pause) ends only that command; the run continues with the remaining hand-offs and records the outcome.
- A reply that fails, is refused, or hits a locked or archived target is recorded with its outcome; the run continues.
- A Discussion whose assessment identified the comment being answered gets that collected comment URL handed over, as the tour does today.
- A pull request with both an Explicit question and triage eligibility gets both actions recorded; the reply part follows the Explicit rule and the triage part its own gating.
- A pull request whose only next step is asking a maintainer to accept a linked issue maps to Skip with that manual step as the reason.
- Where the harness cannot chain a hand-off, the exact command is printed as a text hand-off, replies first, as the tour's degradation does today.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The report (collect, assess, present) MUST be identical in all three behaviors: the default tour, `--auto` and `--unattended`.
- **FR-002**: With `--auto` or `--unattended`, the system MUST record one action per attention item by a fixed mapping from the item's assessment: a current review request to Review; unresolved actionable feedback on the user's own PR to Triage; a next step of answering someone to Reply; a stale item to Skip with its decision as the reason; an acceptance request to Reply in `--auto` and to needs_attention in `--unattended`; an issue in a needs-triage or not-accepted state to Assess in `--auto` only; anything uncertain, manual-only or without an applicable action to Skip with the reason. Multi-action combinations stay possible.
- **FR-003**: Without a local checkout of the target repository, the mapping MUST produce only Reply or Skip.
- **FR-004**: The plan MUST be shown as one line per attention item in the recorded-choices format, without per-item briefings and without notes, in report order.
- **FR-005**: `--auto` MUST ask exactly one confirmation: Run these, Change a choice, Cancel, with the full plan in the message text and in the preview of the option that runs it. Change a choice MUST re-open the per-item question only for the items the user names, with full note support.
- **FR-006**: On confirmation, `--auto` MUST hand off exactly as the tour does: replies first, one at a time and interactive, then bulk review and triage, then issues one at a time; a launched command that stops early ends only that command; the Follow-ups checklist covers Skips and unposted replies.
- **FR-007**: `--auto` and `--unattended` MUST cover all attention items at once; the no-flag tour keeps its batches unchanged.
- **FR-008**: `--unattended` MUST execute the plan without any confirmation: replies through the unattended reply mode, PRs to review in bulk unattended mode, issues to the issue command unattended, in the same order. Triage items MUST stay needs_attention until spec 018 phase 3 lands.
- **FR-009**: Only attention items whose certainty is Explicit MAY receive an auto-posted reply; Inferred and Uncertain items MUST become needs_attention with reasons.
- **FR-010**: The run MUST NOT post a reply whose only effect is resetting a stale timer; stale items MUST surface as a decision instead.
- **FR-011**: An unattended run MUST end with an outcomes report listing every attention item exactly once with posted, needs_attention or skipped and a one-line reason; every item not acted on MUST be needs_attention.
- **FR-012**: Every comment a local run posts without a human approving its text MUST carry the `Source:` line: unattended replies and unattended issue assessment comments now, unattended triage replies when their hand-offs unlock. Reviews' existing attribution sentence and finding lines satisfy this. The line MUST be present in both posting modes and MUST NOT be configurable away.
- **FR-013**: CI output MUST NOT change; the shared posting code MUST distinguish local unattended runs from CI runs.
- **FR-014**: The unattended reply mode MUST draft from the thread alone (no user intent exists to consume), in the participant voice, post exactly one comment carrying the `Source:` line, and fail closed with a needs-attention outcome on consequential unresolved judgment (a locked or archived target, an uncertain fit, anything the interactive flow would ask about). It MUST be directly invocable, MUST replace today's hard refusal, and is the only exception to reply's never-post-non-interactively boundary.
- **FR-015**: A per-repository kill-switch MUST stop every unattended posting path for that repository: inbox unattended, directly invoked unattended reply, and the unattended modes of review, triage and issue. The check MUST run at startup, before any collection.
- **FR-016**: `--unattended` MUST imply the auto-decision; giving both flags MUST behave as unattended; unknown flags MUST be refused as today.
- **FR-017**: In `--unattended`, Assess MUST never run; issues that would map to Assess MUST be needs_attention with their reason.
- **FR-018**: In a non-interactive run, `--auto` MUST print the plan and stop without handing anything off, pointing the user at `--unattended`.
- **FR-019**: The plan MUST NOT contradict the report: every recorded action MUST follow from the item's assessment as the report presents it, including its certainty and the shared PR review and triage assessment.

### Key Entities

- **Plan line**: an item link, its action or actions, and, for Skip, the reason; lives only in the conversation of the run.
- **Outcome**: posted, needs_attention or skipped, plus a one-line reason; the unattended run's record of what happened to an item.
- **Kill-switch entry**: a per-repository configuration value whose presence forbids unattended posting for that repository.
- **Disclosure line**: the `Source:` text appended to unattended posts; its exact wording is settled during planning.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An `--auto` run with N attention items asks exactly one question, where today's tour asks at least N+1.
- **SC-002**: A scheduled `--unattended` run completes with zero human interactions and accounts for every attention item in its outcomes report.
- **SC-003**: 100% of comments posted by local unattended runs carry the `Source:` line across a validation corpus covering both posting modes.
- **SC-004**: A kill-switched repository receives zero unattended posts across every entry point.
- **SC-005**: The no-flag tour passes its existing test suite unchanged.

## Assumptions

- Spec 018 phase 1 (posting modes, the local record, the disclosure definition, constitution amendment 1.0.1) lands before this feature is implemented; its configuration layer is reused for the kill-switch.
- The disclosure line is reader-facing disclosure under the amended constitution, not a marker; the marker and disclosure document gains its entry in the same change that introduces it.
- Each inbox run targets exactly one repository, which makes the per-run flag a per-repository consent in practice.
- The maintainer-queue widening of discovery remains out of scope and is recorded in `idea-inbox.md` (`maintainer-queue-inbox-scope`).

## Out of Scope

- Widening discovery beyond personally related items (the maintainer queue), including label-filtered sweeps over all issues and pull requests.
- Any change to CI bot comments or the CI proposal-only mode.
- Automatic code fixes, label changes or thread resolutions beyond what the delegated commands' existing unattended policies already allow.
- New mode-selection configuration beyond the kill-switch.
