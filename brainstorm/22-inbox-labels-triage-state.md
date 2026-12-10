# Brainstorm: Inbox Labels and Triage State

**Date:** 2026-12-09
**Status:** spec-created (`specs/017-inbox-labels-triage-state`, branch `017-inbox-labels-triage-state`)
**Related:** #07 (repository-inbox), #11 (issue-assessment), #17 (bulk-issue-assessment, spec 014), #21 (inbox-decisive-context)

## Problem Framing

An inbox run on ai-openshell/openshell (2026-12-09) listed the user's own issue #5125 as an attention item because the stale bot had marked it on 2026-12-01. During the tour the user asked a simple question: does the issue still need acceptance before a PR can follow? The tour could not answer it. The snapshot carries no labels, so the assistant could only infer from the absence of maintainer comments that the issue was probably not accepted. The user looked it up and found it still had its triage-needed label.

The same run showed the gap elsewhere:

- On issue #6135, acceptance was read from a maintainer's comment text. Whether the acceptance label was actually applied was not visible.
- On PR #5466, the author kept asking maintainers to add an area label. The report could not tell whether the label was still missing.
- The stale-close date for #5125 (2026-12-15) was worked out by the assistant from the bot comment's wording ("may be closed in 14 days"), without knowing when the label was actually added.

For a contributor without write access, triage state drives the next step: an unaccepted issue needs a request for acceptance before a PR can pass the project's gate, and a stale issue needs a comment before its close date.

**Success:** the report and briefings show a short triage state per item (needs triage, accepted, stale with its close date), and the per-item briefing shows the full labels. For the user's own items, "ask for acceptance" or "comment before <date>" appears as the next step when it applies.

**Anti-goals:** hardcoding one project's label names in core; suggesting acceptance in a project that has no acceptance step; inbox gaining any label write; noisy label dumps in the report.

## Current Behavior

- `review/core/scripts/inbox.py`, `detail_query`: the common fields are `id number title url updatedAt body author`. Issues add `state`, comments and assignees. PRs add review, thread and commit data, and Discussions add answer data. No item type requests `labels`.
- `inbox.py`, `collect`: one repository read (`gh repo view`) and one identity query (`viewer { login }`) per run. Neither reads labels or the viewer's permission.
- `inbox.py` has no notion of stale or acceptance. Stale shows up only as a bot comment among the last 20 comments.
- `review/core/commands/inbox.md` section 3 assigns responsibility from comments, requests and review state, and forbids creating an obligation solely because the user authored an item. Nothing turns "stale soon" or "not accepted" into a next step.

## Findings on ai-openshell/openshell (2026-12-09, read-only)

- Labels: `state:triage-needed`, `state:accepted`, `state:stale`, plus `state:needs-info`, `state:validated`, `state:community-review`, `state:agent-ready` and others, about 100 in total. Every label carries a description, for example `state:stale`: "Inactive item at risk of automatic closure."
- Acceptance gate (`.github/workflows/pr-issue-acceptance.yml`, `tasks/scripts/check_issue_acceptance.cjs`): authors with write, maintain or admin access pass. Everyone else needs `state:accepted` on every linked closing issue. "Needs acceptance" therefore matters only when the viewer lacks write access, which `repository { viewerPermission }` tells in one field.
- Stale bot (`.github/workflows/stale.yml`): `actions/stale` v11. Issues go stale after 28 days and close 14 days after the label (reason not_planned); any activity removes the label. PRs go stale after 14 days and are never closed. The bot's comment states the 14 days.

## Approaches Considered

### A: Facts from the collector, judgment in the prompt (chosen)

`inbox.py` adds raw facts to the snapshot: labels with descriptions, when each current label was added, the labels of a PR's linked closing issues, the repository's label set, and `viewerPermission`. It derives nothing. `inbox.md` gains the rules: new section 3 rows, the triage state line in section 4, and the 6b briefing prompt.

- Pros: no project names in core; matches how section 3 already interprets comments; tests cover collection and bounds; works for any label scheme.
- Cons: the interpretation is a prompt contract, not a tested function; a project with confusing label names can be misread.

### B: The collector computes a triage block

The collector derives `stale_since`, `close_date` and `accepted` per item.

- Pros: deterministic and unit-testable.
- Cons: needs keyword matching on label names and a regex over the bot comment's text, which is the hardcoding the anti-goals rule out. Dropped.

### C: A shared label-context module for `inbox` and `issue`

- Pros: `issue` could show acceptance state as well.
- Cons: `issue` serves the maintainer's view, where acceptance is a decision rather than a next step. Nothing needs the sharing yet. Dropped (YAGNI).

### Dropped earlier in the session

- **A configured triage-state mapping** (label names per state, bundled defaults plus project overrides, `stale_close_days`). Label sets differ too much between projects, and the defaults would have carried openshell's names into core. A configured override can come later if the model misreads a project's labels. Without label configuration, the question whether a foreign checkout's project configuration is acceptable classification input no longer arises.
- **Reading the repository's stale workflow file** for the real schedule. One more call and YAML the repository controls, while for `actions/stale` the bot's comment states the same number.

## Decision

Approach A. The model reads labels; there is no configuration. The decisions behind it, all from 2026-12-09:

1. **Triage state from the model reading labels.** The collector gathers label names and descriptions; section 3 interprets them.
2. **Stale close date from the label event plus the bot's stated days.** The collector records when each current label was added. The model takes the day count from the bot's stale comment, which is recent because later activity would have removed the label. When no comment states a count, the item shows "stale since <date>" and no close date.
3. **A stale close date on the user's own item is an attention item.** An open item the user authored or is assigned to, with a stale label and a known close date, goes to "Needs your attention" as `Explicit`. This is a deadline, not an obligation from authorship, so section 3's rule still holds. A stale label without a stated close date is not an attention item on its own (openshell PRs go stale but never close and would flood the table).
4. **Acceptance is an inbox concern, only for the user's own items, and only where the project has an acceptance step.** Whether such a step exists is inferred from the labels the repository defines, never assumed. Not every community uses one, and those that do name it differently.

## Key Requirements

**Collection (read-only, within the existing queries where possible):**

- Labels with name and description for issues, PRs and Discussions, in the per-item detail query (no extra call). Hint: `labels(first: 20) { totalCount nodes { name description } }`.
- When each current label was added, from label events in the same query. Hint: `timelineItems(itemTypes: [LABELED_EVENT], last: 10)`.
- For PRs, the linked closing issues with their labels. Hint: `closingIssuesReferences(first: 10) { nodes { number url labels(first: 20) { nodes { name description } } } }`.
- Once per run, the repository's label set (names and descriptions) and the viewer's `viewerPermission`. The user confirmed this reading of "inferred from the labels that exist": an unlabeled issue alone cannot show whether the project has an acceptance step.
- Bounds and truncation follow the existing pattern: per-connection coverage warnings and an entry in `scope.detail_bounds`.

**Interpretation (`inbox.md`):**

- The model names a short triage state per item from label names and descriptions, and infers from the repository's label set whether the project has an acceptance step. Without one, acceptance is never suggested.
- New section 3 rows, for the user's own items only:
  - Authored or assigned, open, stale with a known close date: `Explicit`, next step "Comment before <date> (or let it close)". "My take" may recommend letting it close.
  - Viewer without write access, acceptance step exists, user's own PR with a linked closing issue that is not accepted: `Inferred`, next step "Ask a maintainer to accept #X".
  - Viewer without write access, acceptance step exists, user's own open issue that is not accepted and whose thread shows the user intends to implement it: "Ask for acceptance" is part of the next step.
- With write access, or on other people's items, acceptance is at most part of the triage state line and never a next step.
- Labels inform classification and display only. Names and descriptions are repository text, handled like other snapshot text, and never go into a command.

**Display (my proposal, confirmed by the user):**

- A "Triage state" line in each attention detail block and each per-item briefing.
- The full label list only in the per-item briefing.
- In "Waiting on others" and "No current action", the state appears only when it says something (stale, needs triage).

## Open Questions

- Bounds: openshell defines about 100 labels. Should the repository label set be paged in full or capped with a coverage warning? Are 10 label events enough on items where bots relabel often (openshell's `gator:*` labels)?
- Ordering: do stale attention items sort by close date within `Explicit`, or by the usual most-recently-updated order with the date in the next step?
- How strong must "the thread shows the user intends to implement it" be before "Ask for acceptance" becomes part of an issue's next step?
- Sequencing with #21, which also changes `detail_query` and the 6b briefing prompt: the two specs should land one after the other, not in parallel.

## Out of Scope

- Adding, removing or changing labels. Inbox and `reply` keep their single-comment write boundary.
- Acceptance on other people's PRs (the reviewer's view) and in `review` or `issue`.
- A label configuration or mapping (possible later as an override).
