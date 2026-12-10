# Quickstart: Validate Inbox Labels and Triage State

## Prerequisites

- Python 3.9+, `jq`, authenticated `gh` (for the live check only).
- Run from the repository root of this feature's worktree.

## 1. Automated checks

```bash
python3 -B tests/test_inbox.py
python3 -B tests/test_inbox_report.py
bash tests/run.sh test_inbox
```

Expected: all pass. The collector tests cover label collection, the label-event join, linked issues, the repository label set (paging, failure, permission), bounds and truncation warnings, sanitization, and "no extra per-item request". The report tests cover every rule in [contracts/report.md](contracts/report.md) and SC-006.

## 2. SC-006 check (no project label names)

```bash
rg -n 'state:[a-z]|triage-needed|lifecycle/stale|needs-triage|inactive' review/core/commands/inbox.md review/core/scripts/inbox.py
```

Expected: no output.

## 3. Live collector check (read-only)

```bash
python3 -B review/core/scripts/inbox.py --repo ai-openshell/openshell --type issue --limit 5
```

Then, with the printed `snapshot` path:

```bash
jq '.repository_context | {viewer_permission, labels_total, labels_complete, n: (.labels | length)}' <snapshot>
jq '.items[] | {number, labels: [.labels[] | {name, added_at, added_by}]}' <snapshot>
jq '.scope.detail_bounds' <snapshot>
```

Expected: `labels_total` around 100 with `labels_complete: true`; each item lists its labels with `added_at` and `added_by` where the event was collected; `detail_bounds` includes `labels`, `label_events`, `linked_issues`, `repository_labels`. Remove the snapshot directory afterwards.

## 4. Live report check

Run `inbox --type issue,pr` on a repository where you have a stale issue and an open PR linked to an unaccepted issue (openshell works for a contributor without write access).

Expected:
- The header names the acceptance step (or says none was found).
- The stale issue is in "Needs your attention" as `Explicit` with "Comment before <date> (or let it close)", where the date is the label date plus the bot's stated days (UTC).
- The PR names the unaccepted linked issue in its next step, as `Inferred`.
- Detail blocks carry a `Triage state:` line; brief lists show states only when informative; full label lists appear only in tour briefings.
- No label changed on GitHub.
