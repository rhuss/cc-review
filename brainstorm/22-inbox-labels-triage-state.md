# Brainstorm: Inbox Labels and Triage State

**Date:** 2026-12-09
**Status:** idea
**Related:** #07 (repository-inbox), #11 (issue-assessment), #17 (bulk-issue-assessment, spec 014), #21 (inbox-decisive-context)

## Problem Framing

An inbox run on ai-openshell/openshell (2026-12-09) listed the user's own issue #5125 as an attention item because the stale bot had marked it on 2026-12-01. During the tour the user asked a simple question: does the issue still need acceptance before a PR can follow? The tour could not answer it. The snapshot carries no labels, so the assistant could only infer from the absence of maintainer comments that the issue was probably not accepted. The user looked it up and found it still had its triage-needed label.

The same run showed the gap elsewhere:

- On issue #6135, acceptance was read from a maintainer's comment text. Whether the acceptance label was actually applied was not visible.
- On PR #5466, the author kept asking maintainers to add an area label. The report could not tell whether the label was still missing.
- The stale-close date for #5125 (2026-12-15) was worked out by the assistant from the bot comment's wording ("may be closed in 14 days"). That works only for bots that phrase it that way.

For a contributor without write access, triage state drives the next step: an unaccepted issue needs a request for acceptance before a PR can pass the project's gate, and a stale issue needs a comment before its close date.

**Success:** report and briefings show each item's labels and a short triage state (needs triage, accepted, stale with its close date). For the user's own issues, "ask for acceptance" or "comment before <date>" appears as the next step when it applies.

**Anti-goals:** hardcoding one project's label names in core; inbox gaining any label write; noisy label dumps in the report.

## Current Behavior

- `review/core/scripts/inbox.py`, `detail_query`: the common fields are `id number title url updatedAt body author`. Issues add `state`, comments and assignees. PRs add review, thread and commit data, and Discussions add answer data. No item type requests `labels`.
- `inbox.py` has no notion of stale or acceptance. Stale shows up only as a bot comment among the last 20 comments.
- `review/core/commands/inbox.md` section 3 assigns responsibility from comments, requests and review state. Nothing turns "stale soon" or "not accepted" into a next step.
- Configuration already has layers (bundled defaults, user, and inside a checkout the project layer, resolved by `scripts/resolve-config.sh`), so repository-specific names have a natural home.

## Findings on ai-openshell/openshell (2026-12-09, read-only)

- Labels: `state:triage-needed`, `state:accepted`, `state:stale`, plus `state:needs-info`, `state:validated`, `state:community-review`, `state:agent-ready` and others. Every label carries a description, for example `state:stale`: "Inactive item at risk of automatic closure."
- Acceptance gate (`.github/workflows/pr-issue-acceptance.yml`, `tasks/scripts/check_issue_acceptance.cjs`): authors with write, maintain or admin access pass. Everyone else needs `state:accepted` on every linked closing issue. "Needs acceptance" therefore matters only when the viewer lacks write access, which `repository { viewerPermission }` tells in one field.
- Stale bot (`.github/workflows/stale.yml`): `actions/stale` v11, issues stale after 28 days, closed 14 days after the label (reason not_planned), any activity removes the label. PRs go stale after 14 days and are never closed. The bot's comment states the 14 days.

## Ideas

1. **Collect labels.** Add `labels(first: 20) { totalCount nodes { name description } }` to issues, PRs and Discussions. It goes into the existing per-item query, so there are no extra calls.
2. **Configurable triage-state mapping (dropped, see Decisions).** Map label names to states in configuration, with common defaults that a project layer can override:

   ```yaml
   inbox:
     triage_state:
       needs_triage: [triage-needed, "state:triage-needed", needs-triage]
       accepted: ["state:accepted", accepted, "triage/accepted"]
       stale: ["state:stale", stale, "lifecycle/stale"]
     stale_close_days: 14
   ```

   Labels are used only for display and classification and never go into a command. Validate the configured names anyway, as `reply` does for its ignored authors.
3. **A stale close date from the label event.** Collect `timelineItems(itemTypes: [LABELED_EVENT], last: 10)` to learn when each current label was added, and combine the stale label's date with the day count the bot's comment states (see Decisions; `stale_close_days` is gone with the configuration).
4. **A "Triage state" line in the attention detail and briefings,** for example "needs triage", "accepted", or "stale, closes from 2026-12-15". Show the full label list only in the per-item briefing.
5. **Section 3 rules for the user's own items.**
   - An authored open issue that is not accepted, where the thread shows the user intends to implement it: the next step includes asking for acceptance.
   - An authored or assigned item that is stale with a known close date: an explicit attention item, even when nothing else is pending (see Decisions).
6. **Linked-issue acceptance on PRs (kept, for the user's own PRs only; see Decisions).** `closingIssuesReferences(first: 10) { nodes { number labels(first: 20) { nodes { name } } } }` shows whether a PR's linked issue is accepted. That matters for projects that gate PRs from authors without write access.

## Decisions

- **Triage state comes from the model reading labels, with no configuration (2026-12-09).** The collector gathers label names and descriptions, and section 3 interprets them the way it already interprets comments. There is no label mapping in configuration for now: label sets differ too much between projects (openshell alone has seven `state:` labels), and the one hard number, the close date, is worked out separately. Idea 2 is dropped. A configured override can come later if the model misreads a project's labels.
  - Follows from it: the question whether a foreign checkout's project configuration is acceptable classification input no longer applies, because inbox reads no label configuration.
- **Stale close date from the label event plus the bot's stated days (2026-12-09).** The collector records when each current label was added, from label events in the existing per-item query (no extra call). The model takes the day count from the bot's stale comment, which is recent because later activity would have removed the label. When no comment states a count, the briefing says "stale since <date>" and gives no close date. Reading the repository's stale workflow file was rejected: one more call, YAML the repository controls, and for `actions/stale` the comment states the same number.
- **A stale close date on your own item is an attention item (2026-12-09).** An open item the user authored or is assigned to, with a stale label and a known close date, goes to "Needs your attention" as `Explicit`, with a next step such as "Comment before 2026-12-15 (or let it close)". "My take" may recommend letting it close. This is a deadline, not an obligation from authorship, so it does not break section 3's rule. Assigned items count the same as authored ones. A stale label without a stated close date is not an attention item on its own; the triage state still shows "stale since <date>" in whatever group the item lands in. Reason: openshell PRs go stale but never close and would otherwise flood the table.
- **Acceptance is an inbox concern, only for the user's own items, and only where the project has an acceptance step (2026-12-09).** Not every community uses an "accept before PR" workflow, and those that do name it differently. Whether one exists is inferred from the labels the repository defines, never assumed. Where it exists and the viewer lacks write access:
  - On a PR the user authored, a linked closing issue without the acceptance label makes "Ask a maintainer to accept #X" the next step (`Inferred`).
  - On an open issue the user authored, where the thread shows they intend to implement it, "Ask for acceptance" is part of the next step (the #5125 case).
  - With write access, or on other people's PRs, acceptance is at most part of the triage state line and never a next step.
  - My proposal (to confirm): "the labels the repository defines" means the repository's label set (names and descriptions), read once per run together with `viewerPermission`, not only the labels on the item. An unlabeled issue otherwise gives no hint whether the project has an acceptance step.

## Out of Scope

- Adding, removing or changing labels. Inbox and `reply` keep their single-comment write boundary.
