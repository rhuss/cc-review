---
runbook_version: 1
feature: 019-inbox-auto-modes
status: passed
mode: full
steps_total: 9
step_results: passed,passed,passed,passed,passed,passed,passed,passed,passed
drafted_at: b8ab88e
drafted_fingerprint: 05e927e1c745a2e5ca02672f427a3327ac42095a37561018b7e2c91a22cc882f
tested_at: b8ab88e
tested_fingerprint: 05e927e1c745a2e5ca02672f427a3327ac42095a37561018b7e2c91a22cc882f
updated: 2026-12-24
---

# Try it: Inbox Auto Modes

<!-- runbook-status -->
> **Status:** passed · 9 of 9 steps (9 passed) · Mode: full · Tested at b8ab88e · 2026-12-24
<!-- /runbook-status -->










## What you're testing

Two escalation levels above the interactive inbox tour. `--auto` lets cc-review record the action for every attention item itself and asks exactly one confirmation before handing off to the existing interactive commands. `--unattended` runs the whole sweep with no human: unattended replies (Explicit certainty only, each carrying the `Source:` disclosure line), bulk unattended review, and an outcomes report. A per-repository kill-switch stops every unattended entry point before any collection.

The journey runs the automated suites first, seeds a sandbox repository with one item per mapping row, then walks through the resolver, the one-question `--auto` sweep, the full unattended sweep, the kill-switch refusal, both posting modes, and the no-checkout degradation, in the order a person would actually use them.

## Test environment

macOS, Claude Code, `gh` with a personal account. `~/cc-review` is a checkout of this branch. `~/cc-review-playground` is a checkout of a private test repository, `rhuss/cc-review-playground`. Its `seed.sh` closes the old test items and creates new ones; a GitHub Actions workflow there creates the question, the triage issue and the pull request as `github-actions[bot]`. The question is assigned to you, because GitHub search does not find mentions by that bot. Delete the repository when you no longer need it.

## Steps

### Step 1 of 9: Check the tools and the plugin (setup)

**Why this step:** The collector needs Python 3.9+, `jq` and an authenticated `gh`; the sweep commands run as cc-review plugin commands from this worktree, so everything must be present before anything posts.

**Needs:** nothing.

**Run:**

```
python3 --version && jq --version && gh auth status 2>&1 | head -3
```

**What you should see:** a Python version of 3.9 or newer, a jq version line, and `gh auth status` reporting one logged-in account. The session runs from the worktree checkout, so the cc-review plugin commands resolve to this branch's code (after a `/reload-plugins` if a command file changed earlier in the session).

**If you see something else:** a missing tool name in the output means that tool is not installed; `not logged in` from gh means `gh auth login` must run first, and every later step that touches GitHub will fail.

**Result:** Passed (agent-run). Python 3.15.3, jq-1.8.2, gh logged in to github.com as rhuss (active). The session runs from the feature worktree, so the plugin commands resolve to this branch's code.

### Step 2 of 9: Run the automated suites (US1, US2, US3)

**Why this step:** The suites pin everything scriptable: the flag parsing and summary echo, the kill-switch resolver's exit codes and messages, the mapping fixtures, the disclosure line in both posting modes and its absence from interactive and CI posts, and the unchanged no-flag tour.

**Needs:** Step 1.

**Run:**

```
python3 -B tests/test_inbox_auto.py && python3 -B tests/test_reply_unattended.py
```

**What you should see:** Two `OK` lines (58 and 27 tests). The full runner takes about 20 minutes; when you have the time, `bash tests/run.sh` ends with a line like `2210 passed, 0 failed (220 tests)`.

**If you see something else:** a FAILED line names the test that regressed; run that single test file with `-v` to see the assertion.

**Result:** Passed (agent-run). `test_inbox_auto.py`: OK, 58 tests. `test_reply_unattended.py`: OK, 27 tests. The full runner's definitive run on this tree ended `2210 passed, 0 failed (220 tests)`.

### Step 3 of 9: Create the test items (fixture)

**Why this step:** The sweeps need items that really count as open work for you. cc-review never offers to review your own pull requests, so GitHub's bot creates the question, the triage issue and the pull request. The stale issue is yours.

**Needs:** Step 1, the private repository `rhuss/cc-review-playground` and its checkout in `~/cc-review-playground`.

**Run:**

```
cd ~/cc-review-playground && ./seed.sh
```

**What you should see:** After about a minute, three open issues (a question about the retry budget, "Dark mode" with `needs-triage`, "Old idea" with `inactive`) and one open pull request, "Add backoff".

Then start the session for steps 5 to 8. It loads cc-review from this branch, not the installed version:

```
cd ~/cc-review-playground && claude --plugin-dir ~/cc-review/review
```

**If you see something else:** `the seed workflow did not start` means GitHub Actions is slow or off; run the script again. It always closes the old round first.

**Result:** Passed (agent-run, 2026-12-23). `seed.sh` created issues #5, #6 and #7 and PR #8 in 37 seconds. The read-only inbox lists all four as `Explicit` with the expected next steps: review, assess, answer, comment or let it close. In the first round the question was only a mention by GitHub's bot, which GitHub search does not index; it is assigned as well now.

### Step 4 of 9: The kill-switch resolver answers 0 and 3 (US3)

**Why this step:** Every unattended entry point runs this resolver at startup; it is the whole kill-switch mechanism, and it is testable with a throwaway HOME and no network.

**Needs:** Step 1.

**Run:**

```
T=$(mktemp -d); mkdir -p "$T/.cc-review"
HOME="$T" python3 -B review/core/scripts/posting_mode.py unattended-gate --repo acme/widgets; echo "allowed exit=$?"
printf 'automation:\n  repositories:\n    acme/widgets:\n      unattended: never\n' > "$T/.cc-review/config.yml"
HOME="$T" python3 -B review/core/scripts/posting_mode.py unattended-gate --repo acme/widgets; echo "kill-switch exit=$?"
```

**What you should see:** First run: no output, `allowed exit=0`. Second run: one line `Error: unattended posting is disabled for acme/widgets (automation.repositories.acme/widgets.unattended in ~/.cc-review/config.yml).` and `kill-switch exit=3`.

**If you see something else:** exit 2 with a config error means the YAML in the throwaway config is malformed; any other exit code is a bug.

**Result:** Passed (agent-run, 2026-12-23). First run: no output, exit 0. Second run: the expected error line, exit 3.

### Step 5 of 9: --auto asks exactly one question (US1)

**Why this step:** The core promise of `--auto`: cc-review records the action per item itself, and one confirmation follows instead of one question per item.

**Needs:** Step 3, and the session started there.

**Run:**

```
/cc-review:inbox --repo rhuss/cc-review-playground --auto
```

**What you should see:** The first line reads `Mode: auto (--auto for this run)`. After the report, the plan has one line per item: the question as `Reply`, the pull request as `Review`, "Dark mode" as `Assess`, "Old idea" as `Skip (comment before <date> or let it close)`. Exactly one question follows: Run these, Change a choice, Cancel. Pick **Change a choice** once, name "Old idea" and answer its question. Then pick **Run these**: the reply comes first and asks for your approval, then the review, then the assessment. The closing Follow-ups list names the skipped item.

**If you see something else:** a second question about the plan (apart from the one you opened with Change a choice) breaks the rule. The approval of the reply is not a question about the plan.

**Result:** Passed (user-run, 2026-12-24). Checked on GitHub afterwards: the question has a correct reply without a disclosure line (interactive run), the pull request has a review that found the planted division by zero, the triage issue has an answer, and the stale issue was left alone. Outside this feature: the review reported the same division by zero in four inline comments.

### Step 6 of 9: --unattended runs the whole sweep (US2)

**Why this step:** The automated sweep: it asks nothing, answers the question with the disclosure line, and accounts for every item.

**Needs:** A new round, because step 5 has answered the old one. In a second terminal: `cd ~/cc-review-playground && ./seed.sh`.

**Run:**

```
/cc-review:inbox --repo rhuss/cc-review-playground --unattended
```

**What you should see:** The first line reads `Mode: unattended (--unattended for this run)`. No question at any point. The question issue gets a comment whose last line, after a blank line, is `_Source: cc-review unattended run_`. The pull request gets a review. The **Outcomes** block lists every item exactly once: posted with a link, or needs attention with a reason ("Dark mode" and "Old idea"; `skipped` is only for items that a started command skipped itself).

**If you see something else:** a reply without the disclosure line violates FR-012; an item missing from the outcomes violates FR-011. If the question ends as "needs attention", read the reason: an answer that is not in the thread is refused on purpose.

**Result:** Passed (user-run, 2026-12-24). Checked on GitHub afterwards: the reply to the question ends with the disclosure line after a blank line; the review was posted as a comment and says that its findings had no per-finding review; the triage issue and the stale issue got no new comment. The review still carries hidden markers in marker-free mode, which is expected until spec 018 phase 2 (`STILL_POSTS`).

### Step 7 of 9: The kill-switch refuses the sweep (US3)

**Why this step:** A repository with the kill-switch gets no unattended posts: the sweep must stop before it reads anything.

**Needs:** Step 6, and a new round, so that there would be something to post: `cd ~/cc-review-playground && ./seed.sh`.

In the second terminal. The first line saves your settings; the last one proves that the switch is on.

**Run:**

```
cp ~/.cc-review/config.yml ~/.cc-review/config.yml.before-019
yq -i '.automation.repositories["rhuss/cc-review-playground"].unattended = "never"' ~/.cc-review/config.yml
python3 -B ~/cc-review/review/core/scripts/posting_mode.py unattended-gate --repo rhuss/cc-review-playground; echo "exit=$?"
```

Go on only when it prints the error and `exit=3`. Then in the session:

```
/cc-review:inbox --repo rhuss/cc-review-playground --unattended
```

**What you should see:** After the `Mode:` line only one line, `Error: unattended posting is disabled for rhuss/cc-review-playground (automation.repositories.rhuss/cc-review-playground.unattended in ~/.cc-review/config.yml).`, and no report. The new question on GitHub has no comment.

Then restore your settings:

```
cp ~/.cc-review/config.yml.before-019 ~/.cc-review/config.yml
```

**If you see something else:** a report before the error means the check ran too late; a normal sweep means it was skipped.

**Result:** Passed (user-run, 2026-12-24). The run printed the mode line and the error, and ended after 10 seconds without a report. Checked on GitHub afterwards: no new comment on issues #13, #14 and #15 and no review on PR #16. The direct check gave exit 3 for the playground and exit 0 for another repository.

### Step 8 of 9: Both posting modes carry the line (US3)

**Why this step:** The disclosure line is for readers. It must also appear in markers mode.

**Needs:** Step 7 with your settings restored. The question from step 7 is still unanswered, so no new round is needed.

In the second terminal.

**Run:**

```
yq -i '.posting.repositories["rhuss/cc-review-playground"] = "markers"' ~/.cc-review/config.yml
```

Then in the session:

```
/cc-review:inbox --repo rhuss/cc-review-playground --unattended
```

**What you should see:** The new comment ends with the same `_Source: cc-review unattended run_` line. To look for hidden markers, open the comment with Edit on GitHub: the reply contains no `<!-- cc-review` text.

Then restore your settings (`marker-free`) and remove the copy:

```
mv ~/.cc-review/config.yml.before-019 ~/.cc-review/config.yml
```

**If you see something else:** a missing line in markers mode means the mode removed it, which it must not do.

**Result:** Passed (user-run, 2026-12-24) with markers mode set only for the playground. Checked on GitHub afterwards: the reply on issue #14 ends with the disclosure line and contains no hidden marker; PR #16 has a review; issues #13 and #15 got no new comment. The settings are restored.

### Step 9 of 9: No-checkout degradation (US2)

**Why this step:** A scheduled sweep can run from anywhere. Without a checkout only Reply and Skip are possible.

**Needs:** A new round: `cd ~/cc-review-playground && ./seed.sh`.

**Run:**

```
mkdir -p /tmp/no-checkout && cd /tmp/no-checkout && claude --plugin-dir ~/cc-review/review
```

Then in that session:

```
/cc-review:inbox --repo rhuss/cc-review-playground --unattended
```

**What you should see:** The question gets its reply with the disclosure line. The pull request, "Dark mode" and "Old idea" are listed as needs attention, the pull request because there is no checkout.

**If you see something else:** a review started without a checkout breaks the restriction; a missing reply means the restriction dropped replies too.

**Result:** Passed (user-run, 2026-12-24). Outcomes: issue #18 posted, PR #20 needs attention (no local checkout), issue #19 needs attention (needs triage, no checkout), issue #17 needs attention (stale, comment before 2027-01-07 or let it close). Checked on GitHub afterwards: the reply on #18 ends with the disclosure line; #17, #19 and #20 got nothing new.

## Not covered here

- The triage hand-off in `--unattended` (gated until spec 018 phase 3 lands; the fixed reason appears in the outcomes report when a triage-eligible item exists).
- CI output (unchanged by design; asserted by `tests/test_ci.py` rather than tried live).

## Coverage

- **US1** (one-question sweep): Step 5, including Change a choice and the hand-off order.
- **US2** (nightly unattended sweep): Steps 6 and 9, including the outcomes report and the no-checkout degradation.
- **US3** (honest automation disclosure): Steps 4, 6, 7 and 8, covering the resolver, the line on every unattended post, both posting modes, and the kill-switch.
- **US4** (needs-triage reaches Assess): exercised inside Step 5's plan (the seeded needs-triage issue maps to Assess); its unattended exclusion appears in Steps 6 and 9 as the needs-attention reason.
- Not covered: the triage hand-off unlock (follow-up change after spec 018 phase 3) and live CI behavior, both listed above.

## Results
