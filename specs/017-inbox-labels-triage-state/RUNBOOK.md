---
runbook_version: 1
feature: 017-inbox-labels-triage-state
status: drafted
mode: light
steps_total: 9
step_results: pending,pending,pending,pending,pending,pending,pending,pending,pending
drafted_at: e1c8d94
drafted_fingerprint: d62a9d6de9a4141532c34dfe87352474e4d165eaa88acc440ee97b58e1a8a0ce
tested_at:
tested_fingerprint:
updated: 2026-12-09
---

# Try it: Inbox Labels and Triage State

<!-- runbook-status -->
> **Status:** drafted · 0 of 9 steps · Mode: light · Drafted at e1c8d94 · 2026-12-09
<!-- /runbook-status -->

## What you're testing

The inbox collector now records each item's labels with the date and account that added them, a PR's linked closing issues with their labels, the repository's label set, and your permission level. The inbox report turns those facts into a short triage state per item, a stale close date for your own items, and an acceptance next step where the project has an acceptance step and you lack write access.

The journey: run the offline tests, check that no project label names leaked into core, collect a live read-only snapshot of ai-openshell/openshell, inspect the new facts in it, then run the inbox report from this worktree's code and read the triage states. Every step is read-only on GitHub. Run all commands from the worktree root `/Users/roland/Projects/plugins/cc-review/.claude/worktrees/017-inbox-labels-triage-state`.

## Test environment

No fixtures. The live steps use your existing `gh` login and the public repository ai-openshell/openshell.

## Steps

### Step 1 of 9: Run the offline tests (US1, US2, US3)

**Why this step:** The collector tests prove the snapshot facts (labels, label dates, linked issues, repository label set, permission, bounds, warnings) with a fake `gh`; the report tests prove `inbox.md` documents every triage, stale and acceptance rule.

**Needs:** Python 3.9 or later.

**Run:**

```
python3 -B tests/test_inbox.py && python3 -B tests/test_inbox_report.py
```

**What you should see:** Two unittest summaries, each ending in `OK`: about 77 tests for the collector and about 76 for the report contract.

**If you see something else:** A `FAIL:` or `ERROR:` block names the test; a failure in `test_inbox_report.py` usually means `inbox.md` wording drifted from the contract.

**Result:**

### Step 2 of 9: Check that no project label names are in core (US1)

**Why this step:** The feature must not hardcode any project's label names (SC-006); the model interprets labels from their names and descriptions.

**Needs:** `rg` (ripgrep).

**Run:**

```
rg -n -i 'state:[a-z]|triage-needed|lifecycle/stale|needs-triage|inactive' review/core/commands/inbox.md review/core/scripts/inbox.py; echo "matches exit code: $?"
```

**What you should see:** No matching lines, then `matches exit code: 1` (ripgrep's "nothing found").

**If you see something else:** Any printed line is a leaked label name; exit code 2 means `rg` failed to run.

**Result:**

### Step 3 of 9: Confirm your GitHub login (US1)

**Why this step:** The live collector calls the GitHub GraphQL API through `gh`.

**Needs:** Network access.

**Run:**

```
gh auth status
```

**What you should see:** A line saying you are logged in to github.com with an active account.

**If you see something else:** "not logged in" means run `gh auth login` first.

**Result:**

### Step 4 of 9: Collect a live, read-only snapshot (US1)

**Why this step:** This runs the real collector from this worktree against openshell, where you are a contributor without write access and have stale and unaccepted items.

**Needs:** Step 3.

**Run:**

```
python3 -B review/core/scripts/inbox.py --repo ai-openshell/openshell --type issue --type pr --limit 10
```

**What you should see:** After up to about three minutes, one JSON line with `snapshot_dir`, `snapshot`, `repository: "ai-openshell/openshell"`, your user, per-type status `ok` (or `partial`) with selected counts, and a warning count.

**If you see something else:** An error line starting with `inbox:` explains the failure (authentication, network, or repository access).

**Result:**

### Step 5 of 9: Inspect the repository context (US3)

**Why this step:** The acceptance step is inferred once per run from the repository's label set, and acceptance advice depends on your permission level.

**Needs:** Step 4 (reads the newest snapshot directory).

**Run:**

```
jq '.repository_context | {viewer_permission, labels_total, labels_complete, labels: [.labels[] | select(.name | test("accept|triage|stale"; "i")) | .name]}' "$(ls -dt "${TMPDIR:-/tmp}"/cc-review-inbox.*/ | head -1)snapshot.json"
```

**What you should see:** `viewer_permission` is `"READ"` (or `"TRIAGE"`), `labels_total` is about 100, `labels_complete` is `true`, and the filtered names include openshell's acceptance, triage-needed and stale labels.

**If you see something else:** `viewer_permission: null` or `labels_complete: false` comes with a `repository:` warning in `.warnings`; a different snapshot directory means another inbox run finished after step 4.

**Result:**

### Step 6 of 9: Inspect item labels with their dates (US1, US2)

**Why this step:** Each item now carries its labels with the date and account that added them; the stale close date is computed from the stale label's date.

**Needs:** Step 4.

**Run:**

```
jq '.items[] | {type, number, author, labels_complete, labels: [.labels[] | {name, added_at, added_by, added_by_type}]}' "$(ls -dt "${TMPDIR:-/tmp}"/cc-review-inbox.*/ | head -1)snapshot.json"
```

**What you should see:** One object per item. Labels list `added_at` timestamps and `added_by` logins where the label event was collected (a stale label added by the stale bot shows `added_by: "github-actions"` and `added_by_type: "Bot"`), and `null` only where the event was not collected.

**If you see something else:** Many `null` dates on busy items mean the label events were cut off; `label_events_complete: false` on that item confirms it.

**Result:**

### Step 7 of 9: Inspect a PR's linked issues (US3)

**Why this step:** Acceptance on your own PR is judged from the labels of its linked closing issues in the same repository.

**Needs:** Step 4.

**Run:**

```
jq '.items[] | select(.type == "pr") | {number, author, linked_issues_complete, linked_issues: [.linked_issues[] | {number, state, same_repository, labels: [.labels[].name]}]}' "$(ls -dt "${TMPDIR:-/tmp}"/cc-review-inbox.*/ | head -1)snapshot.json"
```

**What you should see:** One object per collected PR; your PRs that close an issue list it with `same_repository: true`, its `state`, and its label names (an unaccepted issue shows no acceptance label).

**If you see something else:** No PR objects means no PR was in your inbox scope; that is fine and leaves US3 to step 8's issue rows.

**Result:**

### Step 8 of 9: Run the inbox report from this worktree (US1, US2, US3)

**Why this step:** The report is where the triage states, the stale deadline and the acceptance next steps appear; running it from this worktree uses the new `inbox.md`, not the installed plugin.

**Needs:** Steps 3 and 4 (a working collector).

**Do:**

1. Open a new Claude Code session in any directory.
2. Ask: "Set CC_REVIEW_CORE_DIR to /Users/roland/Projects/plugins/cc-review/.claude/worktrees/017-inbox-labels-triage-state/review/core, then read and execute commands/inbox.md from there with the arguments --repo ai-openshell/openshell --type issue --type pr".
3. Read the report header, the attention table, the detail blocks and the brief lists. Decline the tour, or take it to see a briefing's full label list.

**What you should see:** The header has a line "Acceptance step: ..." naming openshell's acceptance label as inferred from the label set. Your own stale issue with a bot notice is in "Needs your attention" as `Explicit` with "Comment before <date> (or let it close)", the date being the label date plus the bot's stated days. Your PR linked to an unaccepted issue is `Inferred` with "Ask a maintainer to accept #...". Detail blocks carry a "Triage state:" line; brief lists show a state only when it is stale, needs triage, or (your issues) not accepted. No label list appears outside tour briefings, and no label changes on GitHub.

**If you see something else:** No acceptance line means the model found no acceptance-like label (check step 5); a stale item without a date means no qualifying bot comment within 10 minutes of the label (check the item's comments in the snapshot).

**Result:**

### Step 9 of 9: Remove the snapshot (US1)

**Why this step:** The collector keeps snapshots in a private temporary directory; this removes the one from step 4.

**Needs:** Step 4.

**Run:**

```
rm -rf "$(ls -dt "${TMPDIR:-/tmp}"/cc-review-inbox.*/ | head -1)" && echo removed
```

**What you should see:** `removed`.

**If you see something else:** "No such file" means the directory was already cleaned up (the collector also sweeps snapshots older than 12 hours).

**Result:**

## Coverage

- US1 (labels and triage state): steps 1, 2, 4, 6, 8.
- US2 (stale close date on your own items): steps 1, 6, 8. The live part depends on having a stale item in your openshell inbox at the time you run it.
- US3 (acceptance where the project has one): steps 1, 5, 7, 8. The live PR part depends on having an open PR linked to an unaccepted issue.

## Results
