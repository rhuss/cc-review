# Research: Inbox Labels and Triage State

## R1: Where label facts come from (GitHub GraphQL)

- **Decision**: Extend the existing per-item `InboxDetail_<kind>` query with three aliased selections: `labels(first: 20) { totalCount pageInfo { hasNextPage hasPreviousPage } nodes { name description } }` for all three kinds; `labelEvents: timelineItems(itemTypes: [LABELED_EVENT], last: 20) { totalCount pageInfo { ... } nodes { ... on LabeledEvent { createdAt actor { login __typename } label { name } } } }` for issues and pull requests; and `linkedIssues: closingIssuesReferences(first: 10) { totalCount pageInfo { ... } nodes { number url repository { nameWithOwner } labels(first: 20) { totalCount pageInfo { ... } nodes { name description } } } }` for pull requests.
- **Rationale**: FR-005 forbids extra per-item requests. The fields exist on `Issue` and `PullRequest` (`timelineItems` with `LABELED_EVENT`, `closingIssuesReferences`). `Discussion` has `labels` but no timeline, which is why Discussion labels carry no added date (FR-002). `last: 20` keeps the most recent events, so a stale label added recently is always inside the window (spec review finding 2). Aliases (`labelEvents`, `linkedIssues`) make the snapshot readable and let `normalize_detail` treat them by name.
- **Alternatives considered**: A separate per-item REST call to `/issues/{n}/events` (rejected: extra request per item); `first: 20` events (rejected: keeps the oldest and drops recent stale events on busy items).

## R2: Repository label set and viewer permission

- **Decision**: A new named query `InboxRepository($owner, $name, $cursor)` selecting `repository { viewerPermission labels(first: 100, after: $cursor, orderBy: {field: NAME, direction: ASC}) { totalCount pageInfo { hasNextPage endCursor } nodes { name description } } }`, paged at most five times (500 labels). `viewerPermission` is read with the first page (FR-005, SC-004); its enum also includes `MODERATE` (can moderate issues and manage pull requests without write access), which counts as without write access. It runs once after identity resolution, before discovery.
- **Rationale**: One request covers repositories with up to 100 labels (openshell has about 100). A failure is never fatal: the run records a warning, `viewer_permission: null`, and `labels_complete: false`, and the prompt falls back to the labels seen in the run (FR-013).
- **Alternatives considered**: Folding it into `InboxIdentity` (rejected: mixes the run's hard requirement, the user's login, with an optional read, and complicates partial-error handling); `gh label list` (rejected: REST, no permission level, a second call anyway).

## R3: Joining label events to current labels in the collector

- **Decision**: The collector builds a flat `labels` list per item: each current label with `name`, `description`, `added_at`, `added_by`, `added_by_type`. For each current label it takes the most recent collected `LabeledEvent` whose `label.name` equals it (exact, case-sensitive); without one, the three event fields are `null`. Discussion labels always have `null` event fields. Events for labels no longer on the item are ignored.
- **Rationale**: FR-002 asks the collector to record the date and account of the most recent adding event. This is a mechanical join, not interpretation (FR-006), and it saves the model from cross-referencing two arrays per item. The raw `labels` and `labelEvents` connections are removed from `detail` after the join, so the snapshot has one place to read labels.
- **Alternatives considered**: Leaving the raw connections for the model to join (rejected: error-prone and larger snapshots); deriving "stale since" in the collector (rejected: needs label-name matching, forbidden by FR-006 and FR-009).

## R4: Linked closing issues

- **Decision**: For pull requests, the collector builds `linked_issues`: `number`, `url`, `repository` (`owner/name`), `same_repository` (case-insensitive comparison with the inbox repository), `labels` (`name`, `description`), and `labels_complete`. The raw `linkedIssues` connection is removed from `detail`.
- **Rationale**: FR-014 needs to know which linked issues are in the same repository; `same_repository` is a fact, not a judgment.

## R5: Truncation and coverage

- **Decision**: Add `labels`, `labelEvents` and `linkedIssues` to the connection names that `normalize_detail` checks for `totalCount` and `pageInfo`, so truncation produces the existing per-path warning ("activity is truncated ..."), and record `labels_complete` per item and per linked issue. Add `labels: 20`, `label_events: 20`, `linked_issues: 10`, `repository_labels: 500` to `scope.detail_bounds`. Repository label truncation and failures go to `snapshot.warnings` with a `repository:` prefix.
- **Rationale**: FR-007 asks for the existing pattern. Missing label fields do not make an item's context incomplete: they are not part of the `required` set, because a missing label list must not block review or triage eligibility.

## R6: Sanitization and escaping

- **Decision**: Label names and descriptions pass through `clean_text` like every other collected string (FR-008), both in item details and in the repository label set. Markdown escaping is a display rule in `inbox.md` (FR-017), as for titles.
- **Rationale**: `normalize_detail` already applies `clean_text` to every string; the repository label set needs an explicit call because it does not pass through `normalize_detail`.

## R7: How the stale bot comment is matched (prompt rule)

- **Decision**: `inbox.md` instructs: the day count comes only from a comment whose author login equals the stale label's `added_by` and whose `createdAt` is between 60 seconds before and 10 minutes after `added_at` (later reminders set no date); the closest such comment counts. `actions/stale` posts the comment and then adds the label (`_markStale` calls `createComment` before `addLabels`), about a second apart. The close date is the UTC calendar date of `added_at` plus the stated days.
- **Rationale**: FR-010 as clarified. The collector only supplies timestamps and logins.

## R8: Contract tests for a prompt-driven feature

- **Decision**: As in specs 006, 007 and 012, `tests/test_inbox_report.py` asserts that `inbox.md` documents each rule (triage state line, acceptance step header, stale rule with 60-second window and UTC date, attention rows, brief-list rule, briefing inputs, escaping) and that neither `inbox.md` nor `inbox.py` contains project label names (SC-006). The snapshot fixture gains labels, label dates, linked issues and `repository_context`, so the report fixture exercises the new fields.
- **Rationale**: Interpretation is a prompt contract (approach A); the repository's established way to test those is structural assertions on the command text plus fixture coverage.

## R9: Snapshot schema version

- **Decision**: Keep `schema_version: 1`. All changes are additive; only `inbox.md` reads the snapshot, and the PR assessment reads the raw node before normalization.
- **Rationale**: Bumping would require no consumer change but signals a break that does not exist.
