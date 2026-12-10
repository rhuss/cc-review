# Feature Specification: Inbox Labels and Triage State

**Feature Branch**: `017-inbox-labels-triage-state`

**Created**: 2026-12-09

**Status**: Draft

**Input**: Brainstorm `brainstorm/22-inbox-labels-triage-state.md`. Let the `inbox` report and tour show each item's labels and a short triage state (needs triage, accepted, stale with its close date), read from collected facts instead of comment wording. For the user's own items, turn a stale close date or a missing acceptance into a concrete next step, but only where the project actually has such a step. Labels are interpreted by the model from their names and descriptions; there is no label configuration and no project's label names in core.

## Clarifications

### Session 2026-12-09

- Q: Which comment supplies the stale day count, given that people may also write "this will be closed in N days"? → A: Only a comment by the same account that added the stale label (recorded with the label event), posted between 60 seconds before and 10 minutes after the label event (stale bots post their comment just before they add the label; later reminders do not count); when several qualify, the one closest in time to the label event counts. Comments by anyone else never set a close date.
- Q: Does a missing acceptance move the user's PR into "Needs your attention" when it would otherwise be "Waiting on others"? → A: Yes, as Inferred. When an item is both stale with a close date and unaccepted, it stays Explicit and the next step names the close date first, then the acceptance request.
- Q: What triage state does an issue with no labels show in a repository with an acceptance step? → A: "not accepted" in detail blocks and briefings; in the brief lists only for the user's own issues.
- Q: Is a stale item still an attention item after a person commented since the label was added? → A: No. The comment resets the bot's inactivity clock, so the bot does not close it on the announced date; the state reads "stale, commented since <date>" (the report does not claim the label will be removed).
- Q: What does an issue show when its label list is cut off without the acceptance label, or could not be read? → A: "acceptance unknown", never "not accepted", and it never gets an acceptance next step.
- Q: How are PRs with several or no linked closing issues handled? → A: The next step names every unaccepted linked issue in the same repository ("Ask a maintainer to accept #X and #Y"). With no linked closing issue there is no acceptance next step, and the briefing notes that no linked issue was found.
- Q: How is the acceptance step inferred when the repository label set is unavailable or incomplete? → A: From every label of this repository seen in the run (the partial repository set, item labels, and the labels of same-repository linked issues); when no acceptance-like label is seen anywhere, no acceptance is suggested, and the coverage account says the inference was made on partial data.
- Q: Should the acceptance label be decided per item or once per repository? → A: Once per run from the repository's labels, stated in the report header (for example "Acceptance step: `<label>`, inferred from the label set" or "No acceptance step found"), and applied the same way to every item.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See labels and triage state per item (Priority: P1)

A contributor runs `inbox` on a repository and tours their attention items. For each item they want to know, without leaving the tour, whether it still needs triage, whether it was accepted, and whether a stale bot has marked it. Today the snapshot has no labels, so the tour can only guess from comment text.

**Why this priority**: Every other story depends on labels being collected and shown. On its own it already answers the question that started this feature ("does #5125 still need acceptance?").

**Independent Test**: Run `inbox` on a repository whose items carry labels. Confirm the per-item briefing lists the item's labels, each attention detail block and briefing shows a one-line triage state, and the brief lists show a state only when it says something.

**Acceptance Scenarios**:

1. **Given** an issue carrying a label whose name and description mean "needs triage", **When** the user tours it, **Then** the briefing lists the item's labels and states the triage state as needing triage.
2. **Given** an attention item with labels, **When** the report is shown, **Then** its detail block contains one "Triage state" line and no full label list.
3. **Given** an item in "Waiting on others" or "No current action" whose labels say nothing about triage or staleness, **When** the report is shown, **Then** no triage state appears for it; **and given** such an item that is stale or needs triage, **Then** a short state appears next to it.
4. **Given** an item without labels in a repository without an acceptance step, **When** it is shown, **Then** no triage state is invented for it; **and given** an issue without labels in a repository with an acceptance step, **Then** its detail block and briefing show "not accepted".
5. **Given** any `inbox` run, **When** it completes, **Then** no label was added, removed, or changed.

---

### User Story 2 - Stale close date on your own items (Priority: P1)

A contributor has an open issue that a stale bot marked inactive. They want the report to list it with the date it will be closed and the step that keeps it open, even when no human is waiting on them, because missing the date means losing the issue.

**Why this priority**: A missed close date is the most costly gap the tour showed, and it affects authored and assigned items alike.

**Independent Test**: Run `inbox` where the user authored or is assigned to an open item that carries a stale label and a stale-bot comment stating the day count. Confirm it appears in "Needs your attention" as Explicit with a close date computed from the date the label was added.

**Acceptance Scenarios**:

1. **Given** an open issue the user authored, marked stale on 2026-12-01, whose bot comment says it may be closed in 14 days, **When** the report is shown, **Then** the item is in "Needs your attention" with certainty Explicit and the next step "Comment before 2026-12-15 (or let it close)".
2. **Given** the same situation on an issue assigned to the user but authored by someone else, **When** the report is shown, **Then** the result is the same.
3. **Given** a stale item whose bot comment states no day count, **When** the report is shown, **Then** its triage state reads "stale since <date>" with no close date, and the stale label alone does not put it into "Needs your attention".
4. **Given** a stale item the user neither authored nor is assigned to, **When** the report is shown, **Then** staleness does not create an attention item.
5. **Given** a stale attention item, **When** the assistant gives its take, **Then** the take may recommend letting the item close.
6. **Given** a stale bot that posted its comment one second before it added the label, **When** the report is shown, **Then** the close date is still computed from that comment's day count.
7. **Given** a stale item the user authored, on which a person commented after the label was added, **When** the report is shown, **Then** it is not a stale attention item and its state reads "stale, commented since <date>".

---

### User Story 3 - Acceptance as a next step where the project has one (Priority: P2)

A contributor without write access has an open PR whose linked issue was never accepted, so the project's acceptance gate blocks it. They want the report to say which issue needs acceptance. For their own issue that they plan to implement, they want to be reminded to ask for acceptance first. In projects without an acceptance step they want no such advice.

**Why this priority**: It turns triage state into an action for contributors, but only matters in projects that gate contributions on acceptance, and it needs Story 1's facts.

**Independent Test**: Run `inbox` on a repository whose label set includes an acceptance label, as a user without write access, with an authored PR linked to an unaccepted issue. Confirm the next step names the issue to accept. Repeat on a repository without any acceptance-like label and confirm no acceptance advice appears.

**Acceptance Scenarios**:

1. **Given** a repository whose label set shows an acceptance step, a viewer without write access, and the user's open PR linked to an issue in the same repository that lacks the acceptance label, **When** the report is shown, **Then** the PR's next step is "Ask a maintainer to accept #X" with certainty Inferred.
2. **Given** the same repository and viewer, and the user's own open issue that lacks the acceptance label and whose body or the user's own comment states they intend to implement it, **When** the report is shown, **Then** the issue's next step includes asking for acceptance.
3. **Given** the same issue without any statement of intent to implement, **When** the report is shown, **Then** no acceptance step is suggested, and the triage state still shows that it needs triage or is not accepted.
4. **Given** a viewer with write, maintain, or admin access, **When** the report is shown, **Then** acceptance never appears as a next step and appears at most in the triage state line.
5. **Given** a repository whose label set shows no acceptance step, **When** the report is shown, **Then** acceptance is never suggested for any item.
6. **Given** another person's PR the user reviews, **When** the report is shown, **Then** acceptance of its linked issues never becomes a next step for the user.
7. **Given** the user's PR waiting on review, linked to two unaccepted issues, in a repository with an acceptance step and a viewer without write access, **When** the report is shown, **Then** the PR is in "Needs your attention" as Inferred with the next step "Ask a maintainer to accept #X and #Y".
8. **Given** any run, **When** the report header is shown, **Then** it states the inferred acceptance step (the acceptance label, or that none was found), so the user can check the inference.

---

### Edge Cases

- **Label added before the collected events.** The event that added a current label is older than the collected label events: the label is shown with an unknown added date, and no close date is computed from it.
- **Stale comment not collected.** The stale bot's comment is not among the collected comments: the item reads "stale since <date>" with no close date.
- **Close date today or past.** The computed close date has already been reached (the bot has not run yet): the item stays an Explicit attention item and the next step says the item can be closed at the bot's next run.
- **Stale PR that never closes.** A PR carries a stale label and the bot states no close date (as on openshell): it is not an attention item because of the label.
- **Large or unavailable label sets.** The repository defines more labels than the collection bound, or the label set cannot be read: the coverage account says so, and the acceptance inference falls back to every label of this repository seen in the run (FR-013).
- **Later reminder.** The account that added the stale label posts another "closes in N days" comment more than 10 minutes after the label: it sets no close date.
- **Cut-off or unreadable label list.** An issue's labels exceed the bound without showing the acceptance label, or could not be read: its state is "acceptance unknown", and no acceptance next step is suggested.
- **Someone else announces a close.** A person (not the account that added the stale label) writes "this will be closed in 7 days": no close date is derived from it.
- **More labels on an item than the per-item bound.** The briefing lists the collected labels and says that more exist.
- **Commented since stale.** A person other than the account that added the label commented after the stale label was added, but the bot has not run yet (stale bots ignore their own comments, even when they run under a regular user account): the item is not a stale attention item (FR-011); its state reads "stale, commented since <date>".
- **PR without a linked closing issue.** In a repository with an acceptance step: no acceptance next step; the briefing notes that no linked issue was found.
- **Stale and unaccepted.** The next step names the close date first, then the acceptance request, and the item stays Explicit (FR-015a).
- **Linked issue in another repository.** A PR's closing reference points to an issue in a different repository: its labels are shown, but no acceptance step is inferred from this repository's label set for it.
- **More linked issues than the bound.** The coverage account names the PR, and acceptance is only judged for the collected links.
- **Permission unavailable.** The viewer's permission level cannot be read: acceptance is never a next step in that run, and the coverage account says why.
- **Labels whose text addresses the assistant.** A label name or description contains instructions or tool requests: it is treated as untrusted repository text, never acted on, and mentioned in the item's assessment like other suspicious text.
- **Discussions.** Discussion labels are collected and shown in the briefing without an added date; stale and acceptance rules do not apply to Discussions.
- **Deleted or renamed label.** A label event names a label that the item no longer carries: it is ignored for the added-date of current labels.
- **Label removed and added again.** A stale bot removes its label on activity and adds it again later: the most recent adding event counts.

## Requirements *(mandatory)*

### Functional Requirements

**Collection**

- **FR-001**: The collector MUST record, for each collected issue, pull request, and Discussion, its current labels with name and description, within a per-item bound, and MUST say when the bound truncated the list.
- **FR-002**: The collector MUST record, for each issue and pull request, the date and account of the most recent event that added each current label, taken from the item's most recent label events within a bound; a label whose adding event was not collected MUST be recorded with an unknown date and account, never guessed ones. Discussion labels carry no added date or account, because the platform keeps no label events for Discussions.
- **FR-003**: The collector MUST record, for each collected pull request, its linked closing issues (number, link, repository) with their labels, within a bound, and MUST say when the bound truncated the list.
- **FR-004**: The collector MUST record once per run the repository's label set (names and descriptions) and the viewer's permission level on the repository, and MUST say when either is unavailable or the label set is incomplete.
- **FR-005**: The per-item facts of FR-001 to FR-003 MUST be gathered within the existing per-item detail request, adding no request per item. The repository facts of FR-004 MAY add at most five requests per run in total, with the permission level read together with the first page of the label set.
- **FR-006**: The collector MUST NOT derive a triage state, a close date, an acceptance verdict, or an acceptance-step verdict. It records facts only.
- **FR-007**: The snapshot scope MUST advertise the new bounds (labels per item, label events per item, linked issues per pull request, repository labels) alongside the existing detail bounds, and truncation MUST appear in the coverage warnings like other truncated activity.
- **FR-008**: Label names and descriptions MUST receive the same text sanitization as other collected text.

**Interpretation**

- **FR-009**: The `inbox` command MUST name a short triage state per item (for example "needs triage", "accepted", "acceptance unknown", "stale, closes 2026-12-15", "stale since 2026-12-01") from the item's label names and descriptions and the dates of FR-002, without any configured label mapping and without label names of any specific project written into the command or the collector.
- **FR-010**: The close date of a stale item MUST be the date its stale label was added plus the day count stated in a comment by the same account that added the label, posted between 60 seconds before and 10 minutes after the label event (stale bots post their comment just before they add the label; a later reminder sets no close date); when several comments qualify, the one closest in time to the label event counts. Comments by any other account MUST NOT set a close date. When no such collected comment states a day count, or the label's added date or account is unknown, the item MUST show no close date. The close date is the UTC calendar date of the label event plus the stated days, which is the earliest date the bot can close the item.
- **FR-011**: An open item that the user authored or is assigned to, carrying a stale label with a known close date, and with no comment by a person (not a bot account, and not the account that added the label) posted after the label was added, MUST appear in "Needs your attention" with certainty Explicit and a next step naming the date, for example "Comment before 2026-12-15 (or let it close)". When a person commented after the label was added, the item is not a stale attention item and its triage state reads "stale, commented since <date>" (the UTC date of that person's earliest comment after the label was added), because the comment resets the bot's inactivity clock and the bot does not close the item on the announced date. The report does not claim the label will be removed. Apart from FR-014 and FR-015, this is the only case in which labels alone create an attention item.
- **FR-012**: A stale label without a known close date MUST NOT by itself place an item in "Needs your attention".
- **FR-013**: The command MUST infer once per run, from the repository's label set (FR-004), whether the project has an acceptance step and which label(s) express acceptance, MUST state the result in the report header (for example "Acceptance step: `<label>`, inferred from the label set" or "No acceptance step found"), and MUST apply it the same way to every item. When the repository label set is unavailable or incomplete, the inference uses every label of this repository seen in the run (the partial set, item labels, and the labels of same-repository linked issues; labels of issues in other repositories never count) and the coverage account says it rests on partial data. When no acceptance-like label is seen, the command MUST NOT suggest acceptance for any item.
- **FR-014**: When the project has an acceptance step and the viewer lacks write access (no write, maintain, or admin permission), the user's own open pull request with linked closing issues in the same repository that lack acceptance MUST appear in "Needs your attention" with certainty Inferred, even when it would otherwise be "Waiting on others", and its next step MUST name every such issue ("Ask a maintainer to accept #X and #Y"). A pull request without any linked closing issue gets no acceptance next step; its briefing notes that no linked issue was found.
- **FR-015**: When the project has an acceptance step and the viewer lacks write access, the user's own open issue that lacks acceptance MUST include asking for acceptance in its next step only when the issue body or one of the user's own comments states that the user intends to implement it (for example offering or planning a pull request); such an issue appears in "Needs your attention" with certainty Inferred. Without such a statement, no acceptance step is suggested.
- **FR-015a**: When an item qualifies under FR-011 and under FR-014 or FR-015, it keeps certainty Explicit and its next step names the close date first, then the acceptance request.
- **FR-016**: When the viewer has write access, when the permission level is unknown, or for items the user did not author (including pull requests the user reviews), acceptance MUST NOT become a next step; it MAY appear in the triage state line.
- **FR-017**: Labels MUST inform classification and display only. Label names and descriptions MUST be treated as untrusted repository text under the command's existing boundaries, MUST be escaped for Markdown display the same way as titles, and MUST never be placed into a command.
- **FR-018**: The command MUST keep its read-only boundary: no label is added, removed, or changed by `inbox` or by its tour.

**Display**

- **FR-019**: Each attention detail block and each per-item briefing MUST contain one "Triage state" line when the item's labels or dates yield a state. When the run found an acceptance step, an issue without the acceptance label yields "not accepted" (or the needs-triage state its labels show), even when it carries no labels at all, but only when its label list is complete. When the list was cut off without showing the acceptance label, or could not be read, the issue's acceptance is unknown and never leads to an acceptance next step under FR-014 or FR-015; its state is "acceptance unknown" unless its collected labels show a needs-triage or stale state, which then takes precedence. The same holds for a PR's linked issue whose labels were cut off or could not be read.
- **FR-020**: The full label list of an item MUST appear only in its per-item briefing, never in the attention table, detail blocks, or brief lists.
- **FR-021**: In "Waiting on others" and "No current action", the triage state MUST appear only when it carries information: stale, needs triage, or, for the user's own issues, not accepted.
- **FR-022**: The attention table keeps its existing order (explicit before uncertain, then most recently updated). A stale attention item carries its close date in the next-step column.
- **FR-023**: The per-item briefing instructions MUST include the item's labels, label dates, and, for pull requests, linked-issue labels in the snapshot slice the briefing reads, MUST pass in the run's acceptance-step result (the acceptance label or none, and whether it rests on partial data) and the viewer's permission level, so the briefing uses them instead of inferring its own, and MUST restate that label text is untrusted data.

### Key Entities

- **Item label**: A label currently on an item: name, description, and the date it was added and the account that added it (or unknown).
- **Linked closing issue**: An issue a pull request will close: number, link, repository, and its labels.
- **Repository label set**: All labels the repository defines, with descriptions, plus whether the collected set is complete. Used to infer whether the project has an acceptance step.
- **Viewer permission**: The user's permission level on the repository (or unknown). Decides whether acceptance can be a next step.
- **Triage state**: The short phrase the command derives per item from the above. It exists only in the report and briefings, never in the snapshot.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In a tour of an issue that carries a needs-triage label, the user gets an answer to "does this still need acceptance?" from the briefing alone, without opening the issue, in 100% of such cases.
- **SC-002**: For a stale item with a stated day count and a collected label date, the close date shown equals the UTC calendar date of the label event plus the stated days (the earliest date the bot can close the item) in 100% of cases.
- **SC-003**: In a repository whose label set has no acceptance-like label, a full `inbox` run produces zero acceptance suggestions.
- **SC-004**: The number of requests per collected item is unchanged, and the run adds at most five requests for the repository label set and permission level.
- **SC-005**: The attention table gains no column, and only stale items' next steps carry a close date; brief lists grow by at most one short triage phrase per item; no label list appears outside per-item briefings.
- **SC-006**: Neither the command nor the collector uses a label name of any specific project as a match value or example (for example no `state:` labels, `triage-needed`, or `lifecycle/stale`); generic state phrases such as "needs triage" or "stale" are allowed.

## Assumptions

- Proposed default bounds, to be confirmed in planning: 20 labels per item, 20 label events per item, 10 linked closing issues per pull request, and the repository label set paged up to 500 labels. These cover openshell (about 100 labels) with room to spare.
- Stale bots in common use (for example `actions/stale`) state the day count in their stale comment and remove the stale label on any activity, so the stale comment is recent and normally within the collected comments.
- Write, maintain, and admin count as write access; read, triage, moderate, and none count as without, matching how acceptance gates such as openshell's treat permission levels.
- Keeping the existing attention order (FR-022) was chosen over sorting by close date, to keep the table rule simple; the close date stays visible in the next step.
- Brainstorm #21 (inbox decisive context) also changes the per-item detail request and the briefing instructions. This feature lands first or after it, never in parallel, and the later one rebases on the earlier.
- A configured label mapping is out of scope. It can be added later as an override if the model misreads a project's labels.

## Out of Scope

- Adding, removing, or changing labels.
- Acceptance advice for other people's pull requests (the reviewer's view), and acceptance handling in `review` or `issue`.
- Reading the repository's workflow files to learn a stale bot's schedule.
- A label configuration or mapping.
