---
name: triage
description: PR comment triage - classify and handle bot review comments, interactively review human comments
argument-hint: "[--pr <number>] [--spec <path>] [--config <path>] [--profile <name>] [--no-coverage-fix] [--idea-inbox <path>] [--markers|--no-markers] [--bulk] [--search <query>] [--limit <n>] [--unattended] [--resume [<run-id>]]"
---

# PR Review Comment Triage

## Single-Item Unattended Mode

Before any interactive steps or bulk-only flag validation, if `--unattended`
is present without `--bulk`/`--resume`, read and execute
`commands/unattended.md` from the resolved core directory and return.
Its startup kill-switch check runs before any collection or read: on refusal
the run stops with the resolver's one `Error:` line.
Its fixed policy overrides preview, confirmation and no-publishing boundaries
for this explicit unattended invocation. An explicit item target is required.


## Showing Text to the User

Whenever this command says to show, print or present text the user reads before deciding (a review or comment draft, a thread reply, a PR comment, a commit message, a preview file, a report or table), the text goes into **your own reply as Markdown**:
- Read the file with your file-read tool when needed, then reproduce the text in full in your message. A tool result is not shown to the user: harnesses collapse tool output (Claude Code shows `… +N lines (ctrl+o to expand)`), and `jq` prints strings with escaped newlines. Never present a draft through `cat`, `jq`, `echo` or any other command output.
- Never shorten, summarize or paraphrase a text that will be posted under the user's name. When it is long, show it across several messages before you ask.
- A question may refer to text as "shown above" only when that exact text is in full in one of your earlier messages and unchanged since. Otherwise show it first.
- When your harness's question tool offers a per-option preview (Claude Code: the `preview` field of an `AskUserQuestion` option), also put the full text into the preview of the option that posts or pushes it (Approve, Apply, Post). This adds to the message text and never replaces it: other harnesses have no such field, and the preview is gone once the question is answered.

## Asking the User

Whenever this command asks the user to choose between named answers (for example **Approve**, **Edit**, **Skip**, **Stop (resume later)**, or a confirmation), ask with your harness's question tool (Claude Code: `AskUserQuestion`), so the user picks from a selection instead of typing an answer. Only when the harness has no question tool, list the same choices in plain text and end the turn.
- Text the user reads before choosing (a table, a briefing, a preview, a draft) goes in a message of its own. Make at least one tool call after it, for example re-reading the state the question is about, then ask. A question dialog collapses text streamed in the same message, so that text must already be in the transcript.
- Each question stands on its own: name the PR, issue or item it is about, because the dialog can hide what came before.
- Use the choice names this command gives as option labels, each with a one-line description. When the command proposes or recommends a choice, put it first and append "(Recommended)" to its label.
- An answer in the user's own words (an edit described in plain words, item numbers, a custom value) comes through the tool's free-text answer (Claude Code: Other).
- Claude Code allows two to four options per question and up to four questions per call; a step with more choices splits them across questions.

## Shared Earlier-Finding Verification

Reviewer triage uses the same explicit evidence contract as review's Prior Finding Verification: `review_scope.py targets` collects owned unresolved concerns; inspect current code and complete conversations; `review_scope.py reconcile` checks exact activity, status, concrete evidence and `code_checked:true`. Partial fixes remain still-present. Accepted explanations additionally require `approved:true` under existing policy. Missing, duplicate, stale, unclear or incomplete evidence cannot resolve a thread. Retain role, approval, exact handled-activity and immediate freshness guards. Cache evidence only with actual completed outcomes. Triage never invokes scope `marker` and never creates or advances code-review baseline evidence.

Still-present outcomes also carry a normalized `finding` with current location, severity and explanation, so a later review preserves the concern without requiring rediscovery. This adds evidence to reviewer triage; it does not change author bot-comment handling or permit new branch mutations.

Triage all review comments on a PR: autonomously handle bot comments (assess, apply valid fixes, reject invalid, reply), then interactively present human comments for approval.

## Bulk Mode

Check the arguments before anything else. Each check below stops with its error and changes nothing:

- `--bulk` (or `--resume`) together with `--pr`: `Error: --bulk and --pr cannot be combined; --pr names a single PR`
- `--prs` together with `--pr`: `Error: --prs and --pr cannot be combined`
- `--prs` together with `--all-open` or `--search`: `Error: --prs cannot be combined with --all-open or --search`
- `--bulk` (or `--resume`) together with `--spec`: `Error: --spec is not supported with --bulk`
- neither `--bulk` nor `--resume`, but one of `--all-open`, `--search`, `--prs`, `--limit`: `Error: --<flag> requires --bulk`, naming the first such flag (for example `Error: --search requires --bulk`)
- `--markers` together with `--no-markers`: `Error: use either --markers or --no-markers, not both.`

When the arguments contain `--bulk` or `--resume` (`--resume` alone means `--bulk --resume`), this is a bulk triage of the user's own PRs and PRs with fresh reviewer-owned feedback: set `BULK_COMMAND=triage`, read `commands/bulk.md` from the core directory (`$CC_REVIEW_CORE_DIR/commands/bulk.md`) and execute it with the same arguments **instead of** the rest of this file. `bulk.md` runs this file once per PR in a triage worker (see Prepare Mode). `--prs <n,...>` is the explicit-list selector: it names exactly the PRs to triage (for example when `inbox` hands off a tour selection) and is forwarded to `bulk.md` unchanged, which resolves and filters that list through its own eligibility rules.

Without `--bulk` and `--resume`, continue below; nothing in single-PR mode changes.

## Posting Mode

After the argument checks above, before any other step of the single-PR flow, resolve the posting mode. The target repository is the PR's repository, which this command already works from: the current checkout's GitHub repository (`gh repo view --json nameWithOwner -q .nameWithOwner`, read-only). Pass the user's `--markers` or `--no-markers` to the resolver, and `--config '<path>'` when the invocation gave one. Run the resolver as one simple command:

~~~bash
# Substitute the absolute core path; append --markers or --no-markers, and --config '<path>' when given.
python3 -B '<core>/scripts/posting_mode.py' resolve --repo 'owner/name' --command triage
~~~

It prints one JSON line with `mode`, `source`, `still_posts`, `warnings` and `header`. Print the resolver's `header` verbatim as the first line of output, before any other text, warning or question. Print each entry of `warnings` next, verbatim. A non-zero exit stops the run before anything is posted: show its one `Error:` line and stop.

Set `POSTING_MODE` to the resolver's `mode` in every block below that names it. The mode is recorded with each post; the texts are the same in both modes, because triage replies and summaries carry no hidden lines. The local record on this machine keeps which threads were answered, and by which reply. Replies and summaries of earlier versions, which end with a hidden line, are still recognized.

## Reviewer Mode

The selected action role determines whether this is author triage or reviewer triage. In bulk mode, `TRIAGE_ROLE` comes from the persisted, trusted PR selection and must be `author` or `reviewer`; never infer reviewer authority from a plan file. In single-PR mode, resolve the authenticated user's PR ownership and owned cc-review thread evidence before choosing the role. A PR authored by the current user uses author triage. A PR authored by someone else uses reviewer triage only when at least one unresolved cc-review thread is demonstrably owned by this user; otherwise report that no reviewer triage work is eligible.

Reviewer triage verifies only the exact feedback activity that prompted triage. Fetch the current open PR head and complete thread conversations, then work from an isolated checkout at that current PR head. Use `reviewer_activity.py fingerprint` and `check` with the authenticated identity, exact thread and root node IDs, original root author/review provenance, current head, and complete conversation. Never identify a reviewer target by path, line, author, text similarity, or a PR-wide marker. Missing or truncated evidence stays incomplete and visible.

For each owned unresolved thread, inspect the current code and classify the outcome as `confirmed-fixed`, `still-present`, `accepted-explanation`, `deferred`, or `unclear`. Only verified fixes and explanations accepted under the normal approval/unattended policy can be resolved. Draft an exact-thread reply for approval where required. Deferred work, disagreement, unanswered questions, and uncertain verification remain visible and are not recorded as handled. Reviewer triage never edits or commits code, pushes a branch, invokes author bot-fix or CI-repair steps, or advances a full-review baseline.

**Single-PR lifecycle:** Run Step 2 and item 0 of Step 4 first (settle interrupted replies; an unanswered `UNSETTLED` thread is left alone). Load the identity-scoped cache with `reviewer_activity.py load`, fingerprint each exact owned thread at the live PR head, and compare the full Activity before deciding it is already handled. Immediately before every reply and every resolution, refresh the PR and thread data and require `reviewer_activity.py check` to allow the same exact open PR, other-author ownership, unresolved thread, root and complete conversation. Post an actual reviewer reply with the posting block of [Step 8](#step-8-post-replies), with `ACTIVITY_KEY` set to the activity's `activity_key`, so the local record lets a retry recover the exact post. After the approved reply and any resolution succeed, record the completed outcome with `reviewer_activity.py record`; record a verified no-post `still-present` outcome too. If replying succeeded but resolving failed transiently, retain the reply result and retry only the resolution after a fresh exact check. Permission denial follows the terminal skip policy below. Never record preparation, skipped work, deferred outcomes, unanswered questions, disagreement, or unclear verification.

### Resolution permission and grouped notifications

For reviewer triage, evidence that a finding is fixed does not grant permission to resolve it. Fetch `viewerCanResolve` for every exact thread during preparation and every immediate pre-resolution refresh. Only explicit `true` permits a resolution attempt; missing or null permission evidence is unavailable. Keep this flag outside the conversation fingerprint.

After assessing all owned threads, build a reviewer plan with the identity, current `expected_head`, and exact `.cc_review_threads[]` entries used in Prepare Mode below. Each entry carries `viewer_can_resolve` from the fetched `viewerCanResolve` field. An accepted explanation additionally carries `outcome.approved:true` only after the existing approval policy accepts it. Verified fixes use `confirmed-fixed`; still-present, deferred and unclear findings cannot enter a resolution summary.

Before presenting any decision (single-PR and bulk), finalize the plan:

```bash
python3 "$CORE_DIR/scripts/reviewer_summary.py" prepare < "$TRIAGE_PLAN" > "$TRIAGE_PLAN.tmp" && mv "$TRIAGE_PLAN.tmp" "$TRIAGE_PLAN"
```

This prepares at most one `.resolution_summary` per PR with `body`, exact `activity_keys` and `summary_key`. It covers verified outcomes with unavailable resolution permission, sets their `resolve:false` and clears their individual reply bodies. Show the full draft and counts before approval, as message text per [Showing Text to the User](#showing-text-to-the-user): for example, "0 resolutions; 1 PR summary covering 12 verified threads; author must resolve." In bulk mode the triage Approve Pass of `commands/bulk.md` renders this with `triage_preview.py`; in single-PR mode you may render the plan the same way (`python3 -B "$CORE_DIR/scripts/triage_preview.py" render --plan "$TRIAGE_PLAN" --role reviewer`) and show the resulting file in full. Apply/Skip and existing unattended policy govern publication. Preserve approved summary actions if permission is later granted; do not add resolutions.

**Single-PR apply:** use the same shared helper as bulk. Collect complete PR issue comments through `fetch_issue_comments`, complete exact review threads through `fetch_pr_threads`, and the live PR state/head/author. Supply `reviewer_summary.py check` with `{plan, current_pr:{state,head_oid,author}, threads, comments}`. A failed or incomplete collection cannot establish that a summary is absent. The helper checks every covered exact activity and returns the `body`, summary key, covered items and an existing `comment_id` when it recovers the authenticated user's exact publication. Withhold the entire group on stale activity or a conflicting edited summary. Otherwise, only when `comment_id` is null, post the returned body once with the posting block of [Step 8](#step-8-post-replies), with `pr-comment` and `--source "summary:<summary_key>"` instead of `thread-reply` and `--thread`. Record the returned issue-comment ID immediately with `python3 -B "$CORE_DIR/scripts/local_record.py" put-summary --repo "$OWNER/$REPO" --user "$GH_USER" --pr "$PR_NUM" --summary-key "<summary_key>" --comment-id "<comment id>"`; record each covered activity through `reviewer_activity.py record` with `reply_id:null`, `resolved:false` and `summary_comment_id`. Do not record preparation or failed publication as handled. Never create a full-review scope marker from a triage summary.

**Permission loss and old plans:** immediately before each ordinary reviewer resolution, refresh exact activity and permission. Explicit denial (including "does not have the correct permissions" from `ResolveReviewThread`) is final for that activity in this run: retain successful reply records, skip resolution, report the thread still open, and continue. Do not synthesize a new summary that was not approved. Skipped resolution outcomes remain eligible for a fresh triage pass; do not cache them as completed. Keep skipped activity keys and reasons for the current single-PR pass; bulk persists these for resume. Generic API failures remain retryable and rate limits retain existing pause behavior.

## Prepare Mode (`TRIAGE_MODE=prepare`)

Bulk triage (`commands/bulk.md`) runs this file once per PR in a **triage worker** subagent with `TRIAGE_MODE=prepare`. Without `TRIAGE_MODE=prepare`, skip the bulk preparation instructions in this section and follow the single-PR steps below, including Reviewer Mode when selected.

A prepare run does the thinking of a triage pass in the PR's isolated worktree, and **records** every action that would touch the PR instead of performing it. Nothing is pushed, posted or resolved, and nothing asks the user anything. The bulk decision step and `bulk-apply.sh triage` act on the recorded plan later. Author-role preparation keeps its existing bot-fix behavior. Reviewer-role preparation follows Reviewer Mode, never edits or commits code, and records only exact owned thread outcomes for later approval/apply.

Before reviewer preparation, fetch and store the **current PR head** as `expected_head`; the detached `TRIAGE_ROOT` must be at that same commit. A stale checkout fails preparation and cannot produce an applicable plan.

**Inputs** (given by `bulk.md`):

| Variable | Meaning |
|---|---|
| `TRIAGE_MODE` | `prepare` |
| `TRIAGE_ROLE` | trusted role from bulk state: `author` or `reviewer` |
| `GH_HOST` | GitHub hostname from the invoking repository URL |
| `PR_OWNER`, `PR_REPO` | base repository owner and name from the bulk run state |
| `GH_USER` | authenticated GitHub user from the bulk run state |
| `--pr <n>` | the PR to triage (Step 1 uses it directly) |
| `TRIAGE_ROOT` | absolute path of the PR's worktree, detached at the PR head |
| `TRIAGE_PLAN` | absolute path of the plan file to write, `<bulk run dir>/pr-<n>/triage-plan.json` |
| `TRIAGE_STATE_FILE` | where earlier versions kept the triage state, `<PROJECT_DIR>/.cc-review/.triage-state.json`; read once, never written |
| `PROJECT_DIR`, `CC_REVIEW_CORE_DIR` | the invoking repository and the core directory |
| `--config`, `--profile` | as in single-PR triage (`--spec` is rejected in bulk mode) |

**Rules:**
- Every shell block runs in `PROJECT_DIR` (configuration, git remotes and `gh` come from the invoking repository) and starts with `export TRIAGE_STATE_FILE="<value>" TRIAGE_REPOSITORY="$PR_OWNER/$PR_REPO" TRIAGE_USER="$GH_USER"`, so every `triage-state.sh` call uses the local record of the PR's repository and never looks for a file inside the worktree.
- Every file you read or edit is addressed by its absolute path under `TRIAGE_ROOT` (`$TRIAGE_ROOT/<thread.path>`), and every git command runs as `git -C "$TRIAGE_ROOT" ...`. Never edit, stage or commit in `PROJECT_DIR`.
- Never push, post a reply, post a review, or resolve a thread. Never ask the user.

**Plan file.** Create it once, right after Step 2, then add entries with `jq` (pass texts through `--arg`, never by pasting them into the filter):

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; export TRIAGE_STATE_FILE="{TRIAGE_STATE_FILE}"
TRIAGE_PLAN="{TRIAGE_PLAN}"; TRIAGE_ROOT="{TRIAGE_ROOT}"; PR_NUM="{PR_NUM}"
TRIAGE_ROLE="{TRIAGE_ROLE}"; GH_HOST="{GH_HOST}"; PR_OWNER="{PR_OWNER}"; PR_REPO="{PR_REPO}"; GH_USER="{GH_USER}"
EXPECTED_HEAD=$(gh pr view "$PR_NUM" --repo "$GH_HOST/$PR_OWNER/$PR_REPO" --json headRefOid -q .headRefOid) || exit 1
CHECKOUT_HEAD=$(git -C "$TRIAGE_ROOT" rev-parse HEAD) || exit 1
[ "$CHECKOUT_HEAD" = "$EXPECTED_HEAD" ] || { echo "STATUS failed reason=stale checkout"; exit 1; }
jq -n --argjson pr "$PR_NUM" --arg base "$EXPECTED_HEAD" --arg role "$TRIAGE_ROLE" \
  --arg host "$GH_HOST" --arg repository "$PR_OWNER/$PR_REPO" --arg user "$GH_USER" \
  '{pr: $pr, triage_role: $role, expected_head: $base, base_head: $base,
    activity_identity: {host: $host, repository: $repository, user: $user, pr: $pr},
    prepared_commit: null, replies: [], cc_review_threads: [], stale_resolutions: [], human: [], resolution_summary: null}' > "$TRIAGE_PLAN"
```

Add each entry in a block like this one (the example records one Step 8 reply; the other lists work the same way with their fields from the table below):

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; export TRIAGE_STATE_FILE="{TRIAGE_STATE_FILE}"; TRIAGE_PLAN="{TRIAGE_PLAN}"
# plan_add <list> <entry-json>: appends one entry to a list of the plan
plan_add() {
  jq --arg k "$1" --argjson e "$2" '.[$k] += [$e]' "$TRIAGE_PLAN" > "$TRIAGE_PLAN.tmp" && mv "$TRIAGE_PLAN.tmp" "$TRIAGE_PLAN"
}
# Example: a reply entry (Step 8)
plan_add replies "$(jq -n --argjson cid "$COMMENT_DB_ID" --arg tid "$THREAD_NODE_ID" --arg author "$AUTHOR" \
  --arg path "$THREAD_PATH" --argjson line "${THREAD_LINE:-null}" --arg body "$REPLY_BODY" --arg action "$ACTION" \
  --argjson resolve "$RESOLVE" --argjson self "$SELF_RESOLVES" \
  '{comment_id: $cid, thread_id: $tid, author: $author, path: $path, line: $line, body: $body,
    action: $action, resolve: $resolve, self_resolves: $self}')"
```

**Steps in prepare mode:**

| Step | In prepare mode |
|---|---|
| 1 | `PR_NUM` from `--pr`; owner and repo from `gh repo view` in `PROJECT_DIR` |
| 2 | runs, with `TRIAGE_STATE_FILE`, `TRIAGE_REPOSITORY` and `TRIAGE_USER` exported; then create the plan file. For an `UNSETTLED` thread (Step 4) nothing is asked or planned: list it in `triage-summary.md` |
| 3a, 3b | author role: run unchanged. Reviewer role: collect all pages with thread `viewerCanResolve` and comment `id`, `databaseId`, `updatedAt`, `originalCommit`, `pullRequestReview`, `comments.totalCount` and `comments.pageInfo`; any truncated thread is incomplete and cannot produce an applicable outcome |
| 3c | **skipped**: the local CodeRabbit fallback posts to the PR. The summary says `CodeRabbit: rate-limited (local fallback not run in bulk mode)` when the rate-limit comment exists |
| 3d | runs unchanged (read only) |
| 4 to 6 | author role: run unchanged, with reads and edits under `TRIAGE_ROOT` (6e checks `$TRIAGE_ROOT/<path>`). Reviewer role: read current code at `expected_head`, verify each exact owned thread outcome, and do not edit files |
| 7 | author role: stage and commit in the worktree (`git -C "$TRIAGE_ROOT" add ...`, `git -C "$TRIAGE_ROOT" commit` with the Step 7 message), **no push**. Record the commit as before. Reviewer role: **skip**; `prepared_commit` stays null and no reviewer commit is permitted |
| 7b | **skipped**: CI is not checked in bulk mode (the bulk summary says so per pushed PR) |
| 7c | **skipped**: `bulk-apply.sh triage` re-reads the threads after the push and re-maps ids by path, line and author |
| 8 | author role: each reply is **recorded** in `.replies[]` as before. Reviewer role: record only owned exact-thread work in `.cc_review_threads[]`, with `comment_id` (exact root REST database ID), `thread_id`, exact `activity`, `outcome`, `viewer_can_resolve`, `action`, `resolve`, and `body` (the visible text, without hidden lines); retain a verified no-post outcome with an empty body |
| 9 | author role: the Step 9 table decides each reply entry's `resolve` and `self_resolves`; reviewer role: **skip**, because only exact verified reviewer outcomes may request resolution |
| 9b | author role: stale handled thread ids are **recorded** in `.stale_resolutions[]`; reviewer role: **skip** and leave `.stale_resolutions[]` empty |
| 10, 11 | author role: run unchanged; reviewer role: **skip author bot handling** and continue to Step 11b only for exact owned cc-review threads |
| 11b | author role: assessment runs unchanged and records proposed replies as before. Reviewer role: do not use author bot-fix handling; verify the selected owned threads using the shared helper and record exact thread/root/head/conversation activity plus outcome, not a broad PR-level review state |
| 12 | author role: **collect instead of prompting** for each unresolved human thread and record `.human[]`; the bulk decision step asks the user. Reviewer role: **skip human-thread collection and drafting**; manual threads are inbox context only and `.human[]` stays empty |
| 12b | runs unchanged (it only reads and formats); its output goes into `triage-summary.md` |
| 12c | **skipped**: coverage remediation never runs in bulk mode (FR-014); the summary still flags files below the threshold |
| 13 | the summary is **written** to `triage-summary.md` next to the plan (`$(dirname "$TRIAGE_PLAN")/triage-summary.md`) instead of printed; author-role human comments count as pending, reviewer-role deferred/unclear owned outcomes remain visible; `CI status: not checked (bulk mode)` |
| 14 | **skipped**: `bulk.md` offers the idea-inbox capture once after its decision step |
| 15 | runs; a low rate limit ends the worker with `STATUS failed reason=rate-limited` |

**Return.** Reviewer role finalizes the grouped summary with `reviewer_summary.py prepare` before writing `triage-summary.md`; include its draft and resolution/notification counts. Reviewer role keeps `prepared_commit: null`; unanswered questions and deferred/unclear outcomes remain visible and are not marked handled. The worker's final reply is exactly one line:
- Author role: `STATUS ok valid=<accepted bot fixes> rejected=<n> deferred=<n> human=<n> commit=<sha or none>`
- Reviewer role: `STATUS ok valid=<confirmed fixes and accepted explanations> rejected=<still-present findings> deferred=<deferred or unclear outcomes> human=0 commit=none`
- `STATUS failed reason=rate-limited` when the hosting service rate-limits a call (`API rate limit exceeded`, `secondary rate limit`, HTTP 403/429 on a page)
- `STATUS failed reason=<short reason>` for any other stop (the plan file may be incomplete; `bulk.md` marks the PR failed)

## Script References

The command shim already resolved the cc-review core directory (the directory that contains `commands/triage.md`); set `CC_REVIEW_CORE_DIR` to that absolute path at the top of every shell block of this command, since the harness may run each block in a new shell. Resolve `CORE_DIR` from it once:

```bash
# $0 names this file only when the command file itself is executed; in a
# harness-run block it is the shell (zsh, bash), so it is a fallback only.
if [ -n "${CC_REVIEW_CORE_DIR:-}" ] && [ -f "$CC_REVIEW_CORE_DIR/commands/triage.md" ]; then
  CORE_DIR="$CC_REVIEW_CORE_DIR"
else
  case "$0" in
    */commands/triage.md) CORE_DIR="$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)" ;;
    *) echo "Error: cc-review core directory unknown; set CC_REVIEW_CORE_DIR to the core path the shim resolved" >&2; exit 1 ;;
  esac
fi
export CC_REVIEW_CORE_DIR="$CORE_DIR"
TRIAGE_STATE="$CORE_DIR/scripts/triage-state.sh"
SANITIZE_JSON="$CORE_DIR/scripts/sanitize-gh-json.py"
PLATFORM="$CORE_DIR/scripts/platform.sh"
```

## Config Resolution

```bash
source "$CORE_DIR/scripts/resolve-config.sh"
```

Initialize the merged config from all layers. `--config` and `--profile` are parsed from command arguments (`CONFIG_FLAG`, `PROFILE_FLAG`; leave them empty when not given). Pass them as `"${VAR:--}"` (`-` means "not provided"): zsh keeps an unquoted `${VAR:+--config "$VAR"}` as one word.

```bash
if ! resolve_config_init --config "${CONFIG_FLAG:--}" --profile "${PROFILE_FLAG:--}"; then
  exit 1
fi
resolve_config_validate_types
```

## Step 1: Resolve PR Context

Determine the PR number using this resolution order:

1. **Explicit argument**: If `--pr <number>` is provided, use that directly.
2. **Current branch**: Detect the open PR for the current branch:
   ```bash
   BRANCH=$(git branch --show-current)
   PR_NUM=$(gh pr view "$BRANCH" --json number --jq '.number' 2>/dev/null)
   ```
3. **Recent PRs by author**: If the current branch has no associated PR, list recent open PRs authored by the current user:
   ```bash
   gh pr list --author "@me" --state open --limit 10 --json number,title,headRefName
   ```
   - If exactly **one** PR is found, use it and inform the user: "No PR on current branch `$BRANCH`, using PR #N (`title`)".
   - If **multiple** PRs are found, present the list to the user and ask which one to triage. Do not proceed until the user selects one.
   - If **no** PRs are found, report "No open PR found for branch `$BRANCH` and no open PRs by you in this repo" and stop.

Verify `gh` authentication by checking the exit code. If it fails, report "gh CLI not authenticated, run `gh auth login`" and stop without partial processing.

**Validate PR number**: Ensure `PR_NUM` is a positive integer. If `--pr` was provided with a non-numeric value, report "Invalid PR number" and stop.

Extract owner and repo:

The PR lives in the base repository as `gh` resolves it, which in a fork checkout is not `origin`:

```bash
OWNER=$(gh repo view --json owner -q .owner.login 2>/dev/null) || OWNER=""
REPO=$(gh repo view --json name -q .name 2>/dev/null) || REPO=""
```

**Validate extracted values**: If `OWNER` or `REPO` is empty (e.g., no remote points to a GitHub repository), report "Could not resolve the PR's GitHub repository. Ensure the repository has a GitHub remote and gh is authenticated." and stop.

## Step 2: Initialize State

```bash
GH_USER=$(gh api user -q .login) || exit 1
export TRIAGE_REPOSITORY="$OWNER/$REPO" TRIAGE_USER="$GH_USER"
"$TRIAGE_STATE" init "$PR_NUM"
# One id for this triage pass, and a directory for the texts it posts
TRIAGE_RUN="triage-$PR_NUM-$(date -u +%Y%m%dT%H%M%SZ)"; TRIAGE_TMP=$(mktemp -d)
echo "TRIAGE_RUN=$TRIAGE_RUN TRIAGE_TMP=$TRIAGE_TMP"
```

Keep the printed `TRIAGE_RUN` and `TRIAGE_TMP` for the whole pass, and set `TRIAGE_REPOSITORY` and `TRIAGE_USER` in every later block that calls `$TRIAGE_STATE`.

The handled threads are kept in the local record of this repository and login (`${XDG_STATE_HOME:-~/.local/state}/cc-review/records/`), shared by every clone and worktree on this machine. `.cc-review/.triage-state.json`, where earlier versions kept them, is read once into the record and no longer written. `INIT ... recorded=0` means that this machine knows nothing about earlier triage of this PR: Step 4 then goes by authorship.

## Step 3: Fetch Review Threads

Fetch ALL review threads with their comments using GraphQL. PRs with many review comments (e.g., 3 bots x 20+ findings each) regularly exceed 100 threads, so pagination is mandatory.

**Important**: GitHub API responses can contain raw control characters (U+0000-U+001F) in comment bodies, which break `jq`. The sanitizer script MUST be in the pipeline between `gh api graphql` and any `jq` call.

**CRITICAL**: The entire fetch-sanitize-extract pipeline below MUST run in a SINGLE Bash tool call. Do NOT split it across multiple Bash calls, because shell variables (`PAGE_JSON`, `ALL_THREADS`, `CURSOR`) do not persist between calls, and the sanitized JSON data can be corrupted by re-serialization through `echo`.

### 3a: Pagination Loop

You MUST use a pagination loop. A single fetch is NOT sufficient -- a PR with 150 threads returns only the first 100, silently dropping the rest.

Run this entire block in one Bash call. Replace `$SANITIZE_JSON` with the literal path from the Script References section:

```bash
ALL_THREADS="[]"
CURSOR=""
PAGE=1

while true; do
  set --
  [ -n "$CURSOR" ] && set -- -f "cursor=$CURSOR"

  # Fetch and sanitize in one pipeline - never run jq on unsanitized output
  PAGE_JSON=$(gh api graphql -f query='
    query($owner: String!, $repo: String!, $number: Int!, $cursor: String) {
      repository(owner: $owner, name: $repo) {
        pullRequest(number: $number) {
          reviewThreads(first: 100, after: $cursor) {
            totalCount
            pageInfo {
              hasNextPage
              endCursor
            }
            nodes {
              id
              isResolved
              viewerCanResolve
              path
              line
              comments(first: 100) {
                totalCount
                pageInfo { hasNextPage hasPreviousPage }
                nodes {
                  id
                  databaseId
                  author {
                    login
                    ... on Bot { id }
                  }
                  body
                  createdAt
                  updatedAt
                  originalCommit { oid }
                  pullRequestReview { databaseId author { login } body commit { oid } }
                }
              }
            }
          }
        }
      }
    }
  ' -f owner="$OWNER" -f repo="$REPO" -F number="$PR_NUM" "$@" \
    | python3 "$SANITIZE_JSON")

  # Use printf '%s' instead of echo to preserve sanitized JSON intact
  PAGE_THREADS=$(printf '%s' "$PAGE_JSON" | jq '.data.repository.pullRequest.reviewThreads.nodes')
  ALL_THREADS=$(printf '%s\n%s' "$ALL_THREADS" "$PAGE_THREADS" | jq -s '.[0] + .[1]')

  # Check for next page
  HAS_NEXT=$(printf '%s' "$PAGE_JSON" | jq -r '.data.repository.pullRequest.reviewThreads.pageInfo.hasNextPage')
  if [ "$HAS_NEXT" != "true" ]; then
    break
  fi

  CURSOR=$(printf '%s' "$PAGE_JSON" | jq -r '.data.repository.pullRequest.reviewThreads.pageInfo.endCursor')
  PAGE=$((PAGE + 1))
done

TOTAL_COUNT=$(printf '%s' "$PAGE_JSON" | jq -r '.data.repository.pullRequest.reviewThreads.totalCount')
FETCHED_COUNT=$(printf '%s' "$ALL_THREADS" | jq 'length')
if [ "$TRIAGE_ROLE" = reviewer ]; then
  INCOMPLETE_THREAD_IDS=$(printf '%s' "$ALL_THREADS" | jq -r '.[] | select(.comments.totalCount != (.comments.nodes | length) or .comments.pageInfo.hasNextPage != false or .comments.pageInfo.hasPreviousPage != false) | .id')
  [ -z "$INCOMPLETE_THREAD_IDS" ] || echo "Reviewer thread conversations are incomplete; keep these exact thread IDs visible and do not prepare actions for them: $(printf '%s' "$INCOMPLETE_THREAD_IDS" | paste -sd, -)"
fi
```

### 3b: Verify Complete Fetch

After the pagination loop, verify all threads were fetched:

```
Fetched $FETCHED_COUNT / $TOTAL_COUNT review threads (in $PAGE pages)
```

**Hard rule**: If `FETCHED_COUNT < TOTAL_COUNT`, something went wrong with pagination. Report the mismatch and stop -- do not proceed with partial data.

If the API returns a 403 or 429 status on any page, detect rate limiting: report remaining rate limit info, and exit cleanly. Progress is already saved in the state file.

### 3c: CodeRabbit Rate Limit Detection and Local Fallback

After fetching review threads, check if CodeRabbit was rate-limited. CodeRabbit posts a summary comment (not an inline review thread) containing "Review limit reached" when the PR review limit is hit.

**Detection**: Fetch PR issue comments (not review threads) and check for a CodeRabbit rate-limit message:

```bash
CR_RATE_LIMITED=$(gh api "repos/$OWNER/$REPO/issues/$PR_NUM/comments" \
  --jq '[.[] | select(.user.login == "coderabbitai[bot]" and (.body | test("Review limit reached")))] | length' \
  2>/dev/null || echo "0")
```

**If `CR_RATE_LIMITED` > 0**: CodeRabbit could not review this PR due to rate limits. Check if the `coderabbit` CLI is available for a local review:

```bash
if command -v coderabbit >/dev/null 2>&1; then
  echo "CodeRabbit PR review was rate-limited. Running local CodeRabbit review as fallback..."
  coderabbit review --fresh 2>&1 || echo "WARNING: Local CodeRabbit review failed"
fi
```

If the local review succeeds, `coderabbit review` posts review comments directly to the PR (same as the bot would). The triage command then processes these comments in the normal flow (they appear as `coderabbitai[bot]` threads when fetched again, or as local output to parse).

**After running local review**, re-fetch review threads (go back to Step 3a) to pick up any new comments the local CLI posted. To avoid an infinite loop, only re-fetch once:

```bash
if [ "$CR_RATE_LIMITED" -gt 0 ] && command -v coderabbit >/dev/null 2>&1; then
  # Re-fetch after local review (one retry only)
  # ... repeat 3a pagination loop ...
fi
```

**If `coderabbit` CLI is not available**: Skip silently. The triage proceeds with whatever review threads exist from other bots. Report in the summary:
```
**CodeRabbit**: rate-limited (CLI not available for local fallback)
```

**If `CR_RATE_LIMITED` is 0**: No rate limit detected. Proceed normally to Step 3d.

### 3d: Fetch Issue Comments and Parse Status Bot Data

**Mandatory**: This step MUST run on every triage pass, even when there are zero review threads. Codecov and other status bots post as issue comments (not review threads), so they are invisible to the review thread scan. Skipping this step is the most common cause of missed coverage regressions.

Fetch PR issue comments (these are distinct from review threads fetched in Step 3a):

```bash
ISSUE_COMMENTS=$(gh api "repos/$OWNER/$REPO/issues/$PR_NUM/comments" 2>/dev/null || echo "[]")
```

#### Status Bot Detection

Detect status bots from the issue comments:

```bash
STATUS_BOT_DATA=$(printf '%s' "$ISSUE_COMMENTS" | jq '[.[] | select(.user.type == "Bot" or (.user.login | test("\\[bot\\]$|codecov|coveralls|dependabot|renovate|netlify|vercel|sonarcloud|snyk"; "i")))] | group_by(.user.login) | map({bot: .[0].user.login, count: length, latest: (sort_by(.created_at) | last)})')
```

**Known status bot profiles:**

| Bot | Type | What to extract |
|-----|------|-----------------|
| `codecov-commenter` or `codecov[bot]` | Coverage | Coverage delta (look for "Coverage" and percentage change) |
| `coveralls` | Coverage | Coverage percentage |
| `dependabot[bot]` | Dependency | Update type (security/version) |
| `renovate[bot]` | Dependency | Update type |
| `netlify[bot]` | Deploy preview | Preview URL |
| `vercel[bot]` | Deploy preview | Preview URL |
| `sonarcloud[bot]` | Quality | Quality gate status (Passed/Failed) |
| `snyk-bot` | Security | Vulnerability count |

**For each detected status bot**, extract a summary from the latest comment:

- **Dependabot/Renovate**: Note the update: `dependabot: security update for lodash`.
- **Deploy previews**: Extract the URL: `netlify: preview at https://...`.
- **Other bots**: Just note presence: `sonarcloud: Quality Gate Passed`.

#### Codecov Deep Parse

For Codecov (`codecov-commenter` or `codecov[bot]`), extract detailed per-file coverage from the comment body instead of just the one-line delta. Codecov comments contain a markdown table with per-file patch coverage and missing line counts.

**1. Extract the overall project coverage:**

Parse the comment body for the project coverage line. Look for patterns like:
- `| **Totals** |` or `| Totals |` row with percentage
- `Coverage:` or `codecov` header lines with percentage and delta

Extract: current percentage, previous percentage, delta.

**2. Extract per-file patch coverage table:**

Codecov comments include a `Files with Reduced Coverage` or `Impacted Files` table. Parse it to extract:

| Column | What to extract |
|--------|-----------------|
| File path | Relative file path (may be truncated with `...`) |
| Patch % | Patch coverage percentage for lines changed in this PR |
| Missing lines | Count of uncovered lines in the patch |

Build a list of files with their patch coverage and missing line counts.

**3. Check patch threshold:**

Read the configurable threshold from config:

```bash
PATCH_THRESHOLD=$(resolve_config "triage.codecov.patch_threshold" "80")
```

For each file in the per-file table, if its patch coverage is below `PATCH_THRESHOLD`, flag it as an **actionable finding** (not just informational). Store the flag alongside the coverage data for use in Step 12c.

Store all parsed Codecov data as `CODECOV_DATA` for use in Steps 6, 12b, 12c, and 13. If no Codecov comment is found, `CODECOV_DATA` is empty.

## Step 4: Partition Threads

Parse the GraphQL response and partition threads into bot and human categories.

For each thread in `reviewThreads.nodes`:

0. **Settle interrupted replies first** (once, before looking at any thread). A reply of an earlier pass may be on the PR although GitHub's answer never arrived:
   ```bash
   source "$PLATFORM"; source "$CORE_DIR/scripts/rate-limit.sh"
   fetch_pr_threads "$PR_NUM" "$OWNER" "$REPO" > "$TRIAGE_TMP/threads.json" \
     || jq -e 'type == "array"' "$TRIAGE_TMP/threads.json" >/dev/null 2>&1 || exit 1
   "$TRIAGE_STATE" settle "$PR_NUM" "$TRIAGE_TMP/threads.json"
   ```
   `FOUND <comment id> <reply id>`: the reply is there; the thread is now recorded as answered. `UNSETTLED <comment id> <started_at>`: no matching reply was found. Ask one single-select question per line: "An earlier attempt to reply to <thread link> at <started_at> may have gone through, but no matching reply was found. What should happen?" with the options **It is already there, do not post** (`"$TRIAGE_STATE" answer "$PR_NUM" "<comment id>" posted`) and **Post it now** (the same with `retry`; the thread is then triaged as new; an attempt younger than 30 minutes may still be posting, so `retry` is refused until then and the thread waits for a later pass). Never answer the question on the user's behalf. Without an answer, leave the thread alone in this pass and report it in Step 13.
1. **Skip resolved threads**: If `isResolved` is true, skip entirely.
2. **Check state by exact comment ID**: For the first comment's `databaseId`, run:
   ```bash
   STATE_RESULT=$("$TRIAGE_STATE" get "$PR_NUM" "$COMMENT_DB_ID" 2>/dev/null || echo "")
   ```
   **Hard rule**: The ONLY way to determine if a comment was already handled is the local record for the specific `databaseId`, or the authorship rule below. Do NOT skip comments based on bot author name, file path, or similarity to previously handled comments. Bots re-post comments with new IDs after PR updates, so the old IDs are no longer valid. If `STATE_RESULT` is empty or `NOT_FOUND`, the comment is NEW and must be processed.
   **Authorship rule**: a thread that is not in the local record also counts as handled when its newest comment is by `GH_USER` and either ends with a hidden `<!-- cc-review-triage` line (an earlier version posted it) or Step 2 printed `recorded=0` (another machine, or a deleted record). Say in the Step 13 summary how many threads were recognized by authorship.
   For non-empty state results: if already handled, check for re-evaluation (see Step 10 for loop mode). For non-loop first invocations, skip handled comments.
3. **Determine author type**: Check the first comment's author. The primary indicator is the GraphQL `... on Bot { id }` fragment: if the author has a `Bot` type in the response, classify as bot. As a secondary fallback (for cases where the GraphQL type fragment is absent), check if the author login ends with `[bot]`. Classify as human only when neither indicator matches. The GraphQL type takes priority.

Create two lists:
- **Bot threads**: Threads where the first comment is from a bot author
- **Human threads**: Threads where the first comment is from a human author

## Step 5: Bot Profile Matching

For each bot thread, match the bot author against known profiles.

**Hardcoded profiles**:

| Bot Login | Self-Resolves | Auto-Resolve After Handling |
|-----------|--------------|----------------------------|
| `coderabbitai[bot]` | Yes | No |
| `copilot[bot]` | No | Yes |
| `devin-ai-integration[bot]` | No | Yes |
| `greptile-apps[bot]` | No | Yes |

**Config overrides**: Read bot profile overrides from the merged config (which respects --config, --profile, and the full resolution chain):

```bash
if [ -n "$CC_REVIEW_MERGED_CONFIG" ] && [ -f "$CC_REVIEW_MERGED_CONFIG" ]; then
  CUSTOM_PROFILES=$(yq -o=json '.triage.bot_profiles // []' "$CC_REVIEW_MERGED_CONFIG")
  OVERRIDES=$(yq -o=json '.triage.overrides // {}' "$CC_REVIEW_MERGED_CONFIG")
else
  CONFIG_FILE=$(resolve_config_file)
  if [ -n "$CONFIG_FILE" ]; then
    CUSTOM_PROFILES=$(yq -o=json '.triage.bot_profiles // []' "$CONFIG_FILE")
    OVERRIDES=$(yq -o=json '.triage.overrides // {}' "$CONFIG_FILE")
  fi
fi
```

Apply overrides to hardcoded profiles. For unknown bots (no matching profile), use conservative defaults: `selfResolves=false`, `autoResolve=false`.

## Step 5b: Bot Discovery Log

Before processing, log all discovered bot authors and thread counts. This makes it visible if any bot's threads are later skipped.

```
Found bot threads:
- copilot[bot]: 4 threads
- devin-ai-integration[bot]: 12 threads
- coderabbitai[bot]: 19 threads
Total: 35 bot threads to process
```

**Hard rule**: Every bot thread listed here MUST be individually assessed in Step 6. Do NOT batch-resolve, skip, or ignore threads from any bot. If a bot is not in the hardcoded profiles, use conservative defaults -- but still assess each thread.

## Step 6: Assess and Apply Bot Fixes

For each unresolved bot thread -- across ALL bot authors, not just one -- process the bot's suggestion:

### 6a: Read the Context

1. Read the comment body to understand the suggestion.
2. Read the file referenced by `thread.path` at the relevant lines.
3. If a spec was provided via `--spec`, include relevant spec requirements as context.
4. If `CODECOV_DATA` (from Step 3d) contains an entry for `thread.path`, include the file's patch coverage percentage and missing line count as additional context. This surfaces whether the bot's suggestion overlaps with a coverage gap, which strengthens the case for accepting fixes that add error handling or branch coverage.

### 6b: Assess Validity

Evaluate the bot suggestion against the actual code. **Code correctness is the primary concern**, not spec compliance. A bot comment that identifies a real bug or inconsistency is valid even if the spec doesn't mention it. A rejection that only argues "the spec says X" without verifying the code actually does X is not acceptable.

Assessment approach:

1. **Verify the specific claim.** If the bot says "code does X but should do Y", confirm what the code *actually* does. Read the relevant lines and trace the logic. Do not assume alignment.
2. **Check for real issues.** Does the code have the bug/inconsistency the bot describes? Would the suggestion improve correctness, clarity, or robustness?
3. **Then check spec alignment.** If both code and suggestion are valid, prefer the approach that aligns with spec requirements. If the spec contradicts correct behavior, flag the spec for update.

Verdicts:

- **Valid**: The suggestion identifies a real issue (bug, inconsistency, misleading documentation) or improves code quality. The fix can be applied within the current PR scope.
- **Invalid**: The code is demonstrably correct at the specific lines cited, and the suggestion would not improve it. The rejection MUST cite the specific line(s) or function(s) that prove the bot wrong.
- **Deferred**: The suggestion has merit but is out of scope for this PR -- it requires a larger refactoring, an architectural change, a new feature, or touches code outside the PR's intent. The issue is real but cannot be addressed with a localized fix.

### 6c: Apply, Skip, or Defer

- **If valid**: Apply the fix using the Edit tool. Track the file path and a 1-line summary for the batch commit message.
- **If fix application fails** (file changed, line mismatch, syntax error): Skip the fix, mark for a reply noting the fix could not be applied automatically, and continue.
- **If invalid**: Skip the fix. Prepare a rejection reply with 1-5 sentence justification.
- **If deferred**: Skip the fix. Track the item in a deferred list with: bot author, file path, 1-line summary of the suggested improvement, and why it's out of scope. Prepare a deferral reply.

### 6d: Conflict Detection

Before applying a fix, check if another fix in this batch already modified the same file at overlapping lines. If so, skip the later fix and note the conflict for the summary.

### 6e: Deleted File Detection

If `thread.path` refers to a file that does not exist in the working tree, skip the fix and reply noting the target file no longer exists.

### 6f: Summary Comment Detection

If a bot comment is not attached to a specific file/line (no `path` or `line`), skip it. Summary comments are informational, not actionable.

## Step 7: Batch Commit and Push

After processing all bot comments, if any fixes were applied:

1. Stage all changed files.
2. Create a single commit:

```
fix: apply bot review suggestions (#<PR_NUM>)

Applied fixes from bot review comments:
- Comment #<id>: <1-line summary>
- Comment #<id>: <1-line summary>
...

Assisted-By: 🤖 Claude Code
```

3. Push to the remote branch.

If the commit or push fails (branch protection, remote rejection), report the error, keep the applied fixes in the working tree (do not revert), and skip reply posting for accepted comments (since fixes are not on the remote yet). Continue posting rejection replies.

Capture the commit SHA after pushing for use in acceptance replies.

## Step 7b: Check CI Status After Push

After pushing triage fixes, check if GitHub Actions CI is passing. Triage fixes can introduce regressions (e.g., a bot suggestion that breaks a test).

**Skip this step if**: no fixes were applied (nothing was pushed), or `gh` CLI is not available.

**Procedure:**

1. **Wait briefly for CI to start** (CI may take a few seconds to queue after a push):
   ```bash
   sleep 10
   ```

2. **Poll CI status** (up to 3 polls, 30 seconds apart):
   ```bash
   CI_OUTPUT=$(gh pr checks "$PR_NUM" 2>&1 || true)
   ```

   Check the output:
   - If all checks show `pass`/`success`: CI is green. Proceed to Step 8.
   - If checks show `pending`/`queued`/`in_progress`: Wait 30 seconds and poll again (up to 3 polls total). If still pending after 3 polls, report the status and proceed (do not block indefinitely).
   - If any check shows `fail`/`error`: Attempt a fix (see below).

3. **On CI failure**: Read the failing run's log:
   ```bash
   FAILING_URL=$(gh pr checks "$PR_NUM" --json name,state,detailsUrl --jq '.[] | select(.state == "FAILURE") | .detailsUrl' 2>/dev/null | head -1)
   ```

   Extract the run ID from the URL and read the failure log:
   ```bash
   RUN_ID=$(echo "$FAILING_URL" | grep -oE '[0-9]+$')
   gh run view "$RUN_ID" --log-failed 2>/dev/null | tail -50
   ```

   Scope the fix to files changed in this triage pass. Attempt to fix the issue (max 1 attempt). If the fix succeeds:
   ```bash
   git add -u
   git commit -m "fix: repair CI after triage fixes (#$PR_NUM)

   Assisted-By: 🤖 Claude Code"
   git push
   ```

   If the fix fails or the failure is unrelated to triage changes, report it in the summary and continue:
   ```
   WARNING: CI is failing after triage fixes. The failure may need manual attention.
   Failing check: <check-name>
   ```

4. **Report CI status** in Step 13 summary (add a line after the commit SHA):
   ```
   **CI status**: passing | failing (<check-name>) | pending (timed out waiting)
   ```

## Step 7c: Re-fetch Comment IDs After Push

Some bots (notably `devin-ai-integration[bot]`) delete and re-post their review comments when a PR is updated (new commits or force-push). This means the `databaseId` values collected in Step 3 may now be stale (return 404 when replying).

**Skip this step if**: no fixes were applied (nothing was pushed in Step 7).

**Procedure**:

1. Identify which bots in the processed set have `selfResolves=false` (from the bot profile in Step 5). These are the bots likely to re-post.

2. If any such bots exist, re-fetch review threads using the same GraphQL query from Step 3a (full pagination).

3. For each processed comment, match the old thread to the new thread by `path` and `line` (file path and line number). If a match is found and the `databaseId` has changed, update the comment ID mapping:

```bash
# For each processed comment, update ID if the thread was re-posted
# OLD_ID -> NEW_ID mapping built by matching (path, line, author)
```

4. Use the updated IDs for all reply posting in Step 8. Log any ID changes:

```
Re-fetched comment IDs after push (bot re-post detected):
- Comment <old_id> -> <new_id> (devin-ai-integration[bot], path/to/file.sh:42)
```

If a thread cannot be matched (path+line+author combination not found in the re-fetched data), skip replying to that thread and report it in the Step 13 summary as "reply skipped (thread not found after push)".

## Step 8: Post Replies

For each bot comment that was processed, write the reply text with your file-write tool to `$TRIAGE_TMP/<comment id>.md` (never through a shell literal: replies quote untrusted comments), then post it with this block. `post-once.sh` asks the local record and the thread first, so a retry never posts the reply twice. `THREAD_NODE_ID` and `COMMENT_DB_ID` (the thread's first comment) use the updated IDs from Step 7c if applicable:

```bash
export TRIAGE_REPOSITORY="$OWNER/$REPO" TRIAGE_USER="$GH_USER"
set -- thread-reply --owner "$OWNER" --repo "$REPO" --pr "$PR_NUM" --user "$GH_USER" --command triage \
  --run-id "$TRIAGE_RUN" --mode "$POSTING_MODE" --body-file "$TRIAGE_TMP/$COMMENT_DB_ID.md" --thread "$THREAD_NODE_ID"
[ -n "${EARLIER_ATTEMPT:-}" ] && set -- "$@" --earlier-attempt "$EARLIER_ATTEMPT"
# Reviewer triage: the activity_key of the thread's fingerprint, so another run never answers it again
[ -n "${ACTIVITY_KEY:-}" ] && set -- "$@" --activity "$ACTIVITY_KEY"
RESULT=$("$CORE_DIR/scripts/post-once.sh" "$@" 2>"$TRIAGE_TMP/post.err"); RC=$?
[ -n "$RESULT" ] || RESULT="FAILED $(tail -n 1 "$TRIAGE_TMP/post.err")"
echo "REPLY rc=$RC $RESULT"
```

- `POSTED <reply id> <comment id>` or `FOUND <reply id> <comment id>` (already on the PR): done; record it as below with that reply id.
- `CONFIRMED <started_at>`: the user said that the reply is there; record it with the reply id `user-confirmed`.
- `UNSETTLED <started_at>`: nothing was posted. Ask the question of Step 4 item 0, then run the block again with `EARLIER_ATTEMPT=posted` or `EARLIER_ATTEMPT=retry`.
- `FAILED <message>`: the reply is not recorded. Leave the thread open, never resolve it, and report it in Step 13.
- `rc=75`: GitHub's rate limit; stop and tell the user to re-run later.

The reply texts below carry no hidden lines.

### Acceptance Reply Format

When a fix was applied. Include a brief assessment of why the suggestion is valid before noting the applied fix:

```
<1-5 sentence assessment explaining why the suggestion is correct and what it improves.>

Applied in <SHA>.
```

### Rejection Reply Format

When a suggestion was rejected. Every rejection MUST cite specific evidence (line number, function name, or quoted code) that disproves the bot's claim. Generic assertions like "the code is correct" or "this is by design" without pointing to the proof are not acceptable.

```
<1-5 sentence justification citing the specific code/line that disproves the claim.>
```

### Deferral Reply Format

When a suggestion has merit but is out of scope:

```
Valid point -- this is out of scope for this PR (<1 sentence why: requires larger refactoring / architectural change / etc>). Tracked for follow-up.
```

### Fix Failure Reply Format

When a fix could not be applied:

```
Could not apply this fix automatically (<reason: file changed/line mismatch/etc>). Leaving for manual review.
```

After each reply is posted, record it:

```bash
"$TRIAGE_STATE" set "$PR_NUM" "$COMMENT_DB_ID" "<action>" "$REPLY_ID"
```

Where `<action>` is `accepted`, `rejected`, `deferred`, or `skipped` (for `skipped`, pass `none` as the reply id).

## Step 9: Resolve Handled Threads

**Hard rule**: NEVER resolve a thread without a reply recorded by this triage. Resolving without a reply silently discards review feedback. Before every resolution in this file run `"$TRIAGE_STATE" may-resolve "$PR_NUM" "$COMMENT_DB_ID"` and resolve only when it prints `YES`. The one exception is a thread recognized by the authorship rule of Step 4.

A thread is eligible for resolution when BOTH of these are true:
1. The thread was assessed in Step 6 (valid, invalid, deferred verdict reached), AND
2. A reply was posted in Step 8 (acceptance, rejection, deferral, or fix-failure reply)

Once a reply has been posted, determine whether to resolve based on the verdict and bot profile:

| Verdict | selfResolves=true | selfResolves=false |
|---------|-------------------|--------------------|
| **Rejected** | Resolve | Resolve |
| **Deferred** | Resolve | Resolve |
| **Accepted** | Leave open (bot will self-resolve after acknowledging the fix) | Resolve |

In other words:
- **Rejected or deferred**: Always resolve -- we've made our decision and replied, leaving it open implies it still needs attention.
- **Accepted + selfResolves=true** (e.g., CodeRabbit): Leave open -- the bot will detect the fix was applied and resolve its own thread.
- **Accepted + selfResolves=false** (e.g., Copilot, Devin, unknown bots): Resolve -- the bot won't self-resolve, so we do it.

Resolve via GraphQL:

```bash
gh api graphql -f query='
  mutation($id: ID!) {
    resolveReviewThread(input: {threadId: $id}) {
      thread { isResolved }
    }
  }
' -f id="$THREAD_NODE_ID" && "$TRIAGE_STATE" resolved "$PR_NUM" "$COMMENT_DB_ID"
```

**Never batch-resolve threads.** Each thread must be resolved individually, only after its own reply has been posted. Do not resolve threads that were skipped, not assessed, or that belong to a different processing batch.

### Step 9b: Resolve Stale Handled Threads

On each triage pass, after processing new threads, check for threads that were handled in a previous pass but are still unresolved. A thread is stale-handled when:

1. It is in the local record as `accepted` or `rejected` with a reply (`may-resolve` prints `YES`), or the authorship rule of Step 4 recognizes our reply, AND
2. It is still unresolved on GitHub.
   For a thread recorded as `replied` (its reply was found after an interruption, so the verdict is not recorded), read our reply: it counts as `accepted` or `rejected` when the text clearly says so, otherwise leave it open and report it, AND
3. The last comment in the thread is either from us (the triage reply) or from the bot acknowledging our reply

For each stale-handled thread, resolve it via the same GraphQL mutation above. These were left open due to the previous behavior and should be cleaned up.

## Step 10: Re-evaluation for Loop Mode

When processing threads, for comments that are already marked as handled in the local record:

1. Get the `handledAt` timestamp from the state.
2. Check if any new comments appeared in the thread after `handledAt` (compare `createdAt` of thread comments against `handledAt`).
3. If new activity is detected, re-process the thread (go through Steps 6-9 again for this thread).
4. If no new activity, skip the thread.

## Step 11: Spec-Aware Assessment

When `--spec <path>` is provided, read the spec file at the given path and use it as additional context when assessing bot suggestions in Step 6b.

When rejecting a suggestion that conflicts with a spec requirement, reference the specific requirement ID (e.g., FR-003) in the rejection reply.

If `--spec` is not provided, fall back to code-only analysis. This is not an error.

## Step 11b: cc-review Thread Management

After processing bot and spec-aware assessments, handle threads that were posted by cc-review itself. These are identified by the source footer pattern in the first comment's body.

### 11b-1: Detect cc-review Threads

From the full thread list (fetched in Step 3), identify cc-review threads by checking if the first comment's body contains:
- `_Source: ` followed by a known agent name and ` agent_` (e.g., `_Source: correctness agent_`)
- `_Source: coderabbit` or other external tool attribution
- the review it belongs to is yours: its body ends with a review line (`<!-- cc-review:run-id:<run> ... -->`, posted in marker mode and by earlier versions), or the local record holds the review (marker-free mode; `reviewer_activity.py` checks both)

When neither the record nor a review line shows any cc-review review of this PR, go by authorship: review threads that `GH_USER` started count as cc-review threads. Say so in the summary.

A thread is a cc-review thread if any of these patterns match. Collect these into a separate `cc_review_threads` list. Skip threads already resolved or already handled in the local record.

### 11b-2: Check for Replies and Proactive Verification

For each cc-review thread, check if there are replies after the initial cc-review comment. Look at the thread's comments list (from the GraphQL response) for comments posted after the first comment that are NOT from the cc-review bot.

Split into two groups:
- **Replied threads**: Have human replies. Proceed to Step 11b-3 (assess reply intent).
- **Unreplied threads**: No replies yet. Proceed to Step 11b-2b (proactive verification).

### 11b-2b: Proactive Verification of Unreplied Threads

For each unreplied cc-review thread, check whether the original finding has been addressed in the current code:

1. Read the file at `thread.path` at the line range referenced by the original comment.
2. Parse the original finding's description and suggested fix from the comment body.
3. Determine if the code has changed since the finding was posted (compare against the finding's context).
4. If the issue is resolved in the current code: mark for resolution and post a reply:
   ```
   Resolved: the issue flagged here has been addressed in the current code.
   ```
   Then resolve the thread.
5. If the file was deleted or the relevant code was removed entirely: mark for resolution:
   ```
   Resolved: the file or code section no longer exists.
   ```
6. If the issue still exists: leave the thread open. No action needed.

Post every reply of this step with the block of Step 8, and record each thread as there. Include results in the Step 11b-6 report under a separate line:
```
- Resolved (proactive, code fixed): N
- Resolved (proactive, code removed): N
- Still open (issue persists): N
```

### 11b-3: Assess Reply Intent

For each cc-review thread with replies, parse the most recent reply to determine intent:

- **Fixed**: Reply contains phrases like "fixed", "resolved", "addressed", "done", "applied", or references a commit SHA (e.g., "fixed in abc123")
- **Won't fix**: Reply contains phrases like "won't fix", "intentional", "by design", "not a bug", "working as intended", "accepted risk"
- **Deferred**: Reply contains phrases like "later", "follow-up", "next sprint", "tracked", "backlog"
- **Unclear**: Reply does not match any of the above patterns

### 11b-4: Verify Fix Claims

For replies claiming a fix:

1. Read the file at the path referenced by the thread (`thread.path`)
2. Check the line range around the original finding's location
3. Determine if the code has changed in a way that addresses the original finding's description
4. If the fix is confirmed: mark for resolution
5. If the fix is NOT confirmed (code unchanged or issue persists): leave the thread open

### 11b-5: Handle Assessed Threads

Based on the assessment:

- **Fixed (confirmed)**: Post a reply and resolve the thread:
  ```
  Resolved: fix confirmed in the current code.
  ```
  Then resolve via the platform abstraction (source `$PLATFORM` if not already sourced):
  ```bash
  resolve_thread "$THREAD_NODE_ID"
  ```

- **Won't fix (acknowledged)**: If the rejection reasoning is sound (the reply explains why the flagged pattern is intentional), post a reply and resolve:
  ```
  Acknowledged: marking as intentional per author's explanation.
  ```
  Then resolve the thread.

- **Won't fix (disagreed)**: If the rejection reasoning does not hold up (the original finding identifies a real issue that the reply dismisses without adequate justification), leave the thread open. Do not post a reply.

- **Deferred**: Leave the thread open. No action needed.

- **Unclear**: Leave the thread open. No action needed.

Post every reply of this step with the block of Step 8. Record each assessed thread:
```bash
"$TRIAGE_STATE" set "$PR_NUM" "$COMMENT_DB_ID" "<action>" "$REPLY_ID"
```

### 11b-6: Report

Include cc-review thread results in the Step 13 summary:

```
**cc-review threads**:
- Resolved (fix confirmed): N
- Resolved (acknowledged rejection): N
- Resolved (proactive, code fixed): N
- Resolved (proactive, code removed): N
- Left open (unconfirmed fix): N
- Left open (deferred/unclear): N
- Left open (issue persists): N
```

## Step 12: Human Comment Interactive Review

After all bot comments are processed, handle human comment threads.

**Batch shortcut.** With two or more unresolved human threads, first assess and draft a reply for each (items 1 to 3 below), then show all of them in one overview: numbered, each with the comment, its file and line, the verdict and the drafted reply in full (as message text, never through command output). Then ask one question: **Approve all** (post every drafted reply exactly as shown, in order, with the block of Step 8), **One by one** (the per-thread loop below), or **Skip all** (post nothing; every comment stays open). Record each comment's state as in item 5. In the per-thread loop after an overview, also offer **Approve the rest**: post this and every later drafted reply as shown in the overview.

For each unresolved human thread:

1. **Present the comment**: Show the reviewer's comment text, the file/line context, and the current code.

2. **Assess**: Provide a validity verdict:
   - **Agree**: The comment identifies a real issue that should be addressed.
   - **Disagree**: The comment is incorrect or the current code is already correct.
   - **Partial**: The comment has merit but the suggested approach needs modification.

   Include 1-2 sentence reasoning for the assessment.

3. **Draft a reply**: Compose a proposed reply based on the assessment.

4. **Present for approval**: Present these options to the user:
   - **Approve**: Post the reply exactly as shown, with the block of Step 8
   - **Edit**: Let the user modify the reply, then post the edited version
   - **Skip**: Do not post a reply, leave the comment open for the next triage pass

5. **Update state**: After posting an approved or edited reply, update the state:
   ```bash
   "$TRIAGE_STATE" set "$PR_NUM" "$COMMENT_DB_ID" "<action>" "$REPLY_ID"
   ```
   For skipped comments, record action as `skipped` with the reply id `none`.

## Step 12b: Status Bot Cross-Reference

**Mandatory**: Steps 12b and 12c MUST execute after every triage pass, even when there are zero review threads. (Prepare mode, see Prepare Mode: 12b runs and writes into `triage-summary.md` instead of posting or printing; 12c is skipped.)

Use the `STATUS_BOT_DATA` and `CODECOV_DATA` collected in Step 3d. If no status bots were detected, skip to Step 12c.

**Do NOT re-fetch issue comments here.** The data was already fetched and parsed in Step 3d.

**Cross-reference Codecov data with bot review findings:**

For each file in the `CODECOV_DATA` per-file table, check if any bot review threads processed in Steps 6-11 reference the same file. This tells the developer whether coverage gaps overlap with issues bots already flagged.

```
For each codecov_file in codecov_files:
  overlaps = []
  For each bot_thread in processed_bot_threads:
    if bot_thread.path == codecov_file.path:
      overlaps.append(f"{bot_thread.summary} ({bot_thread.bot_author})")
  codecov_file.overlaps = overlaps
```

**Format the coverage section for the Step 13 summary:**

```
**Coverage** (from Codecov):
| File | Patch % | Missing | Overlaps with bot findings |
|------|---------|---------|---------------------------|
| path/to/file.go | 79.8% | 22 lines | wg race guard (copilot), retry loop (coderabbit) |
| path/to/other.go | 80.0% | 2 lines | - |

Project: 89.74% (was 90.12%, delta -0.38%)
```

If `CODECOV_DATA` is empty, omit the coverage section entirely. If the Codecov comment doesn't contain a per-file table (e.g., it's a simple "patch coverage: 100%"), fall back to a one-line summary: `Codecov: 100% patch coverage (ok)`.

## Step 12c: Coverage Remediation

(Prepare mode, see Prepare Mode: this step is skipped; coverage remediation never runs in bulk mode.)

After cross-referencing Codecov data (Step 12b), check whether coverage remediation is needed. This step is triggered by two conditions: a failing Codecov CI check, or patch coverage below the configured threshold.

**Read the remediation config:**

```bash
AUTO_REMEDIATE=$(resolve_config "triage.codecov.auto_remediate" "true")
PATCH_THRESHOLD=$(resolve_config "triage.codecov.patch_threshold" "80")
```

**Skip this step if**: `CODECOV_DATA` (from Step 3d) is empty, or `--no-coverage-fix` was passed as an argument, or `AUTO_REMEDIATE` is `false` (in which case, flag the gap in the Step 13 summary but do not attempt fixes).

**Trigger conditions** (either is sufficient):
1. A Codecov CI check is failing (check via `gh pr checks`), OR
2. Any file in `CODECOV_DATA` has patch coverage below `PATCH_THRESHOLD`

### 1. Detect Coverage CI Failure

```bash
CODECOV_FAILING=$(gh pr checks "$PR_NUM" 2>&1 | grep -iE 'codecov|coverage' | grep -iE 'fail|error' || true)
```

If `CODECOV_FAILING` is empty, coverage CI is not failing. Skip to Step 13.

### 2. Identify Files Needing Coverage

From the `CODECOV_DATA` parsed in Step 3d, select files that need coverage improvement. Prioritize by:

1. Files with the lowest patch coverage percentage
2. Files with the most missing lines
3. Files changed in this PR (from the git diff, not the entire project)

Build a work list of up to 5 files, starting from the worst coverage.

### 3. Write Tests for Uncovered Code

For each file in the work list:

1. Read the file and identify the uncovered lines/functions (from the Codecov missing lines data and the actual code).
2. Identify the project's test framework and test directory conventions by examining existing test files.
3. Write tests that exercise the uncovered code paths. Focus on:
   - Untested branches (if/else paths, error returns)
   - Untested functions that are called but not directly tested
   - Edge cases in newly added code
4. Place test files following the project's existing test conventions (e.g., `*_test.go` next to the source file for Go, `test_*.py` in `tests/` for Python).

**Constraints:**
- Only add tests for code changed in this PR (do not fix pre-existing coverage gaps)
- Tests must compile and pass locally before committing
- Do not modify source code to make it more testable (that changes behavior and is out of triage scope)
- Maximum 2 fix attempts per file. If tests cannot be made to pass, skip that file

### 4. Validate Tests Pass

Run the project's test command to verify the new tests pass:

```bash
# Auto-detect test command
if [ -f "Makefile" ] && grep -q '^test:' Makefile; then
  make test
elif [ -f "package.json" ]; then
  npm test
elif [ -f "go.mod" ]; then
  go test ./...
elif command -v pytest >/dev/null 2>&1; then
  pytest
elif [ -f "Cargo.toml" ]; then
  cargo test
fi
```

If tests fail, fix or remove the failing test (max 2 attempts). Do not push tests that break CI.

### 5. Commit and Push

If any test files were added:

```bash
git add -A
git commit -m "test: improve coverage for PR #$PR_NUM

Added tests to address Codecov coverage regression:
$(for f in $TEST_FILES; do echo "- $f"; done)

Assisted-By: 🤖 Claude Code"
git push
```

### 6. Report

Add a coverage remediation section to the Step 13 summary:

```
**Coverage remediation**:
- Files targeted: N
- Tests added: N files
- Tests skipped: N files (reason)
```

If all targeted files were successfully covered, note: "Coverage fixes pushed. Codecov will re-check on the next CI run."

## Step 13: Summary Output

**Mandatory**: This step MUST execute after every triage pass, even when all threads were already handled or all were resolved. This step surfaces patterns and tracks progress. Skipping it silently discards the feedback loop. (Prepare mode, see Prepare Mode: the summary is written to `triage-summary.md` instead of printed.)

At the end of the triage pass, report a summary. Author mode uses the format below. Reviewer mode instead reports counts for confirmed fixes, still-present findings, accepted explanations, deferred outcomes and unclear outcomes, plus the exact PR thread IDs and path/line for anything left open or awaiting a decision. Never count an unclear outcome as handled.

```
## Triage Summary for PR #<PR_NUM>

**Bot comments** (by author):
| Bot | Accepted | Rejected | Deferred | Skipped | Already Handled |
|-----|----------|----------|----------|---------|-----------------|
| copilot[bot] | N | N | N | N | N |
| devin-ai-integration[bot] | N | N | N | N | N |
| coderabbitai[bot] | N | N | N | N | N |

**Bot totals** (author role only):
- Accepted: N (fixes applied)
- Rejected: N
- Deferred: N (out of scope)
- Skipped: N (deleted files, conflicts, summary comments)
- Already handled: N

**Reviewer-owned cc-review threads** (reviewer role only):
- Confirmed fixes: N
- Still present: N (left open)
- Accepted explanations: N
- Deferred: N (left open)
- Unclear or awaiting a decision: N (left open; not marked handled)

List every reviewer thread left open or awaiting a decision by exact thread ID and path/line.

**Human comments** (author role only):
- Approved: N (replies posted)
- Edited: N (replies posted with edits)
- Skipped: N (left open)
- Pending: N (not yet reviewed)

**Coverage** (from Codecov, if detected):
| File | Patch % | Missing | Overlaps with bot findings |
|------|---------|---------|---------------------------|
| path/to/file.go | 79.8% | 22 lines | race guard (copilot), retry loop (coderabbit) |
| path/to/other.go | 100% | 0 lines | - |

Project: 89.74% (was 90.12%, delta -0.38%)

**Other status bots** (from Step 3d, if any detected):
| Bot | Status |
|-----|--------|
| dependabot[bot] | security update for lodash |

**Commit**: <SHA> (if fixes were applied)
**CodeRabbit**: reviewed | rate-limited (local fallback ran) | rate-limited (CLI not available) | not detected
**CI status**: passing | failing (<check-name>) | pending | not checked
**Open bot comments remaining**: N
```

When `Open bot comments remaining` is 0, this signals that a loop invocation can exit.

**Hard rule**: If `CODECOV_DATA` was collected in Step 3d (non-empty), the **Coverage** section MUST appear in the summary. Omitting the coverage table when data exists is a triage error. If the Codecov comment doesn't contain a per-file table, include at minimum a one-line summary (e.g., `Codecov: 100% patch coverage (ok)`). If any file's patch coverage is below the configured `PATCH_THRESHOLD`, append a warning line: `WARNING: N files below ${PATCH_THRESHOLD}% patch coverage threshold`.

## Step 14: Capture Deferred and Rejected Findings to Idea Inbox

**This step only runs when `--idea-inbox <path>` is passed.** Without the flag, skip this step entirely.

**Skip this step if**: no comments were deferred AND no comments were rejected, OR `--idea-inbox` was not provided.

**Procedure:**

1. **Collect candidate items**: Gather all deferred findings and all rejected findings from this pass into separate lists:

```
Deferred review findings (out of scope for PR #<PR_NUM>):

1. <Bot>: <file path> - <1-line summary of suggested improvement>
   Why deferred: <1 sentence>

Rejected review findings worth considering:

1. <Bot>: <file path> - <1-line summary of what the bot flagged>
   Why rejected: <1 sentence>
...
```

2. **Group by theme**: Group both deferred AND rejected items by the concern they address (e.g., "error handling consistency", "missing validation", "concurrency safety"). Items from both categories can land in the same theme. A theme triggers when it has **2 or more findings** regardless of verdict mix (deferred + rejected combined). Themes with only 1 finding are excluded. Each qualifying theme becomes one inbox candidate.

3. **Offer inbox capture**: Present the qualifying themes to the user:

   - header: "Capture to idea inbox?"
   - multiSelect: true
   - Each theme becomes an option with the theme name as label and "N findings (M deferred, K rejected) from Bot1, Bot2" as description
   - Include a "Skip all" option

4. **Write to idea inbox**: For each selected theme, append an entry to the path provided via `--idea-inbox`. Create the directory and file if they don't exist:

   ```bash
   mkdir -p "$(dirname "$IDEA_INBOX_PATH")"
   ```

   **If the file does not exist**, create it first:
   ```markdown
   # Idea Inbox

   Ideas captured from code reviews for future consideration.
   ```

   **For each selected theme**, append an entry at the end of the file:
   ```markdown

   ### <theme-slug>

   - **Source**: triage
   - **Date**: YYYY-MM-DD
   - **Reference**: <PR number or feature branch name>
   - **Summary**: <1-2 sentence description synthesizing the findings in this theme>

   > <relevant excerpt from the review findings that belong to this theme>
   ```

   Where `<theme-slug>` is the theme name in kebab-case (e.g., "error handling consistency" becomes `error-handling-consistency`).

   Report: `Captured N themes to $IDEA_INBOX_PATH`

## Step 15: High Volume Batching

For PRs with more than 100 review threads, process in batches of 50. After each batch:

1. Check GitHub API rate limit remaining via `gh api rate_limit`.
2. If rate limit is low (< 100 remaining), save progress to state and exit cleanly with a message indicating the rate limit pause.
3. Otherwise, continue to the next batch.

## Error Handling Summary

| Error | Behavior |
|-------|----------|
| `gh` not authenticated | Report error, exit immediately |
| No open PR for branch | Report "No open PR found", exit |
| API rate limit (403/429) | Save progress to state, exit cleanly |
| Fix application failure | Skip fix, reply noting failure, continue |
| Commit/push failure | Report error, keep changes, skip acceptance replies |
| Deleted file reference | Skip fix, reply noting file deleted, continue |
| Conflicting fixes in batch | Skip later fix, reply noting conflict, continue |
