---
runbook_version: 1
feature: 015-reply-command
status: passed
mode: full
steps_total: 14
step_results: passed,passed,skipped,passed,passed,passed,passed,passed,passed,passed,passed,passed,passed,passed
drafted_at: f46524e
drafted_fingerprint: b3868038bfe8983fd5e3a00f94d9c64cd1adfe908400ba8f297948ad66d52b28
tested_at: 68093d1
tested_fingerprint: 472909330ba60ffbc1e62b4cc1e735b1630b7b16c53ecb179221b9a4a07721c4
updated: 2026-12-09
---

# Try it: Reply Command

<!-- runbook-status -->
> **Status:** passed · 14 of 14 steps (13 passed, 1 skipped) · Mode: full · Tested at 68093d1 · 2026-12-09
<!-- /runbook-status -->















## What you're testing

The new `reply` command drafts an answer to an issue, a Discussion, or a pull request conversation with you, shows the full text and where it goes, and posts exactly one comment after you approve. The interactive `issue` command can hand its finished reply draft to `reply`, and Discussion replies thread under the top-level comment.

The journey: run the automated suites first, install this build, create a private sandbox repository on GitHub, read a thread with the script (no write), check that wrong target forms are refused, post one reply through the command, hand an `issue` draft over to `reply`, and finish with a threaded Discussion reply. Every write goes to your own sandbox repository.

## Test environment

- **GitHub sandbox repository** (remote, owner: user): a private repository `reply-sandbox` under your GitHub account with Discussions enabled, created in Step 4. Teardown: `gh repo delete "$(gh api user -q .login)/reply-sandbox" --yes` (needs the `delete_repo` scope: `gh auth refresh -s delete_repo`).
- **cc-review from this branch** (local, owner: user): installed in Step 3 with `make reinstall`. Teardown: reinstall the released version the way you normally do.

## Steps

### Step 1 of 14: Run the reply script tests (US1)

**Why this step:** proves target parsing, bounded reads, change detection, posting, and the no-duplicate guarantee against a fake `gh`, before anything touches GitHub.

**Run:**

```
python3 -B tests/test_reply.py
```

**What you should see:** a final `OK` after roughly 110 tests, no failures or errors.

**If you see something else:** an import error means Python is older than 3.9 or the command ran outside the repository root; a failing test names the broken behavior.

**Result:** passed (agent). Expected a final OK after roughly 110 tests; actual: `Ran 114 tests in 17.375s`, `OK`.

### Step 2 of 14: Run the tour contract and renderer tests (US2, US3)

**Why this step:** the inbox tour's Reply rules and the `issue` renderer's `--output` hand-off file are pinned by these suites.

**Run:**

```
python3 -B tests/test_inbox_report.py && python3 -B tests/test_assessment.py
```

**What you should see:** two `OK` lines, no failures.

**If you see something else:** a failing `TourAndFanoutContract` test means `inbox.md` lost a Reply phrase; a failing render test points at `assessment.py render --output`.

**Result:** passed (agent). Expected two OK lines; actual: `Ran 37 tests ... OK` and `Ran 16 tests ... OK`.

### Step 3 of 14: Install this build of cc-review

**Why this step:** the later steps run the `reply`, `issue` commands through Claude Code, so the harness must load this branch's plugin.

**Needs:** a terminal in the repository root, the `claude` CLI.

**Run:**

```
make reinstall
```

**What you should see:** the plugin is uninstalled and installed again without errors; after restarting Claude Code, `/cc-review:reply` appears in the command list.

**If you see something else:** "marketplace already installed" messages are harmless; an install error means the local marketplace path is wrong.

**Result:** skipped. By the user's choice the commands ran in the walkthrough session itself, following this branch's `review/core/commands/reply.md` and `issue.md`, so no install was needed (installing from the worktree would point the plugin at a directory removed after the merge).

### Step 4 of 14: Create the sandbox repository

**Why this step:** every write in this journey goes to a private repository you own, so nothing lands on a real project.

**Run:**

```
gh repo create "$(gh api user -q .login)/reply-sandbox" --private --add-readme && gh repo edit "$(gh api user -q .login)/reply-sandbox" --enable-discussions
```

**What you should see:** a line with the new repository URL, then no error from the edit.

**If you see something else:** "Name already exists" means an earlier run left it; delete it with the teardown command or reuse it.

**Result:** passed (agent, with the user's consent for the remote fixture). Actual: `https://github.com/rhuss/reply-sandbox`, then no error from `gh repo edit --enable-discussions`.

### Step 5 of 14: Open an issue with a question

**Why this step:** gives `reply` a conversation to answer.

**Needs:** Step 4.

**Run:**

```
gh issue create -R "$(gh api user -q .login)/reply-sandbox" -t "How do I run the tests?" -b "I cloned the repository. Which command runs the test suite?"
```

**What you should see:** the URL of issue #1.

**If you see something else:** a permissions error means `gh` is logged in as a different account than the repository owner.

**Result:** passed (agent). Actual: `https://github.com/rhuss/reply-sandbox/issues/1`.

### Step 6 of 14: Read the thread with the script, without writing (US1)

**Why this step:** shows the deterministic half of `reply`: it resolves the target, reads the thread into a private run directory, and prints only a summary line, never the thread text.

**Needs:** Step 5.

**Run:**

```
out=$(python3 -B review/core/scripts/reply.py collect issue#1 --repo "$(gh api user -q .login)/reply-sandbox"); echo "$out"; rm -rf "$(printf '%s' "$out" | jq -r .run_dir)"
```

**What you should see:** one JSON line with `"status": "collected"`, `"type": "issue"`, `"number": 1`, the title "How do I run the tests?", `"locked": false`, `"archived": false`, and no issue body in the output.

**If you see something else:** `"status": "error"` with a network hint means the sandbox blocks GitHub; rerun with network access.

**Result:** passed (agent). Actual: one JSON line with `"status": "collected"`, `"type": "issue"`, `"number": 1`, title "How do I run the tests?", `"locked": false`, `"archived": false`, `"warnings": 0`; no issue body in the output.

### Step 7 of 14: Check that wrong target forms are refused (US1)

**Why this step:** `reply` must never guess the item type or reply to an inline review thread.

**Needs:** Step 4.

**Run:**

```
python3 -B review/core/scripts/reply.py collect 1 --repo "$(gh api user -q .login)/reply-sandbox"; python3 -B review/core/scripts/reply.py collect pr#1 --repo "$(gh api user -q .login)/reply-sandbox"
```

**What you should see:** two `"status": "error"` lines (exit code 1 each): the first asks for a type (`issue#N`, `pr#N` or `discussion#N`), the second says #1 is an issue and names `issue#1`.

**If you see something else:** a `collected` line here means a target was guessed, which is a bug.

**Result:** passed (agent). Actual: `"A bare number is ambiguous: add a type: issue#N, pr#N or discussion#N (or use the item URL)."` and `"#1 in rhuss/reply-sandbox is an issue, not a pull request: use issue#1 or its .../issues/1 URL."`, exit 1 each.

### Step 8 of 14: Reply through the command and approve with a style request (US1)

**Why this step:** the core experience: draft with the assistant, see the target line, approve once, one comment goes out.

**Needs:** Steps 3 and 5.

**Do:**

1. In Claude Code, run `/cc-review:reply issue#1 --repo <your login>/reply-sandbox` (your login is printed by `gh api user -q .login`).
2. Read the draft and check that it starts with `Posting to <your login>/reply-sandbox issue #1 "How do I run the tests?"`.
3. Ask for one change ("mention make test"), and check that the full revised draft is shown again.
4. Approve with "yes, but a bit shorter".

**What you should see:** nothing is posted before step 4; after it, the result shows the new comment's link and, because the text was reworded on request, the posted text in full.

**If you see something else:** a post before your approval, or a draft without the target line, is a failure of FR-007.

**Result:** passed (agent ran the command in the session, user approved). Every draft started with `Posting to rhuss/reply-sandbox issue #1 "How do I run the tests?"`; the change request ("mention make test") produced the full revised draft and a new approval request; "yes, but a bit shorter" was applied and posted without another round; the result showed the link (`#issuecomment-7545635992`) and the posted text in full: "There's no test suite here yet. Once there is, `make test` will run it."

### Step 9 of 14: Confirm exactly one comment was posted (US1)

**Why this step:** one approval must produce at most one comment, with no hidden marker added by `reply`.

**Needs:** Step 8.

**Run:**

```
gh issue view 1 -R "$(gh api user -q .login)/reply-sandbox" --json comments -q '.comments | length, (.[-1].body | test("cc-review"))'
```

**What you should see:** `1` and then `false`.

**If you see something else:** `2` means a duplicate post; `true` means `reply` added a marker of its own.

**Result:** passed (agent). Actual: `1`, `false`.

### Step 10 of 14: Hand an `issue` draft over to `reply` (US3)

**Why this step:** the interactive `issue` command still posts nothing itself, but can now hand its final draft to `reply`.

**Needs:** Steps 3 and 5.

**Do:**

1. In Claude Code, run `/cc-review:issue https://github.com/<your login>/reply-sandbox/issues/1`.
2. When it shows the final reply draft, choose "Post this reply with `reply`".
3. In `reply`, check that the draft is the same text `issue` showed and that it says the draft contains a hidden assessment block.
4. Approve it unchanged.

**What you should see:** `reply` takes over without asking you to retype anything, mentions the hidden assessment block before the approval, and shows the link to the new comment.

**If you see something else:** a post from `issue` itself, or a draft that differs from what `issue` showed, is a failure of FR-025 or FR-026.

**Result:** passed (agent ran `issue` and `reply` in the session, user approved). `issue` rendered the final draft with `--output`, offered "Post this reply with `reply`", and posted nothing itself; `reply` collected with `--draft-file` and `--since`, `issue` cleaned up afterwards, and `reply` showed the identical draft, named the hidden assessment block before the approval, and posted `draft.md` unchanged (`#issuecomment-7546000352`, 0 dashes replaced).

### Step 11 of 14: Confirm the handed-over comment kept the assessment block (US3)

**Why this step:** you decided the hidden block goes along, so later `issue --bulk` and CI runs recognize the issue as assessed.

**Needs:** Step 10.

**Run:**

```
gh issue view 1 -R "$(gh api user -q .login)/reply-sandbox" --json comments -q '.comments | length, (.[-1].body | test("<!-- cc-review:assessment "))'
```

**What you should see:** `2` and then `true`.

**If you see something else:** `false` means the block was stripped; `3` means a duplicate.

**Result:** passed (agent). Actual: `2`, `true`.

### Step 12 of 14: Create a Discussion with a nested reply

**Why this step:** sets up the threading case: GitHub allows one nesting level, so a reply to a nested reply must go under its top-level comment.

**Needs:** Step 4.

**Do:**

1. Open `https://github.com/<your login>/reply-sandbox/discussions` in a browser and start a Discussion in "General" titled "Release cadence?".
2. Add a top-level comment "Monthly sounds good." and a reply to it, "Or every six weeks?".

**What you should see:** Discussion #2 (or the next free number) with one comment and one nested reply.

**If you see something else:** no Discussions tab means Step 4's `--enable-discussions` did not apply; enable it in the repository settings.

**Result:** passed (agent). Created through the GitHub API instead of the browser (same result): Discussion #2 "Release cadence?" in General, top-level comment "Monthly sounds good." (`#discussioncomment-20256241`) with the nested reply "Or every six weeks?" (`#discussioncomment-20256242`).

### Step 13 of 14: Reply to the nested reply by its URL (US1)

**Why this step:** proves `reply` resolves a nested reply URL to its top-level parent and says so before approval.

**Needs:** Steps 3 and 12.

**Run:**

```
gh api graphql -f owner="$(gh api user -q .login)" -f name=reply-sandbox -f query='query($owner:String!,$name:String!){repository(owner:$owner,name:$name){discussions(last:1){nodes{comments(first:1){nodes{replies(first:1){nodes{url}}}}}}}}' -q '.data.repository.discussions.nodes[0].comments.nodes[0].replies.nodes[0].url'
```

Then, in Claude Code, run `/cc-review:reply` with the printed URL and approve the draft.

**What you should see:** the command prints a URL ending in `#discussioncomment-<number>`; the approval line in `reply` says `in reply to` the top-level comment's URL, not the nested one; after approval, the link to the new reply is shown.

**If you see something else:** an approval line naming the nested reply as the parent, or a new top-level comment, is a failure of FR-012.

**Result:** passed (agent ran `reply`, user approved). The query printed `.../discussions/2#discussioncomment-20256242`; `collect` reported it as `answering` with `parent_url` `...#discussioncomment-20256241`; the approval line read `in reply to ...#discussioncomment-20256241` and said GitHub nests replies one level deep; the reply posted as `#discussioncomment-20256305`.

### Step 14 of 14: Confirm the reply threads under the top-level comment (US1)

**Why this step:** checks on GitHub's side where the reply landed.

**Needs:** Step 13.

**Run:**

```
gh api graphql -f owner="$(gh api user -q .login)" -f name=reply-sandbox -f query='query($owner:String!,$name:String!){repository(owner:$owner,name:$name){discussions(last:1){nodes{comments(first:5){totalCount nodes{replies(first:5){totalCount}}}}}}}' -q '.data.repository.discussions.nodes[0].comments | .totalCount, .nodes[0].replies.totalCount'
```

**What you should see:** `1` (still one top-level comment) and `2` (the original nested reply plus yours).

**If you see something else:** `2` and `1` means the reply was posted as a new top-level comment.

**Result:** passed (agent). Actual: `1`, `2`.

## Not covered here

- **Thread changed before posting (FR-011):** your own comments, edits, bots and labels never count as a change, so seeing the stop needs a second GitHub account to comment between drafting and approval. Covered by the `ChangeDetection` and `Posting` classes in `tests/test_reply.py` (Step 1).
- **Reply from the inbox tour (US2):** an item lands in "Needs your attention" only through activity by someone else (a question, a review request), which needs a second account. The tour's Reply rules are pinned by `TourAndFanoutContract` (Step 2).
- **Retry after an unknown outcome (FR-016):** needs a network failure in the middle of a mutation; covered by the fake `gh` tests (Step 1).
- **GitHub Enterprise hosts:** need an Enterprise account; covered by the host and URL tests (Step 1).

## Coverage

- **US1 (direct reply):** Steps 1, 6, 7, 8, 9, 13 and 14. Change detection and retries are covered by tests only (see above).
- **US2 (inbox tour):** Step 2 only (contract tests); a live tour needs a second account.
- **US3 (`issue` hand-off):** Steps 2, 10 and 11.

## Results

14 steps: 13 passed, 0 failed, 1 skipped (Step 3: the commands ran in the session instead of an installed plugin).

What a reader now knows: `reply` resolves and reads a thread without writing, refuses ambiguous and mistyped targets, shows the target with every draft, posts exactly one comment only after approval (a style request in the approval is applied without another round and the posted text is shown), adds no marker of its own, and threads a Discussion reply under the top-level comment when the target is a nested reply. The interactive `issue` command posts nothing itself but hands its final draft to `reply`, which posts it unchanged with the hidden assessment block. The change stop, the live inbox tour, retries after an unknown outcome, and Enterprise hosts were covered by tests only (see Not covered here).

Teardown: the user chose to delete the sandbox repository `rhuss/reply-sandbox`; `gh repo delete` lacked the `delete_repo` scope, so the user deletes it in the browser (Settings, Danger Zone).
