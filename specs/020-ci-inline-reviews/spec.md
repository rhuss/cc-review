# Feature Specification: CI Inline Reviews

**Feature Branch**: `020-ci-inline-reviews`

**Created**: 2026-12-19

**Status**: Draft

**Input**: Publish actionable CI review findings inline by default, as agreed in brainstorm #28. [Issue #51](https://github.com/rhuss/cc-review/issues/51)

## Clarifications

### Session 2026-12-19

- Q: What qualifies a finding as a recurrence? → A: The reviewer identifies the same underlying behavior in current diff evidence and names the exact earlier thread. The publisher checks that the root is the same open discussion on an earlier cc-review CI result, by review identity and author. A location match or an unverified identifier is insufficient.
- Q: Which submissions may fall back after GitHub rejects an inline location? → A: Only an explicit anchor rejection permits a bounded fallback. Preserve unaffected inline findings if the rejection identifies the affected ones. Recheck the PR and existing review before resubmitting. For an indeterminate response, reconcile first and leave a retryable outcome if publication is unconfirmed.
- Q: Which diff locations qualify for inline comments? → A: Use a new-side anchor on a changed line. A range can include surrounding context within the same hunk. If only one line remains a valid changed anchor, use that line. A deletion-only finding stays in the review body.

## User Scenarios & Testing

### User Story 1 - Act on findings in Files changed (Priority: P1)

A PR author reads each new actionable CI finding beside the relevant code and can reply or resolve it in GitHub. One submitted review contains the overall assessment and any findings that cannot go inline. The sticky CI comment shows run status.

**Why this priority**: Authors can address findings where they see the code.

**Independent Test**: Review a PR with one finding on a changed line and one that lacks a valid location. Inspect the submitted review, its thread, and the status comment.

**Acceptance Scenarios**:

1. **Given** a new actionable finding with a valid changed line or range, **when** CI publishes the review, **then** the finding appears inline in a single submitted COMMENT review associated with the analyzed head.
2. **Given** an actionable finding without a usable location or above the inline limit, **when** the review is published, **then** the review body includes it and its fallback reason.
3. **Given** a review with no new actionable findings, **when** it completes, **then** the overall assessment appears in the review body with zero new inline threads.

### User Story 2 - Continue an open discussion after a push (Priority: P2)

A PR author pushes a revision and can return to the original discussion when the same concern remains. A different or uncertain finding remains visible so the author can judge it.

**Why this priority**: A single thread preserves the author's discussion across revisions.

**Independent Test**: Review two heads with one verified carryover and one new concern, then inspect the second review and the earlier thread.

**Acceptance Scenarios**:

1. **Given** a CI-authored thread from a prior head that is still open and a finding supported by current code evidence for the same concern, **when** the new review is published, **then** its body links the earlier discussion, no new inline thread duplicates it, and the earlier thread is untouched.
2. **Given** a resolved, missing, foreign, or uncertain match, **when** the review is published, **then** it retains the finding as a new inline or summary finding and leaves existing conversations alone.
3. **Given** an open thread started by the configured CI reviewer, **when** automatic CI triage runs, **then** it neither replies to nor resolves that thread.

### User Story 3 - Retry publication (Priority: P2)

A maintainer can retry after an interruption without duplicate reviews or threads, and a review is withheld if the PR changes during analysis.

**Why this priority**: CI jobs can overlap or fail after GitHub has already accepted the review.

**Independent Test**: Simulate an interrupted response after GitHub accepts a review, and independently change the head while a result is being prepared.

**Acceptance Scenarios**:

1. **Given** the review was already submitted for the analyzed head, **when** publication is retried, **then** only one review and one copy of each inline thread exist.
2. **Given** the PR closes or changes head before publication, **when** the publisher checks the current state, **then** it withholds the stale review.
3. **Given** GitHub definitively rejects a comment location, **when** publication recovers, **then** identified rejected findings move to the review body and unaffected comments stay inline. When GitHub does not identify a location, the publisher can move the affected batch to the review body.

### Edge Cases

- A path can be renamed, deleted, outside the diff or paired with an invalid line or range. Use valid anchors from the reviewed diff or fall back to the review body.
- If the earlier thread becomes resolved or its root evidence changes before publication, present the current finding without linking it as an open carryover.
- An API response can be lost after GitHub accepted a review. Reconcile against the existing submitted review before any second submission.

## Requirements

### Functional Requirements

- **FR-001**: CI MUST propose an overall assessment and discrete actionable findings with optional diff locations. The publisher MUST validate the proposal and decide where each finding goes.
- **FR-002**: CI MUST default to inline threads for new actionable findings on valid locations tied to the analyzed head. Local and CI reviews MUST share diff-location validation where practical while preserving established local behavior.
- **FR-003**: The submitted review body MUST include the overall assessment, the observed check state, and actionable findings that exceed the inline limit or cannot be placed inline, with a reason for each fallback. Use the existing local default of 50 inline comments as the initial CI limit and prioritize higher severity when the limit is reached.
- **FR-004**: A review MUST link to the original open CI-authored thread only for a substantiated recurrence after a new push. Current code evidence and a verified thread identity are required. A location match alone does not establish recurrence. Findings with uncertain matches remain visible under FR-002 or FR-003.
- **FR-005**: The review operation MUST leave existing threads untouched. Automatic CI triage MUST leave threads opened by the configured CI identity untouched.
- **FR-006**: CI MUST publish the review body and inline comments together in a single commit-pinned COMMENT review and keep the sticky comment for run status. Existing review identity and deduplication semantics MUST protect retries, including when a legacy same-head review already exists.
- **FR-007**: CI MUST recheck that the PR is open and the head matches the analyzed commit before submitting, including a fallback submission.
- **FR-008**: CI MUST preserve findings if GitHub rejects their anchors. A confirmed, identifiable bad anchor moves its finding to the body while preserving unaffected inline comments. If GitHub confirms an anchor rejection but gives no way to identify it, the affected batch can go in the body. An indeterminate submission MUST be reconciled before another submission.
- **FR-009**: This feature MUST add no posted markers. Existing unattended permissions, evidence bounds, CI check timing, and COMMENT-only policy continue to apply.

### Key Entities

- **Actionable finding** represents a concrete concern, why it matters, and an optional diff location.
- **Existing discussion** is a GitHub review thread with an origin review, an author, and a current resolution state.
- **Submitted CI review** represents the assessed head, the assessment, inline findings, fallback findings, and links to verified existing discussions.

## Success Criteria

- **SC-001**: Every eligible new finding in an acceptance fixture appears in Files changed up to the inline limit, and all other actionable findings are visible in the submitted review body.
- **SC-002**: A verified recurrence leaves exactly one inline thread for that concern across two PR heads. An uncertain or ineligible match remains visible to the author.
- **SC-003**: An interrupted retry or duplicate event produces at most one submitted review per head and no duplicate inline threads. A review prepared for a stale head is withheld.
- **SC-004**: Automatic CI triage performs zero mutations on review threads opened by the configured CI reviewer.

## Assumptions

- GitHub Actions remains the host for CI review, and GitHub's PR review surfaces are the user interface.
- CI's current snapshot is the available evidence. This feature does not expand source access or change when CI runs.
- The CI sticky comment can retain historical summaries on existing PRs. New reviews publish their substantive content in the submitted GitHub review.
