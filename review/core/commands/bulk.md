---
name: bulk
description: Bulk review and bulk triage orchestrator. Executed by review.md and triage.md when --bulk or --resume is given; not a user-facing command.
---

# Bulk Review and Triage

This file is executed by the "Bulk Mode" hand-off of `commands/review.md` (`BULK_COMMAND=review`) or `commands/triage.md` (`BULK_COMMAND=triage`), with the user's original arguments. It runs one command over several PRs:

1. select the PRs (`bulk-select.sh`) and record a resumable run under `.cc-review/bulk/<run-id>/` (`bulk-state.sh`)
2. analyze each PR in turn in its own detached worktree (`pr-worktree.sh`), with every subagent writing its result to the PR's directory and returning one status line
3. show one decision table (deferred mode) or apply the fixed policy (unattended mode)
4. apply the decided actions, checking the PR head before every push or post
5. print and write a summary

**Context discipline (FR-010).** The coordinator (you) keeps only a short per-PR summary: status, counts, report path. Findings, reviewer output and triage details stay in files under the PR's directory and are read with `jq` for counts only. The single exception is the interactive "review findings" drill-down in the decision step. Never read a findings file, report or plan into your own context otherwise.

**Fresh context per PR.** Every judgment about a PR runs in a subagent dispatched for that PR alone: the review prep worker, the reviewer, merge, meta-review and report workers, or the triage worker. You never read a PR's code, diff, description, linked issues, threads or comments yourself, so nothing seen in one PR shapes the analysis of the next.

**The user's checkout is never touched.** Every PR is analyzed in `<run dir>/pr-<n>/wt`, a detached worktree. Nothing in this command checks out, stashes, resets or commits in `PROJECT_DIR` itself, and nothing writes outside `.cc-review/bulk/` in it. Handled triage threads are kept in the local record of the repository, exactly as single-PR triage does (FR-014a).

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

## Follow-up Review Continuity

For review runs, each PR follows review.md's Prior Review Context and Follow-up Continuity sections. Keep `history-input.json`, manual summary attribution, `history.json`, candidate/concern assessments and `continuity.json` under `$PR_DIR/scope/` through analysis, fix, apply and resume. Every reviewer, merge, critic, report and fix worker receives the absolute history path. History remains relevant in full fallback and `--full` and never substitutes for a completed baseline.

Decision tables and drill-down reports show linked existing material source conversations and pending questions separately from new findings. An empty new-findings list is not a no-issues result when existing material concerns or uncertainty remain. Do not propose the no-findings marker shortcut for those PRs; use the approved accurate follow-up progress/continuation policy. Continuation responses (a reply in the linked existing thread, or a linked PR conversation comment for a summary-only discussion) are drafted with the PR's thread actions by the drafting worker (`review.md` 7.5f), shown in the Approve pass preview and sent only in the Post pass after approval. Optional earlier suggestions are nonblocking and not mandatory bulk fixes.

Before each push/post/reply/resolution/PR comment or resumed publication, use review.md's fresh history/head comparison as well as the existing head and exact verification checks. Preserve analyzed artifacts for comparison. Changed conversations at the same head require refreshed assessment and approval for changed actions, or withholding them. Reuse only genuinely current decisions and retain existing action idempotency. Manual history supplies no new thread-resolution permission.

## Prerequisites

### Shell Blocks

All shell blocks work under bash and zsh. The harness may start a new shell for every block, so each block below begins with the same header line that sets the values you keep in your own context; replace the `{...}` placeholders with their current values (`{RUN_ID}` stays empty until the run exists):

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
```

Pass free text (titles, reasons) to `bulk-state.sh pr-set` through the environment and read it with `env.<NAME>`, never by pasting it into the jq expression: `REASON="$REASON" "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.reason=env.REASON'`.

### Core Directory and Project

The command shim resolved the core directory (the directory that contains `commands/bulk.md`). Resolve `CORE_DIR` and the invoking repository once:

```bash
if [ -n "${CC_REVIEW_CORE_DIR:-}" ] && [ -f "$CC_REVIEW_CORE_DIR/commands/bulk.md" ]; then
  CORE_DIR="$CC_REVIEW_CORE_DIR"
else
  echo "Error: cc-review core directory unknown; set CC_REVIEW_CORE_DIR to the core path the shim resolved" >&2; exit 1
fi
export CC_REVIEW_CORE_DIR="$CORE_DIR"
PROJECT_DIR="$(git rev-parse --show-toplevel 2>/dev/null)" || { echo "Error: bulk mode must run inside a git repository" >&2; exit 1; }
echo "CORE_DIR=$CORE_DIR"
echo "PROJECT_DIR=$PROJECT_DIR"
```

Keep `CORE_DIR` and `PROJECT_DIR` for the header line. `PROJECT_DIR` is the one name for the invoking repository in all bulk sections: configuration, review hints, project reviewers, triage state and the run directory all come from it (FR-011, FR-014a).

### Config Resolution

Configuration is resolved from `PROJECT_DIR` with the same layers and flags as `review.md` and applies to every PR. `CONFIG_FLAG` and `PROFILE_FLAG` come from the arguments: replace `{CONFIG_FLAG}` and `{PROFILE_FLAG}` below with their values (empty when not given), since a new shell does not know them. A block that needs a config value re-runs the init, which is cheap and gives the same result; once the run exists, such a block reads both values from the run's recorded options with the `opt` helper (see the Prepare and Post passes):

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID=""
S="$CC_REVIEW_CORE_DIR/scripts"; cd "$PROJECT_DIR" || exit 1
CONFIG_FLAG="{CONFIG_FLAG}"; PROFILE_FLAG="{PROFILE_FLAG}"
source "$S/resolve-config.sh"
resolve_config_init --config "${CONFIG_FLAG:--}" --profile "${PROFILE_FLAG:--}" || exit 1
resolve_config_validate_types || exit 1
echo "INTERACTIVE=$(resolve_config "interactive" "true")"
echo "MAX_FIX_ROUNDS=$(resolve_config "max_fix_rounds" "3")"
echo "MIN_CONFIDENCE=$(resolve_config "severity.min_confidence" "70")"
```

Show deprecation warnings from `resolve_config_init` to the user once.

## Inputs

Parse the user's arguments. Every value flag consumes the next argument as its value, so a value is never read as a flag or a reviewer name (`--search 'no-foo'` does not disable a reviewer called `foo`):

| Argument | Variable | Notes |
|---|---|---|
| (set by the hand-off) | `BULK_COMMAND` | `review` or `triage` |
| `--bulk` | `BULK_FLAG=true` | |
| `--all-open` | `ALL_OPEN_FLAG=true` | |
| `--search <query>` | `SEARCH_GIVEN=true`, `SEARCH_QUERY=<query>` | |
| `--prs <n,...>` | `PRS_FLAG=<list>` | explicit PR list from a hand-off (for example `inbox`); selector kind `explicit`; mutually exclusive with `--pr`, `--all-open`, `--search` |
| `--limit <n>` | `LIMIT_FLAG=<n>` | default 10 |
| `--unattended` | `UNATTENDED_FLAG=true` | |
| `--resume [<run-id>]` | `RESUME_FLAG=true`, `RESUME_ID` | the next argument is the run id only if it matches `^[0-9]{8}-[0-9]{6}-(review\|triage)(-[0-9]+)?$`; otherwise `RESUME_ID` stays empty and the argument is parsed normally |
| `--pr <n>` | `PR_FLAG=<n>` | always rejected |
| `--spec <path>`, `--output <path>` | `SPEC_FLAG`, `OUTPUT_FLAG` | rejected: `--spec` for bulk review and bulk triage (a spec belongs to one change), `--output` for bulk review |
| `--config <path>`, `--profile <name>` | `CONFIG_FLAG`, `PROFILE_FLAG` | apply to every PR |
| `--markers`, `--no-markers` | `MARKERS_FLAG=true`, `NO_MARKERS_FLAG=true` | posting mode flags for this run; both together are refused, and `--resume` refuses them (a resumed run keeps its recorded posting mode) |
| `--no-fix` | `NO_FIX=true` | review: "apply fixes" is not offered |
| `--full` | `FULL_REVIEW=true` | review only: also retain `--full` in `PER_PR_OPTIONS`/recorded options and pass it to selection; force full scope, keeping draft/scope exclusions |
| `--idea-inbox <path>` | `IDEA_INBOX_FLAG` | triage: offered once after the decision step (deferred only) |
| `--no-coverage-fix` | | triage: accepted, no effect (coverage remediation never runs in bulk) |
| every other argument | `PER_PR_OPTIONS` | review: reviewer selection (`--only`, `--no-<name>`, `--external`, `--no-external`), `--no-meta-review`, `--max-rounds`, `--hints`, `--sequential`, `--parallel`; applied to every PR exactly as the single-PR command reads them |

`PER_PR_OPTIONS` holds only the "every other argument" row. The run's recorded `options` are `RECORDED_OPTIONS` (see Selection): `PER_PR_OPTIONS` plus `--no-fix`, `--config`, `--profile` and `--idea-inbox` with their values, so a resumed run uses the same options.

**Mode.** `BULK_MODE=unattended` when `--unattended` is given or the config value `interactive` is `false`; otherwise `BULK_MODE=deferred`.

## Flag Validation

All of these stop before any PR is touched. The last column names where each check runs; some run twice (in the hand-off and again below), which changes nothing:

| Condition | Error | Checked in |
|---|---|---|
| bulk flags (`--all-open`, `--search`, `--limit`, `--unattended`) without `--bulk`/`--resume` | `Error: --<flag> requires --bulk` | the Bulk Mode hand-off of `review.md` and `triage.md` (this file only runs with `--bulk` or `--resume`) |
| `--bulk` with `--pr` | `Error: --bulk and --pr cannot be combined; --pr names a single PR` | the hand-off, and the block below |
| `--prs` with `--pr` | `Error: --prs and --pr cannot be combined` | the hand-off, and the block below |
| `--prs` with `--all-open` or `--search` | `Error: --prs cannot be combined with --all-open or --search` | the hand-off, and the block below |
| `--all-open` with `--search` | `Error: --all-open and --search are mutually exclusive` | below |
| `--all-open` on triage | `Error: --all-open is not supported by triage; bulk triage uses eligible author and reviewer PRs` | below |
| `--limit` not a positive integer | `Error: --limit must be a positive integer, got '<v>'` | below |
| `--search` with `repo:`, `org:`, `user:`, `is:closed`, `is:merged`, `state:` | `Error: --search may not contain '<qualifier>'; bulk mode always uses open PRs of the current repository` | `bulk-select.sh check-query`, called below |
| `--spec` (bulk review and bulk triage) or `--output` (bulk review) | `Error: --<flag> is not supported with --bulk` | the hand-off, and the block below |
| `--resume` with selector or per-PR flags while an unfinished run exists | `Error: --resume continues run <id> with its recorded options; remove <flags>` | Resume |
| `--resume --unattended` on a deferred run, or `--resume` without `--unattended` on an unattended run in a non-interactive context | `Error: run <id> was started in <mode> mode` | Resume |
| `--resume <id>` unknown | `Error: no unfinished <command> run '<id>'; unfinished runs: <ids or "none">` | `bulk-state.sh find-unfinished` |
| `--markers` together with `--no-markers` | `Error: use either --markers or --no-markers, not both.` | below |
| `--markers` or `--no-markers` with `--resume` while an unfinished run exists | `Error: a resumed run keeps its recorded posting mode; remove --markers.` (or `--no-markers`) | Resume |

For a new run (no `--resume`, or `--resume --unattended` with no unfinished run), validate the flags:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID=""
S="$CC_REVIEW_CORE_DIR/scripts"; cd "$PROJECT_DIR" || exit 1
bulk_fail() { echo "Error: $1" >&2; exit 1; }
if [ -n "${PRS_FLAG:-}" ]; then
  if [ -n "${PR_FLAG:-}" ]; then bulk_fail "--prs and --pr cannot be combined"; fi
  if [ "${ALL_OPEN_FLAG:-}" = true ] || [ "${SEARCH_GIVEN:-}" = true ]; then
    bulk_fail "--prs cannot be combined with --all-open or --search"
  fi
  case "$PRS_FLAG" in
    ''|*[!0-9,]*|,*|*,|*,,*) bulk_fail "--prs takes a comma-separated list of positive integers, got '$PRS_FLAG'" ;;
  esac
fi
if [ -n "${PR_FLAG:-}" ]; then
  bulk_fail "--bulk and --pr cannot be combined; --pr names a single PR"
fi
if [ "${ALL_OPEN_FLAG:-}" = true ] && [ "$BULK_COMMAND" = triage ]; then
  bulk_fail "--all-open is not supported by triage; bulk triage uses eligible author and reviewer PRs"
fi
if [ "${ALL_OPEN_FLAG:-}" = true ] && [ "${SEARCH_GIVEN:-}" = true ]; then
  bulk_fail "--all-open and --search are mutually exclusive"
fi
if [ -n "${LIMIT_FLAG:-}" ]; then
  case "$LIMIT_FLAG" in
    *[!0-9]*) bulk_fail "--limit must be a positive integer, got '$LIMIT_FLAG'" ;;
  esac
  [ "$LIMIT_FLAG" -gt 0 ] 2>/dev/null || bulk_fail "--limit must be a positive integer, got '$LIMIT_FLAG'"
fi
if [ -n "${SPEC_FLAG:-}" ]; then bulk_fail "--spec is not supported with --bulk"; fi
if [ "$BULK_COMMAND" = review ] && [ -n "${OUTPUT_FLAG:-}" ]; then
  bulk_fail "--output is not supported with --bulk"
fi
if [ "${MARKERS_FLAG:-}" = true ] && [ "${NO_MARKERS_FLAG:-}" = true ]; then
  bulk_fail "use either --markers or --no-markers, not both."
fi
if [ "${SEARCH_GIVEN:-}" = true ]; then
  "$S/bulk-select.sh" check-query "$SEARCH_QUERY" || exit 1
fi
echo "FLAGS OK"
```

## Platform and Authentication

Bulk mode needs a GitHub repository and an authenticated `gh`, like the single-PR commands. Stop with their errors before anything is selected:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID=""
S="$CC_REVIEW_CORE_DIR/scripts"; cd "$PROJECT_DIR" || exit 1
source "$S/platform.sh"
if [ "$(detect_platform 2>/dev/null)" != github ]; then
  echo "Error: Could not extract owner/repo from origin URL. Ensure the remote points to a GitHub repository." >&2; exit 1
fi
GH_USER=$(gh api user -q .login 2>/dev/null) || GH_USER=""
[ -n "$GH_USER" ] || { echo "Error: gh CLI not authenticated, run \`gh auth login\`" >&2; exit 1; }
OWNER=$(gh repo view --json owner -q .owner.login 2>/dev/null) || OWNER=""
REPO=$(gh repo view --json name -q .name 2>/dev/null) || REPO=""
[ -n "$OWNER" ] && [ -n "$REPO" ] || { echo "Error: Could not extract owner/repo from origin URL. Ensure the remote points to a GitHub repository." >&2; exit 1; }
echo "GH_USER=$GH_USER OWNER=$OWNER REPO=$REPO"
```

Keep `GH_USER`, `OWNER` and `REPO`.

## Kill-Switch (`BULK_MODE=unattended` only)

Before any collection, an unattended bulk run checks the per-repository kill-switch with the repository from the Prerequisites block, as one simple command:

~~~bash
# Substitute the absolute core path.
python3 -B '<core>/scripts/posting_mode.py' unattended-gate --repo "$OWNER/$REPO"
~~~

Exit 0 prints nothing: continue with the posting-mode resolution below, whose header stays this command's first output. Any other exit stops the run before anything is read, posted or changed: show its one `Error:` line and stop (a scheduled run's log then shows the refusal immediately).

A resumed run gates too, whatever flags this invocation gave: when the unfinished-run check below finds the run to continue and that run's recorded mode is unattended, run this same gate on its repository before resuming, so a kill-switch written after the run paused still stops it before anything posts.

## Posting Mode

Resolve the posting mode before any other text of this run is shown; its header line is this command's first output.

**New run** (this invocation creates the run: no `--resume`, or `--resume --unattended` with no unfinished run): run the resolver as one simple command with the repository from the Prerequisites block, the user's `--markers` or `--no-markers`, and `--config '<path>'` when the invocation gave one:

~~~bash
# Substitute the absolute core path; append --markers or --no-markers, and --config '<path>' when given.
python3 -B '<core>/scripts/posting_mode.py' resolve --repo "$OWNER/$REPO" --command bulk
~~~

It prints one JSON line with `mode`, `source`, `still_posts`, `warnings` and `header`. Print the resolver's `header` verbatim as the first line of output, before any other text, warning or question. Print each entry of `warnings` next, verbatim. A non-zero exit stops the run before anything is posted: show its one `Error:` line and stop.

Record the effective mode in `RECORDED_OPTIONS`: append `--markers` when the resolved mode is `markers`, otherwise `--no-markers`, so a resumed run reuses it.

**Resuming a run** (the unfinished-run check below found the run to continue, or the user chose **Resume it**): read the recorded posting mode from the run's `options` (`--markers` present: `markers`; `--no-markers`: `marker-free`; neither, a run from before posting modes: `markers`; `bulk-state.sh posting-mode <run-id>` prints it) and print the recorded header instead, before `Resuming run <id>.`:

~~~bash
# Substitute the absolute core path; <mode> is the recorded mode of the resumed run.
python3 -B '<core>/scripts/posting_mode.py' recorded --mode <mode> --repo "$OWNER/$REPO" --command bulk
~~~

Print its `header` verbatim as the first line of output, before any other text, warning or question. A non-zero exit stops the run before anything is posted.

The blocks below read the recorded mode with `bulk-state.sh posting-mode` and pass it on; pass it to every worker as `POSTING_MODE`. In marker mode a review ends with one hidden line that names the run and the reviewed range; in marker-free mode it has none. In both modes the local record on this machine keeps what was posted and what it covered. Thread replies and triage summaries carry no hidden line in either mode.

## Unfinished-Run Check

At most one unfinished run per command and repository exists at a time (FR-031). Look it up:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID=""
S="$CC_REVIEW_CORE_DIR/scripts"; cd "$PROJECT_DIR" || exit 1
"$S/bulk-state.sh" find-unfinished "$BULK_COMMAND" "${RESUME_ID:-}"
```

The output lists unfinished run ids, newest (most recently updated) first. With a `RESUME_ID`, it prints that id, or fails with `Error: no unfinished <command> run '<id>'; unfinished runs: ...`; show that error and stop.

**With `--resume`:**
- An unfinished run exists (the given id, or the newest one): print `Resuming run <id>.` and continue at [Resume](#resume).
- None exists and `BULK_MODE=unattended`: start a new run with the flags given (validate them as a new run above, selector flags allowed), so a scheduled `--bulk --resume --unattended` job always makes progress.
- None exists and `BULK_MODE=deferred`: print `No unfinished <command> run to resume.` and stop.

**Without `--resume`:**
- None exists: continue at Selection.
- One exists and `BULK_MODE=unattended`: stop with an error that fits the run's recorded mode (`jq -r .mode` on its `state.json`): for an unattended run `Error: unfinished bulk <command> run <id> exists; continue it with --bulk --resume --unattended`; for a deferred run `Error: unfinished deferred bulk <command> run <id> exists; resume it interactively with --bulk --resume, or abandon it` (a deferred run cannot be resumed unattended).
- One exists and `BULK_MODE=deferred`: ask the user, in plain words, naming the run id, its age and how many PRs it has left:
  - **Resume it**: continue at [Resume](#resume) with that id. The run keeps its recorded options; say so when the user passed other flags.
  - **Abandon it and start a new run**: `"$S/bulk-state.sh" abandon <id>` marks it abandoned (its state stays on disk), removes the worktrees it kept and lists them under "Removed worktrees" in its `summary.md`; tell the user how many were removed (`OK removed=<n>`), then continue at Selection.
  - **Cancel**: stop without changes.

## Selection

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID=""
S="$CC_REVIEW_CORE_DIR/scripts"; cd "$PROJECT_DIR" || exit 1
SELECT_ARGS=(--user "$GH_USER" --limit "${LIMIT_FLAG:-10}")
[ "${FULL_REVIEW:-false}" = true ] && SELECT_ARGS+=(--full)
if [ "${ALL_OPEN_FLAG:-}" = true ]; then SELECT_ARGS+=(--all-open); fi
if [ "${SEARCH_GIVEN:-}" = true ]; then SELECT_ARGS+=(--search "$SEARCH_QUERY"); fi
if [ -n "${PRS_FLAG:-}" ]; then SELECT_ARGS+=(--prs "$PRS_FLAG"); fi
# The selection is kept inside the ignored state root until the run exists (FR-033)
mkdir -p "$PROJECT_DIR/.cc-review/bulk"
[ -f "$PROJECT_DIR/.cc-review/bulk/.gitignore" ] || printf '*\n' > "$PROJECT_DIR/.cc-review/bulk/.gitignore"
SELECTION_FILE="$PROJECT_DIR/.cc-review/bulk/.selection-$BULK_COMMAND.json"
"$S/bulk-select.sh" "$BULK_COMMAND" "${SELECT_ARGS[@]}" > "$SELECTION_FILE"; RC=$?
if [ "$RC" -ne 0 ]; then
  rm -f "$SELECTION_FILE"
  [ "$RC" -eq 75 ] && echo "Error: GitHub rate limit reached before any PR was selected; try again later." >&2
  exit 1
fi
jq -r '"SELECTED=\(.selected | length)", "EXCLUDED=\(.excluded | length)",
  "COVERAGE_WARNINGS=\((.warnings // []) | length)",
  ((.warnings // [])[] | "Warning: " + .),
  (.excluded | group_by(.reason) | map("  \(.[0].reason): \(length)") | .[])' "$SELECTION_FILE"
```

The shared assessor selects review and triage independently. Review retains requested/earlier cc-review marker discovery, broad/search modes and reviewed-at-head ownership policy; a changed head alone is an uncertain possible follow-up unless reliable unchanged-contribution evidence rules it out. Triage selects unresolved feedback on the user's own PRs as `author` and fresh owned cc-review thread/code activity on other authors' PRs as `reviewer`, narrowed by the same `--search`. Triage includes drafts; ordinary review excludes drafts unless the search explicitly opts in. Preserve role, reason, evidence, uncertainty and coverage from selection through state and the decision table.

Always translate the selection's warnings for the user, identifying affected PRs and collection bounds. If `SELECTED` is 0 with coverage warnings or incomplete assessments, say that no executable action was established in the inspected scope and explain the missing evidence; never describe that as a verified empty queue. Otherwise print `No PRs matched` with the selector used (`default`, `all-open`, the search query, or the explicit `--prs` list) and exclusion counts by reason. Remove `$SELECTION_FILE` and stop without creating a run directory.

Otherwise create the run:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID=""
S="$CC_REVIEW_CORE_DIR/scripts"; cd "$PROJECT_DIR" || exit 1
SELECTION_FILE="$PROJECT_DIR/.cc-review/bulk/.selection-$BULK_COMMAND.json"
KIND=default
if [ "${ALL_OPEN_FLAG:-}" = true ]; then KIND=all-open; fi
if [ "${SEARCH_GIVEN:-}" = true ]; then KIND=search; fi
if [ -n "${PRS_FLAG:-}" ]; then KIND=explicit; fi
SELECTOR=$(jq -nc --arg k "$KIND" --arg q "${SEARCH_QUERY:-}" --arg prs "${PRS_FLAG:-}" --argjson l "${LIMIT_FLAG:-10}" \
  '{kind: $k, query: (if $q == "" then null else $q end),
    prs: (if $prs == "" then null else ($prs | split(",") | map(select(length > 0) | tonumber)) end),
    limit: $l}')
OPTIONS=$(printf '%s\n' ${RECORDED_OPTIONS[@]+"${RECORDED_OPTIONS[@]}"} | jq -Rnc '[inputs | select(length > 0)]')
RUN_ID=$("$S/bulk-state.sh" init "$BULK_COMMAND" "$BULK_MODE" "$SELECTOR" "$OPTIONS" "$OWNER" "$REPO" "$GH_USER") || exit 1
"$S/bulk-state.sh" set-prs "$RUN_ID" "$(jq -c .selected "$SELECTION_FILE")" "$(jq -c .excluded "$SELECTION_FILE")" >/dev/null || exit 1
rm -f "$SELECTION_FILE"
echo "RUN_ID=$RUN_ID"
echo "STATE=$PROJECT_DIR/.cc-review/bulk/$RUN_ID/state.md"
```

Before the block, set `RECORDED_OPTIONS` as a shell array (empty when there is nothing to record): every element of `PER_PR_OPTIONS`, then `--no-fix` when `NO_FIX=true`, `--config <value>`, `--profile <value>` and `--idea-inbox <value>` when given, each value as its own element (for example `RECORDED_OPTIONS=(--only security --no-fix --config ./ci.yml)`), and the posting mode flag chosen in [Posting Mode](#posting-mode) (`--markers` or `--no-markers` matching the resolved mode). Every later step reads these four flags and the posting mode from the recorded `options` (the "apply fixes" keep rule, the fix-round config, Resume), so leaving one out changes the run. Keep `RUN_ID`. Tell the user in one line how many PRs were selected and excluded, the run id, and that `state.md` shows progress at any time.

## Analysis Loop

Process the PRs whose status is `pending`, one at a time, in state order (FR-016). In deferred mode nothing in this loop asks the user anything (FR-017); in unattended mode nothing does either. List them with:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
"$S/bulk-state.sh" set-status "$RUN_ID" analyzing >/dev/null
jq -r '.prs[] | select(.status == "pending") | "\(.number)\t\(.title)"' "$RUN_DIR/state.json"
```

For each PR `N`, print one progress line (`PR 2/5 #123 <title>: analyzing...`), then:

**1. Check out.** Read the current head, create the worktree, and flag local commits that are not on the remote (the user's local branch of the PR is ahead of it):

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"
PR_DIR="$RUN_DIR/pr-$N"
mkdir -p "$PR_DIR"
# A new analysis starts from an empty PR directory: files of an earlier analysis
# (curated accepted.json, meta verdicts, findings, plans) belong to another head.
# The worktree is replaced by pr-worktree.sh add below.
find "$PR_DIR" -mindepth 1 -maxdepth 1 ! -name wt -exec rm -rf {} +
"$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.status="analyzing"' '.reason=null' >/dev/null
HEAD_SHA=$("$S/pr-worktree.sh" head "$N" 2>"$PR_DIR/checkout.err"); RC=$?
if [ "$RC" -eq 0 ]; then
  BASE=$("$S/bulk-state.sh" pr-get "$RUN_ID" "$N" .base_ref)
  # Prints the worktree path, then the base ref on the base repository's remote
  CHECKOUT=$("$S/pr-worktree.sh" add "$N" "$HEAD_SHA" "$PR_DIR/wt" "$BASE" 2>"$PR_DIR/checkout.err"); RC=$?
  WT=$(printf '%s\n' "$CHECKOUT" | sed -n 1p); BASE_REF=$(printf '%s\n' "$CHECKOUT" | sed -n 2p)
fi
case "$RC" in
  0)
    HEAD_SHA="$HEAD_SHA" WT="$WT" "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" \
      '.analyzed_head=env.HEAD_SHA' '.expected_head=env.HEAD_SHA' '.worktree=env.WT' >/dev/null
    HEAD_REF=$("$S/bulk-state.sh" pr-get "$RUN_ID" "$N" .head_ref)
    # For a fork PR, only a local branch tracking the fork is the PR's branch
    HEAD_URL=$("$S/bulk-state.sh" pr-get "$RUN_ID" "$N" 'if .is_cross_repo then (.head_repo_url // "-") else "" end')
    if [ -n "$HEAD_URL" ]; then
      AHEAD=$("$S/pr-worktree.sh" local-ahead "$HEAD_REF" "$HEAD_SHA" "$HEAD_URL" 2>/dev/null || echo 0)
    else
      AHEAD=$("$S/pr-worktree.sh" local-ahead "$HEAD_REF" "$HEAD_SHA" 2>/dev/null || echo 0)
    fi
    if [ "${AHEAD:-0}" -gt 0 ]; then
      "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.flags=((.flags + ["local-unpushed"]) | unique)' >/dev/null
    fi
    echo "CHECKOUT ok wt=$WT head=$HEAD_SHA base=$BASE_REF" ;;
  75)
    echo "CHECKOUT rate-limited" ;;
  *)
    REASON="checkout failed: $(tail -n 1 "$PR_DIR/checkout.err")" \
      "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.status="failed"' '.reason=env.REASON' >/dev/null
    echo "CHECKOUT failed" ;;
esac
```

- `CHECKOUT failed`: the PR is `failed` with the reason (branch deleted, fork not reachable, ...); go to the next PR (FR-015).
- `CHECKOUT rate-limited`: see Rate Limits below.
- `CHECKOUT ok`: continue with the analysis.

**2. Analyze.** Run the command's analysis worker: [Review Analysis](#review-analysis) for `review`, [Triage Analysis](#triage-analysis) for `triage`. It sets the PR to `analyzed` (with counts, report path and proposed action) or `failed` (with a reason).

**Any early stop inside the per-PR pipeline marks only that PR as failed.** Every place where the single-PR command would stop (`exit 1`, "stop", "report and stop"), a worker that fails or returns no parseable `STATUS` line, a missing output file: set the PR to `failed` with the reason and continue with the next PR. Never end the bulk run because one PR failed. A failed PR keeps its worktree for inspection (FR-012).

**3. Worktree.** The record block of the command's analysis section applies its keep rule and removes the worktree when the PR does not need it until the decision (FR-012); nothing else is done here.

**4. Progress.** Print one line with the outcome (`PR 2/5 #123: 0 critical, 2 important, 4 minor, 1 notable` or `PR 2/5 #123: failed (<reason>)`). `state.md` is re-rendered by every state change.

### Rate Limits

A script exit code 75 (`Error: RATE_LIMITED`) or a worker's `STATUS failed reason=rate-limited` means the hosting service is rate limiting every remaining PR, so failing them one by one would be wrong. Pause the run, stop the loop, and go to Summary. What happens to the current PR depends on the phase.

**During analysis** (checkout or an analysis worker): the analysis is incomplete, so put the PR back to `pending` and remove its worktree; a resume analyzes it again:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"
"$S/pr-worktree.sh" remove "$RUN_DIR/pr-$N/wt"
"$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.status="pending"' '.worktree=null' >/dev/null
"$S/bulk-state.sh" set-status "$RUN_ID" paused >/dev/null
```

**During apply** (head check, push, post, marker, triage apply, or the pre-decision refresh): only pause the run. The PR keeps its status (`analyzed`, `applying` or `partially-applied`), its decision, its recorded actions and its worktree, so a resume applies what is left:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; cd "$PROJECT_DIR" || exit 1
"$S/bulk-state.sh" set-status "$RUN_ID" paused >/dev/null
```

The summary then tells the user: "GitHub rate limit reached; the run is paused. Continue later with `--bulk --resume` (scheduled jobs: `--bulk --resume --unattended`)." A rate limit by an external reviewer tool (a command reviewer over its usage limit) is not this case: it fails only that reviewer, as in single-PR review.

### Review Analysis

For a PR with `CHECKOUT ok`, run `commands/review.md` in worker mode: read its section "Worker Mode (bulk)" once per run and follow it for every PR. Read only that section; the steps it hands to the prep worker are read by the prep worker.

Before dispatch, write the PR's selection assessment to its directory, for the prep worker's `RENEWED_REQUEST`:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"; PR_DIR="$RUN_DIR/pr-$N"
"$S/bulk-state.sh" pr-get "$RUN_ID" "$N" '.assessment // {}' > "$PR_DIR/action-assessment.json"
echo "RENEWED_REQUEST_FILE=$PR_DIR/action-assessment.json"
```

**1. Worker inputs.** Set them for this PR (keep them in your context; every dispatch passes them on):

| Variable | Value |
|---|---|
| `WORKER_MODE` | `true` |
| `REVIEW_ROOT` | the worktree path from `CHECKOUT ok` |
| `PR_NUMBER` | `N` |
| `PR_DIR` | `$RUN_DIR/pr-$N` |
| `EXPECTED_HEAD` | the analyzed head from `CHECKOUT ok` |
| `BASE_REF` | the `base=` value from `CHECKOUT ok` (`origin/<base_ref>`, or the base repository's remote in a fork checkout) |
| `RUN_MARKER` | `$RUN_ID/pr-$N` |
| `MIN_CONFIDENCE` | from Config Resolution |
| `UNTRUSTED_CHECKOUT` | `true` when the PR comes from a fork (`"$S/bulk-state.sh" pr-get "$RUN_ID" "$N" '.is_cross_repo // false'`), otherwise `false`: command reviewers then run only with `allow_untrusted_checkout.<name>: true` (`review.md` Step 2, Untrusted Checkout) |
| `RENEWED_REQUEST_FILE` | `$PR_DIR/action-assessment.json` from the block above |
| per-PR options | the run's recorded `options` (`jq -r '.options[]' "$RUN_DIR/state.json"`), passed to the prep worker, which parses them exactly as `review.md` parses its arguments |

**2. Pipeline.** In this order, as `review.md` "Worker Mode (bulk)" describes:
1. (a) the prep worker subagent, fresh for this PR: Steps 1 to 3 (changed files from the worktree, discovery, enablement, selection and detection, goals, scope, prior review history, prior finding verification, command reviewers inside the worktree with their output kept in `$PR_DIR/commands/`), writing `$PR_DIR/reviewers.json`, one prompt file per prompt reviewer and `$PR_DIR/dispatch.json`, and returning `STATUS ok dispatch=<n> ...`
2. (b) the prompt reviewer workers, one per `dispatch.json` entry, each told only to read and follow its prompt file, writing `$PR_DIR/findings/<name>.json` and returning `STATUS ok findings=<n>`
3. (c) the merge worker (`$PR_DIR/merged.json`)
4. (d) the Skeptic and Calibrator workers, when the Step 4b gate passes on the merged count
5. (e) the report worker (`$PR_DIR/findings.json`, `$PR_DIR/review-findings.md`)

Failure handling (`review.md` Worker Mode):
- A reviewer worker without a parseable `STATUS` line, or whose findings file is missing or not a JSON array, is marked `failed` in `reviewers.json`; the PR continues with the other reviewers.
- A prep, merge or report worker that fails (for the prep worker, including an early stop in Steps 1 to 3), returns no `STATUS` line or leaves its output file missing, fails the PR: set `failed` with a reason naming the step (`REASON="prep worker failed: <detail>"`, `REASON="merge worker failed: <detail>"`), keep the worktree, and go to the next PR.
- `STATUS failed reason=rate-limited` from any worker: see Rate Limits.

**Scope and verification.** The shared pipeline writes `$PR_DIR/scope/{scope.json,review.diff,targets.json,verification.json,reviewer-results.json,completion-input.json,completion.json}`. Explain mode, personal baseline, actual tool scope and incomplete coverage in the report and decision table. A failed required reviewer or incomplete verification is never a completed baseline. Keep usable partial results and name their limitations.

**3. Record the result.** Counts come from `findings.json` with `jq`; do not read the findings themselves. The proposed action is findings -> `post`, no findings -> `marker`, except proven unchanged contribution without a renewed request -> `skip`. A renewed request proposes an approved verification/unchanged summary; it never turns into an automatic full review. List proposed owned-thread replies/resolutions alongside the review action before approval. Handle them through review Step 7.5e–f, retaining triage eligibility until actually handled. Recheck exact target conversations and refresh completion immediately before any post/marker. Marker approval covers only the stated actions.

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"
PR_DIR="$RUN_DIR/pr-$N"
if ! jq -e 'type == "array"' "$PR_DIR/findings.json" >/dev/null 2>&1 || [ ! -s "$PR_DIR/review-findings.md" ]; then
  REASON="report worker failed: findings.json or review-findings.md missing" \
    "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.status="failed"' '.reason=env.REASON' >/dev/null
  echo "ANALYSIS failed"; exit 0
fi
COUNTS=$(jq -c '{critical: map(select(.severity == "Critical")) | length,
  important: map(select(.severity == "Important")) | length,
  minor: map(select(.severity == "Minor")) | length,
  notable: map(select(.severity == "Notable")) | length}' "$PR_DIR/findings.json")
PROPOSED=marker
[ "$(jq 'length' "$PR_DIR/findings.json")" -gt 0 ] && PROPOSED=post
if [ -s "$PR_DIR/scope/scope.json" ] && jq -e \
  '.mode == "unchanged" and .acknowledgment_required == false' "$PR_DIR/scope/scope.json" >/dev/null; then
  PROPOSED=skip
fi
# Fixable findings: a concrete suggested fix, or a gate finding (Critical,
# Important), as single-PR review offers "Apply the important fixes" for those
FIXABLE=$(jq '[.[] | select((((.fix // "") | test("\\S")) or .severity == "Critical" or .severity == "Important")
  and .resolution != "fixed")] | length' "$PR_DIR/findings.json")
COUNTS="$COUNTS" PROPOSED="$PROPOSED" FIXABLE="$FIXABLE" "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" \
  '.status="analyzed"' '.counts=(env.COUNTS | fromjson)' '.fixable=(env.FIXABLE | tonumber)' \
  '.report="pr-\(.number)/review-findings.md"' '.proposed=env.PROPOSED' >/dev/null
# The worktree stays only when "apply fixes" can be offered for this PR (FR-012, FR-019)
KEEP=$(jq -r --argjson n "$N" '. as $run | .prs[] | select(.number == $n)
  | .authored_by_user and ((.flags | index("local-unpushed")) | not)
    and (($run.options | index("--no-fix")) | not) and ((.fixable // 0) > 0)' "$RUN_DIR/state.json")
if [ "$KEEP" != true ]; then
  "$S/pr-worktree.sh" remove "$PR_DIR/wt" && "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.worktree=null' >/dev/null
fi
echo "ANALYSIS ok counts=$COUNTS fixable=$FIXABLE proposed=$PROPOSED keep_worktree=$KEEP"
```

`fixable` counts the findings that have a concrete suggested fix (a non-empty `fix`) or are Critical or Important (prompt reviewers report no `fix` text, so gate findings count on their own, as for the single-PR "Apply the important fixes"); "apply fixes" is offered only when it is above 0. `authored_by_user` comes from selection (the PR author equals the authenticated user). `local-unpushed` was flagged at checkout: the user's local branch of this PR has commits that are not on the remote, so only posting is offered for it (fixes pushed from the worktree would bypass those commits).

### Triage Analysis

Before dispatch, read the trusted selection role and write its bounded assessment to the PR directory:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"; PR_DIR="$RUN_DIR/pr-$N"
GH_HOST=$(gh repo view --json url -q '.url | sub("^https?://"; "") | split("/")[0]') || exit 1
PR_OWNER=$(jq -r '.repo.owner' "$RUN_DIR/state.json")
PR_REPO=$(jq -r '.repo.name' "$RUN_DIR/state.json")
GH_USER=$(jq -r '.gh_user' "$RUN_DIR/state.json")
TRIAGE_ROLE=$("$S/bulk-state.sh" pr-get "$RUN_ID" "$N" '.triage_role // ""')
case "$TRIAGE_ROLE" in
  author|reviewer) ;;
  *) REASON="triage role unavailable; reselect this PR" "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.status="failed"' '.reason=env.REASON' >/dev/null
     echo "TRIAGE_ROLE failed"; exit 0 ;;
esac
PR_ASSESSMENT="$PR_DIR/action-assessment.json"
"$S/bulk-state.sh" pr-get "$RUN_ID" "$N" '.assessment // {}' > "$PR_ASSESSMENT"
echo "TRIAGE_ROLE=$TRIAGE_ROLE PR_ASSESSMENT=$PR_ASSESSMENT"
```

On `TRIAGE_ROLE failed`, move to the next PR without dispatching a worker. Legacy seeds infer author only when their author equals the authenticated user; a foreign legacy seed never grants mutation authority.

For a PR with `CHECKOUT ok`, dispatch **one triage worker** subagent (triage dispatches no subagents of its own, so this is the only level). Give it the absolute path of `commands/triage.md` and these inputs, and tell it to execute that file in its "Prepare Mode (`TRIAGE_MODE=prepare`)" section:

| Input | Value |
|---|---|
| `TRIAGE_MODE` | `prepare` |
| `TRIAGE_ROLE` | the trusted role from state: `author` or `reviewer` |
| `GH_HOST` | hostname parsed from the invoking repository URL |
| `PR_OWNER`, `PR_REPO` | base repository identity from the run state (`.repo.owner`, `.repo.name`) |
| `GH_USER` | authenticated user from the run state (`.gh_user`) |
| `PR_ASSESSMENT` | the absolute path to `action-assessment.json`; worker reads shared reasons, evidence and coverage from it |
| `--pr` | `N` |
| `TRIAGE_ROOT` | the worktree path from `CHECKOUT ok` |
| `TRIAGE_PLAN` | `$PR_DIR/triage-plan.json` |
| `TRIAGE_STATE_FILE` | `$PROJECT_DIR/.cc-review/.triage-state.json` (where earlier versions kept the triage state; read once) |
| `PROJECT_DIR`, `CORE_DIR` | as in your header line |
| `--config`, `--profile` | from the run's recorded options, when present |

The prompt ends with the return contract: "Your final reply is exactly one line: `STATUS ok valid=<n> rejected=<n> deferred=<n> human=<n> commit=<sha or none>`, `STATUS failed reason=rate-limited`, or `STATUS failed reason=<short reason>`. Do not push, post, resolve or ask anything."

Map the reply:
- `STATUS failed reason=rate-limited`: see Rate Limits.
- `STATUS ok ...`: record the result with the block below (it checks the plan file itself).
- anything else (another failure, no parseable `STATUS` line): set the PR `failed` with `REASON="triage worker failed: <reason>"`, keep the worktree, and go to the next PR.

Counts come from the plan with `jq`, never by reading it. The proposed action follows FR-021: anything prepared (a commit, replies, resolutions, human comments to answer) gives `apply`; an empty plan gives `skip`:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"
PR_DIR="$RUN_DIR/pr-$N"
PLAN="$PR_DIR/triage-plan.json"
if ! jq -e 'type == "object" and (.replies | type) == "array" and (.human | type) == "array"' "$PLAN" >/dev/null 2>&1; then
  REASON="triage worker failed: triage-plan.json missing or invalid" \
    "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.status="failed"' '.reason=env.REASON' >/dev/null
  echo "ANALYSIS failed"; exit 0
fi
TRIAGE_ROLE=$(jq -r '.triage_role // "author"' "$PLAN")
if [ "$TRIAGE_ROLE" = reviewer ]; then
  COUNTS=$(jq -c '{bot_valid: ([.cc_review_threads[]? | select(.outcome.status == "confirmed-fixed" or .outcome.status == "accepted-explanation")] | length),
    bot_rejected: ([.cc_review_threads[]? | select(.outcome.status == "still-present")] | length),
    deferred: ([.cc_review_threads[]? | select(.outcome.completed != true or .outcome.status == "deferred" or .outcome.status == "unclear")] | length),
    human: 0}' "$PLAN")
else
  COUNTS=$(jq -c '{bot_valid: ([.replies[] | select(.action == "accepted")] | length),
    bot_rejected: ([.replies[] | select(.action == "rejected")] | length),
    deferred: ([.replies[] | select(.action == "deferred")] | length),
    human: (.human | length)}' "$PLAN")
fi
PROPOSED=$(jq -r 'if .prepared_commit != null or (.replies | length) > 0 or ((.cc_review_threads // []) | length) > 0
  or ((.stale_resolutions // []) | length) > 0 or (.human | length) > 0 then "apply" else "skip" end' "$PLAN")
PREPARED=$(jq -r '.prepared_commit // ""' "$PLAN")
# The summary is recorded only when the worker wrote it, so the resume check
# for an intact analysis means something
REPORT=""
if [ -s "$PR_DIR/triage-summary.md" ]; then REPORT="pr-$N/triage-summary.md"; fi
EXECUTION=$(jq -c '{resolutions:([.cc_review_threads[]? | select(.resolve == true)] | length),
  summary_threads:((.resolution_summary.activity_keys // []) | length),
  summaries:(if .resolution_summary == null then 0 else 1 end)}' "$PLAN")
COUNTS="$COUNTS" PROPOSED="$PROPOSED" REPORT="$REPORT" EXECUTION="$EXECUTION" "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" \
  '.status="analyzed"' '.counts=(env.COUNTS | fromjson)' '.triage_execution=(env.EXECUTION | fromjson)' '.report=(if env.REPORT == "" then null else env.REPORT end)' '.proposed=env.PROPOSED' >/dev/null
# The worktree holds the prepared commit until the PR is decided and pushed (FR-012)
if [ -z "$PREPARED" ]; then
  "$S/pr-worktree.sh" remove "$PR_DIR/wt" && "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.worktree=null' >/dev/null
fi
echo "ANALYSIS ok counts=$COUNTS proposed=$PROPOSED commit=${PREPARED:-none}"
```

Worktree keep rule: the worktree stays while the PR has a `prepared_commit` and is undecided or `partially-applied`; it is removed after analysis when nothing was committed, and after apply once the PR is `actioned`, `skipped`, `stale` or `cannot-push`.

Two flags limit what apply can do; both are shown in the decision table:
- `local-unpushed` (set at checkout through `pr-worktree.sh local-ahead`): the user's local branch of this PR has commits that are not on the remote. Apply then posts only the replies that do not depend on the prepared fixes (rejections, deferrals, human replies, cc-review thread replies); the prepared commit is not pushed and acceptance replies are skipped.
- `cross-repo`: the PR comes from a fork. The push may be refused; `bulk-apply.sh triage` then answers `DENIED`, keeps the fixes unpushed, posts only the replies that do not depend on them (as for `local-unpushed`), and the PR becomes `cannot-push`.

## Pre-Decision Refresh

Before the decision table, re-read every PR that is still `analyzed` or `failed` with the head check of `bulk-apply.sh head` (the same check as before every push and post, see [Apply](#apply)): a PR closed or merged in the meantime becomes `closed` (no action is offered). An analyzed PR whose head moved no longer matches its analysis (FR-030): `bulk-state.sh reanalyze` puts it back to `pending` for one more analysis in this run (`REANALYZE`), or, when it was already analyzed again once (its `reanalyses` count in the state), marks it `stale` (`STALE`):

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
for N in $(jq -r '.prs[] | select(.status == "analyzed" or .status == "failed") | .number' "$RUN_DIR/state.json"); do
  OUT=$("$S/bulk-apply.sh" head "$RUN_ID" "$N" 2>"$RUN_DIR/refresh.err"); RC=$?
  if [ "$RC" -eq 75 ]; then echo "RATE_LIMITED"; break; fi
  if [ "$RC" -ne 0 ]; then echo "#$N: could not refresh ($(tail -n 1 "$RUN_DIR/refresh.err"))"; continue; fi
  STATUS=$("$S/bulk-state.sh" pr-get "$RUN_ID" "$N" .status)
  case "$OUT" in
    "CLOSED "*)
      REASON="PR is ${OUT#CLOSED }" "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.status="closed"' '.reason=env.REASON' '.proposed=null' >/dev/null
      "$S/pr-worktree.sh" remove "$RUN_DIR/pr-$N/wt" && "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.worktree=null' >/dev/null
      echo "#$N: closed" ;;
    "MOVED "*)
      if [ "$STATUS" = analyzed ]; then
        "$S/pr-worktree.sh" remove "$RUN_DIR/pr-$N/wt"
        echo "#$N: $("$S/bulk-state.sh" reanalyze "$RUN_ID" "$N")"
      fi ;;
  esac
done
```

- `RATE_LIMITED` pauses the run as in Rate Limits (no PR is put back; analyzed PRs keep their results).
- A `REANALYZE` line: run the [Analysis Loop](#analysis-loop) again (it takes only the `pending` PRs), then this refresh again, and only then go on to the decision table. A PR whose head moves again before the decision is then `stale` ("stale, re-run needed"), with no action offered.

## Decision Step

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
"$S/bulk-state.sh" set-status "$RUN_ID" deciding >/dev/null
jq -c '.prs[] | {number, title, author, triage_role, assessment, status, reason, counts, report, proposed, decision, flags, authored_by_user}' "$RUN_DIR/state.json"
```

Only PRs with status `analyzed` and no recorded `decision` are decided; `failed`, `closed`, `stale` and finished PRs appear in the table with their status and no action.

**Unattended mode**: no table and no question; apply the [Unattended Policy](#unattended-policy) and record its decisions, then continue at Apply.

**Deferred mode.** The whole decision is one step (SC-001):

1. Print the full table as text, one row per PR in the run, including the triage role and shared selection reason, the command's columns (see its Decision and Apply section), and the per-PR report path, so the user can read full findings before deciding.
2. Ask one question with these choices:
   - **Apply proposed actions**: every undecided analyzed PR gets its `proposed` action.
   - **Change actions per PR**: ask per PR, in batches of up to 4 PRs per prompt, offering exactly that PR's allowed actions (see the command's section). PRs the user does not change keep their proposed action.
   - **Skip all**: every undecided analyzed PR gets `skip`.
   - **Stop (resume later)**: record nothing, leave the run in `deciding`, print the summary and how to continue (`--bulk --resume`), and stop.
3. Follow-up questions that a choice needs (the "review findings" drill-down, triage human comments, edits) belong to this same step.

For review runs, the drafted reviews are not shown here: the Approve pass of apply ([Review Decision and Apply](#review-decision-and-apply)) shows every draft in full after all drafts exist, and has its own **Stop (resume later)**: the PRs answered before the stop keep their recorded approvals or skips, and a resume asks only for the unanswered previews and for drafts that changed since their approval.

For triage runs, the same holds: the decision here chooses Apply or Skip per PR, and the [triage Approve Pass](#triage-approve-pass) then shows every commit and text each applied PR would push or post, in full, before anything happens. A per-PR question in this step therefore never says "shown above" about replies or comments.

Record each decision as soon as it is made, so an interrupted decision step loses nothing (the value is a JSON array, for example `["post"]`, `["fix","post"]`):

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"
DECISION='["post"]' "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.decision=(env.DECISION | fromjson)'
```

### Unattended Policy

`BULK_MODE=unattended` (`--unattended`, or config `interactive: false`) runs the whole run without a single prompt (FR-022). **No step of `review.md`, `triage.md` or this file may ask the user anything when `BULK_MODE=unattended`**: wherever a step would ask (an unfinished-run choice, the decision table, a per-finding drill-down, a human comment, the idea-inbox capture, a next-step menu), the default below applies instead.

The policy, per undecided analyzed PR:

| Command | PR | Decision | What happens |
|---|---|---|---|
| review | with findings | `["post"]` | the drafting worker drafts all new findings with `REVIEW_EVENT_OVERRIDE=COMMENT`: a non-blocking comment review, never a request for changes (FR-023); a draft with a clean check is posted without a question, one that still fails the check is `withheld` |
| review | without findings | `["marker"]` | the no-findings marker (`bulk-apply.sh marker`) |
| review | any | never `fix` | unattended mode changes no code on any PR branch |
| triage | with a prepared plan (`proposed` is `apply`) | `["apply"]` | the bot part of the plan: push the prepared commit, post the bot and cc-review thread replies, resolve the handled threads (FR-024) |
| triage | empty plan | `["skip"]` | nothing |

Human comments are left untouched in unattended mode: their `decision` stays `null`, so `bulk-apply.sh triage` posts nothing for them, and the summary lists each one under "Needs attention" with its PR, file, line and author. The idea-inbox capture is not offered.

Record the policy decisions in the state exactly as deferred mode records the user's (FR-025), so an interrupted unattended run resumes with `--bulk --resume --unattended` and applies what is left:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
for N in $(jq -r '.prs[] | select(.status == "analyzed" and .decision == null) | .number' "$RUN_DIR/state.json"); do
  PROPOSED=$("$S/bulk-state.sh" pr-get "$RUN_ID" "$N" '.proposed // "skip"')
  case "$PROPOSED" in
    post) DECISION='["post"]' ;;
    marker) DECISION='["marker"]' ;;
    apply) DECISION='["apply"]' ;;
    *) DECISION='["skip"]' ;;
  esac
  DECISION="$DECISION" "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.decision=(env.DECISION | fromjson)' >/dev/null
  echo "#$N: $DECISION"
done
```

**Drafted reviews in unattended mode** (FR-014, FR-027). There is no Approve pass and no question: after the Prepare pass the policy decides for every drafted PR, with the same drafting, structure, attribution and check rules as deferred mode. A draft whose check is clean after its one redraft is approved by policy with the fingerprint of the checked draft (`.approval = {answer: "policy", fingerprint}`, FR-025), and the Post pass posts it. The block below runs the check again itself (it is deterministic), so the policy never relies on a `lint.json` left by the drafting worker, and it approves only a plain comment (FR-027). A draft that still fails the check is not posted: the PR gets the status `withheld` with the remaining check findings as the reason. A `CHANGED` result of `post-review.sh` in the Post pass (the conversation or the history changed since analysis) also sets `withheld`, with the reason `conversation changed: <reason>`. A draft of thread actions alone (no review is posted for the PR, `.draft.thread_actions_only`) is approved by policy with the same rule as the `INTERACTIVE` false path of `review.md` 7.5h: there is no review to check, but the check covers the thread-action text (the continuation replies and PR conversation comments are generated text), so the policy approves exactly the drafted thread actions with the fingerprint of the draft when that check is clean, and withholds them with the check findings otherwise. The Post pass performs approved thread actions after the same check before each action; a `CHANGED` result there withholds them (`withheld`). `.reason` holds only the cause; the summary lists every `withheld` PR under "Needs attention" as `review withheld: <reason>` (thread actions alone: `no review to post, thread replies withheld: <reason>`), and the next run selects it again. When the review was posted and only its thread actions were held back (a `CHANGED` result of the thread-action check after `POSTED`, so `.actions.review_id` is recorded), the PR is also `withheld`, and the summary lists it as `review posted, thread replies withheld: <reason>`.

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
for N in $(jq -r '.prs[] | select(.status == "applying" and .draft != null and .actions.review_id == null
  and .actions.thread_actions_done != true
  and (.approval == null or .approval.fingerprint != .draft.fingerprint)) | .number' "$RUN_DIR/state.json"); do
  D="$RUN_DIR/pr-$N/post"
  rm -f "$D/lint.json"
  # The check covers the review and the thread-action text; a draft of thread
  # actions alone (review.md 7.5h) has no payload, its check covers the text only
  python3 -B "$S/review_draft.py" lint --draft "$D" --facts "$RUN_DIR/pr-$N/facts.json" \
    --expected-head "$("$S/bulk-state.sh" pr-get "$RUN_ID" "$N" .expected_head)" --run-marker "$RUN_ID/pr-$N" \
    --mode "$("$S/bulk-state.sh" posting-mode "$RUN_ID")" >/dev/null 2>&1
  if [ ! -f "$D/payload.json" ] && ! { [ "$("$S/bulk-state.sh" pr-get "$RUN_ID" "$N" '.draft.thread_actions_only == true')" = true ] \
      && jq -e 'type == "array" and length > 0' "$D/thread-actions.json" >/dev/null 2>&1; }; then
    REASON="the draft holds neither a review nor thread actions"
  elif ! jq -e 'type == "array"' "$D/lint.json" >/dev/null 2>&1; then
    REASON="the draft check did not run"
  elif jq -e 'any(.[]; .rule == "commit")' "$D/lint.json" >/dev/null; then
    # no pinned commit, or another one than the expected head: stale (FR-014a)
    "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.status="stale"' \
      ".reason=\"stale, re-run needed: the draft's pinned commit is missing or differs from the expected head; review not posted\"" >/dev/null
    echo "#$N: stale"
    continue
  elif [ "$(jq length "$D/lint.json")" -gt 0 ]; then
    REASON="check findings: $(jq -r 'map("[\(.rule)] \(.location): \(.message)") | join("; ")' "$D/lint.json")"
  elif [ -f "$D/payload.json" ] && [ "$(jq -r '.event // ""' "$D/payload.json" 2>/dev/null)" != COMMENT ]; then
    REASON="the draft is not a plain comment"
  else
    REASON=""
  fi
  if [ -z "$REASON" ]; then
    FP=$("$S/bulk-state.sh" pr-get "$RUN_ID" "$N" .draft.fingerprint) "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" \
      '.approval={answer: "policy", fingerprint: env.FP, at: (now | todate)}' >/dev/null
    echo "#$N: policy approval"
  else
    REASON="$REASON" "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.status="withheld"' '.reason=env.REASON' >/dev/null
    echo "#$N: withheld"
  fi
done
```

The proposed actions already follow this policy (`post`, `marker`, `apply` or `skip`; `fix` is never proposed), so the block maps them one to one. An unfinished run of the same command makes a new unattended run stop with an error (FR-031, see Unfinished-Run Check); `--bulk --resume --unattended` continues it instead.

## Apply

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
"$S/bulk-state.sh" set-status "$RUN_ID" applying >/dev/null
jq -r '.prs[] | select(.decision != null and (.status == "analyzed" or .status == "applying" or .status == "partially-applied")) | "\(.number)\t\(.decision | join(","))"' "$RUN_DIR/state.json"
```

Apply PR by PR, in state order. For each PR:

**1. Skip.** A `["skip"]` decision sets the status `skipped` and removes the worktree; nothing is posted (a skipped PR gets no marker and is selected again by the next run, FR-021a):

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"
"$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.status="skipped"' >/dev/null
"$S/pr-worktree.sh" remove "$RUN_DIR/pr-$N/wt" && "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.worktree=null' >/dev/null
```

**2. Head check.** Run this check **immediately before every push, every post and every marker** (not only once per PR, and whether or not this run pushed before), re-reading the PR (FR-030). The command's apply section names each place. `bulk-apply.sh head` compares the PR's head with `expected_head`, or a recorded `pending_push` (a push this run started; the remote at that sha means the push completed). Right after this run pushed, GitHub may still report the pre-push head for a moment, so when the reported head differs and this run has pushed to the PR, the branch tip read with `git ls-remote` from the PR's head repository decides:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"
OUT=$("$S/bulk-apply.sh" head "$RUN_ID" "$N" 2>"$RUN_DIR/refresh.err"); RC=$?
case "$RC:$OUT" in
  "0:OK "*) echo "HEAD ok ${OUT#OK }" ;;
  "0:CLOSED "*)
    REASON="PR is ${OUT#CLOSED }" "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.status="closed"' '.reason=env.REASON' >/dev/null
    echo "HEAD closed" ;;
  "0:MOVED "*)
    "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.status="stale"' '.reason="stale, re-run needed: the head moved after analysis"' >/dev/null
    echo "HEAD stale" ;;
  75:*) echo "HEAD rate-limited" ;;
  *) echo "HEAD unknown: $(tail -n 1 "$RUN_DIR/refresh.err")" ;;
esac
```

- `HEAD ok`: continue with the command's apply steps (its Decision and Apply section).
- `HEAD closed` or `HEAD stale`: nothing is pushed or posted for this PR; remove its worktree and go to the next PR.
- `HEAD rate-limited`: pause the run as in Rate Limits (the PR keeps its decision, so a resume applies it).
- `HEAD unknown`: set the PR `failed` with that reason and go to the next PR.

**3. Command apply.** Set the status `applying` first (`'.status="applying"'`), then run the command's apply steps, with the head check above again immediately before each push, post and marker. Each completed sub-action is recorded by its id the moment it completes (`bulk-state.sh record`), so a resumed run never repeats it. The command's section sets the final status (`actioned`, `partially-applied`, `stale`, `cannot-push`) and removes the worktree when the PR is done.

## Review Decision and Apply

### Decision table

Print one row per PR in the run:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
jq -r --arg dir "$RUN_DIR" '
  def cell: tostring | gsub("\\|"; "\\|");
  "| PR | Title | Author | C/I/M/N | Status | Report | Proposed |",
  "|---|---|---|---|---|---|---|",
  (.prs[] | "| #\(.number) | \(.title | cell) | \(.author | cell) | \(if .counts then "\(.counts.critical)/\(.counts.important)/\(.counts.minor)/\(.counts.notable)" else "-" end) | \(.status)\(if .reason then " (\(.reason | cell))" else "" end) | \(if .report then "\($dir)/\(.report)" else "-" end) | \(if .status == "analyzed" and .decision == null then .proposed else ((.decision // ["-"]) | join(" + ")) end) |")' "$RUN_DIR/state.json"
```

Explain the columns once in plain words (C/I/M/N: Critical, Important, Minor and Notable findings; the report holds the full findings) and the proposed actions ("post the review", "post a short no-findings note so later runs skip this PR").

### Allowed actions

Only an `analyzed` PR without a decision gets actions (FR-019):

| PR | Actions | Decision value |
|---|---|---|
| with findings | **Post review**: post all new findings, without per-finding questions | `["post"]` |
| with findings | **Review findings**: go through the findings one by one first (below), then post the accepted ones | nothing until the drill-down ends, then `["post"]` (or `["skip"]` when none is accepted) |
| with findings | **Skip**: post nothing; the next run selects the PR again | `["skip"]` |
| with at least one fixable finding (`fixable` > 0: a suggested fix, or Critical/Important), `authored_by_user`, no `local-unpushed` flag, run without `--no-fix` | **Apply fixes**: fix every fixable finding (any severity with a suggested fix, plus every Critical and Important finding) in the PR's worktree, commit and push to the PR branch | `["fix"]` |
| same as above | **Apply fixes, then post what remains** | `["fix","post"]` |
| without findings | **Post no-findings marker** | `["marker"]` |
| without findings | **Skip** | `["skip"]` |

"Apply proposed actions" gives `["post"]` or `["marker"]`; it never applies fixes.

**Review findings** (the one place where the coordinator reads findings, FR-018): for that PR, present `$PR_DIR/findings.json` in the single-PR Step 7.5g format of `review.md` (shortcut first; Critical and Important findings one at a time with accept, reject or edit; Minor and Notable findings in batches), as part of this decision step. Write the accepted findings, with any `edited_description` and `edited_fix` (two separate fields, FR-003a), as a JSON array to `$PR_DIR/accepted.json` with your file-write tool (never through a shell literal: findings quote PR code), record `["post"]`, and drop the findings from your context before the next PR. When the user accepts none, record `["skip"]`. Record the curation fact when the drill-down ends (FR-008): `python3 -B "$S/review_draft.py" facts-set --facts "$RUN_DIR/pr-<n>/facts.json" --curated true` only when the user chose "let me go through them" and answered every Critical and Important finding individually (when there is no Critical or Important finding, only when they answered the findings one by one: the Minor and Notable findings cherry-picked individually), otherwise `--curated false`, the same rule as `review.md` 7.5g; batch acceptance alone ("Accept all" or "Reject all" for a severity batch) is not curation; **Post review** and "Apply proposed actions" (all findings without per-finding questions) also record `--curated false`. Never infer curation from the existence of `accepted.json`. Nothing is recorded while the drill-down is in progress: a decision step interrupted inside it leaves the PR undecided, and a resume offers it again.

### Apply

For each PR with a review decision, after the generic head check of [Apply](#apply) (`HEAD ok`) and with the status set to `applying`, run the decision's parts in this order. The worker inputs are those of Review Analysis, with `EXPECTED_HEAD` read again from the state (`pr-get ... .expected_head`), since a push moves it.

Apply runs in three passes (FR-018), so the user reads every drafted review in one sitting before anything is posted, and drafting never makes them wait between previews (SC-006):

1. **Prepare**: for every PR in state order, the `fix` part (rounds and push), then the draft of the review for every PR whose decision contains `post`. Nothing is posted.
2. **Approve**: every draft is shown in full and answered, one at a time in state order (deferred mode; unattended mode applies the [Unattended Policy](#unattended-policy) instead).
3. **Post**: the approved drafts are posted one PR at a time with `post-review.sh`, then the `marker` decisions, each after a fresh head check.

**Head check before every part.** Run the generic head check of [Apply](#apply) again immediately before the push of fix commits, immediately before each `post-review.sh` call, and immediately before the marker, whatever happened before (a fix round that made no commit still gets its check before the post). Only `HEAD ok` continues; every other result is handled as described there.

#### Prepare Pass

For each PR in state order, run the parts its decision contains:

**1. `fix`** (when the decision contains it). Skip this whole part when `.actions.pushed_sha` is already recorded: the fixes of this run are on the PR branch (a resumed run), and running the rounds again would apply them a second time on top of the pushed commit. Otherwise work in the PR's kept worktree; when `.worktree` is null or the directory is gone, set `failed` with `worktree missing; re-run needed` and go to the next PR:
1. Read the round limit: config `max_fix_rounds`, with the run's recorded `--max-rounds` applied on top, exactly as `review.md` Config Resolution does for a single PR:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
# The recorded options hold "--flag" "value" pairs (or "--flag=value")
opt() { jq -r --arg f "$1" '.options as $o
  | ([$o | to_entries[] | select(.value == $f) | $o[.key + 1]] + [$o[] | select(startswith($f + "=")) | ltrimstr($f + "=")])
  | map(select(. != null)) | last // ""' "$RUN_DIR/state.json"; }
CONFIG_FLAG=$(opt --config); PROFILE_FLAG=$(opt --profile); MAX_ROUNDS_FLAG=$(opt --max-rounds)
source "$S/resolve-config.sh"
resolve_config_init --config "${CONFIG_FLAG:--}" --profile "${PROFILE_FLAG:--}" >/dev/null || exit 1
if [ -n "$MAX_ROUNDS_FLAG" ]; then resolve_config_apply_cli_overrides "max_fix_rounds=$MAX_ROUNDS_FLAG"; fi
resolve_config_validate_types || exit 1
echo "MAX_FIX_ROUNDS=$(resolve_config "max_fix_rounds" "3")"
```

2. Run the fix rounds of `review.md` "Worker Mode (bulk)" (f), up to `MAX_FIX_ROUNDS`, with `TEST_CMD` detected inside the worktree. Like the single-PR "Apply all suggested fixes" together with "Apply the important fixes", the rounds fix every fixable finding: any severity with a concrete suggested fix, plus every Critical and Important finding. The round loop stops when no fixable finding is left (the `FIXABLE` count of Review Analysis is 0), when a round made no commit, or at the round limit.
3. Head check, then push the fix commits:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"
OUT=$("$S/bulk-apply.sh" review-push "$RUN_ID" "$N" 2>"$RUN_DIR/pr-$N/push.err"); RC=$?
echo "PUSH rc=$RC $OUT"
[ "$RC" -eq 0 ] || tail -n 1 "$RUN_DIR/pr-$N/push.err"
```

- `PUSHED <sha>`: the run recorded the push and the new expected head. Tell the user their local branch of this PR (if they have one) is now behind the remote.
- `UP-TO-DATE`: the rounds changed nothing; continue.
- `STALE` (the branch moved; the PR is now `stale`) or `DENIED` (no push permission, for example a fork; the PR is now `cannot-push`): nothing is posted; remove the worktree and go to the next PR.
- `rc=75`: pause the run as in Rate Limits.
- any other failure: set `failed` with the last error line, keep the worktree, go to the next PR.

With `["fix"]` alone, the PR is done after the push.

A PR that has recorded actions (a push, a review, replies) is never stored as `failed`: `bulk-state.sh pr-set` turns `failed` into `partially-applied` for it, so a resume applies the rest instead of analyzing the PR again and forgetting what was already pushed or posted.

**2. Draft** (when the decision contains `post`): skip this part when `.actions.review_id` or `.actions.thread_actions_done` is already recorded (a resumed run). Otherwise dispatch the drafting worker of `review.md` "Worker Mode (bulk)" (g) with `EXPECTED_HEAD` (read again from the state, since a push moves it), `RUN_MARKER`, `PR_DIR`, `PROJECT_DIR`, `OWNER`, `REPO`, and `GH_USER` from `.gh_user` in the run state, plus:
- `CAN_REQUEST_CHANGES`: `true` when the PR author is not the authenticated user (`authored_by_user` is false; GitHub does not let authors request changes on their own PR), otherwise `false`. The worker skips Step 5b, so it only knows this value from you; deferred mode then follows the 7.5k rule (a request for changes on someone else's PR with Critical or Important findings).
- in unattended mode `REVIEW_EVENT_OVERRIDE=COMMENT` (it wins over `CAN_REQUEST_CHANGES`, so an unattended run never blocks a PR).

With fixes applied, the draft holds only the findings the rounds did not fix. The worker writes nothing to GitHub. It reuses an existing draft whose inputs key (expected head, findings to post, run facts) is unchanged, so a resumed run keeps the fingerprint the user approved. Map its status line:
- `STATUS ok draft=<dir> fingerprint=<sha> lint=<n>`, optionally followed by `thread-actions-only`: record the draft (the inputs key and whether it holds thread actions alone come from its `draft.json`). `thread-actions-only` means that no review is posted for this PR but thread actions are due (`review.md` 7.5h): the draft holds `thread-actions.json` (resolutions, continuation replies or PR conversation comments) and no `payload.json`, and the worker made no write call and recorded no approval. Such a draft goes through the Approve and Post passes like a review draft (FR-001):

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"
INPUTS_KEY=$(jq -r '.inputs_key' "$RUN_DIR/pr-$N/post/draft.json") TAO=$(jq -r '.thread_actions_only == true' "$RUN_DIR/pr-$N/post/draft.json") \
  FP=$(python3 -B "$S/review_draft.py" fingerprint --draft "$RUN_DIR/pr-$N/post") \
  "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.draft={fingerprint: env.FP, inputs_key: env.INPUTS_KEY, thread_actions_only: (env.TAO == "true")}' >/dev/null
echo "DRAFT #$N $("$S/bulk-state.sh" pr-get "$RUN_ID" "$N" .draft | jq -c .)"
```

- `STATUS ok nothing-to-post`: there is neither a review nor a thread action left to post (for example, the fix rounds fixed every finding). This is not a failure: record the PR as finished, `actioned` with the reason `nothing left to post after the fixes` when this run pushed fixes, otherwise `nothing to post`, and remove its worktree. The Approve and Post passes and a resumed run skip it (only `applying` PRs are asked and posted, and `actioned` is final):

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"
REASON="nothing to post"
[ -n "$("$S/bulk-state.sh" pr-get "$RUN_ID" "$N" '.actions.pushed_sha // ""')" ] && REASON="nothing left to post after the fixes"
REASON="$REASON" "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.status="actioned"' '.reason=env.REASON' '.draft=null' '.approval=null' >/dev/null || exit 1
if [ -n "$("$S/bulk-state.sh" pr-get "$RUN_ID" "$N" '.worktree // ""')" ]; then
  "$S/pr-worktree.sh" remove "$RUN_DIR/pr-$N/wt" && "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.worktree=null' >/dev/null
fi
echo "NOTHING TO POST #$N: $REASON"
```

- `STATUS failed reason=stale-commit`: set `stale` with `stale, re-run needed: the draft's pinned commit is missing or differs from the expected head; review not posted`
- `STATUS failed reason=rate-limited`: pause as in Rate Limits
- anything else: set `failed` with the reason

With `["fix"]` alone, or once the draft is recorded, the Prepare pass goes on to the next PR. `marker` and `skip` decisions have nothing to prepare.

#### Approve Pass

**Deferred mode.** After the Prepare pass has finished for every PR, go through the PRs with status `applying` that have a recorded `.draft` and no recorded `.actions.review_id` or `.actions.thread_actions_done`, in state order (a PR that became `stale`, `failed` or `withheld` keeps its old draft in the state but is not asked about). Skip a PR whose `.approval.answer` is `approved` and whose `.approval.fingerprint` equals `.draft.fingerprint`: the user already approved exactly this draft (a resumed run). Every other drafted PR is asked again, also when an earlier approval belongs to another fingerprint (its draft changed since approval). For each PR, one at a time:

1. Render the check and the preview again from the draft files (both are deterministic and leave the fingerprint unchanged; this way the preview always shows the payload that the approval below fingerprints, also after an interrupted drafting worker), then print `$RUN_DIR/pr-<n>/post/preview.md` in full (this preview is the one place besides the findings drill-down where you read a PR's content; drop it from your context before the next PR). When the preview lists remaining check findings, say so in one sentence. Every preview lists the proposed thread actions: resolutions (thread, reply text, resolve yes or no), continuation replies in existing threads and PR conversation comments, each with its text. A draft of thread actions alone (`.draft.thread_actions_only` is true) has no review to check: its check covers the thread-action text only, and its preview says that no review will be posted; say so in one sentence.

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"; D="$RUN_DIR/pr-$N/post"
# A draft of thread actions alone has no payload.json: the check covers the thread-action text
python3 -B "$S/review_draft.py" lint --draft "$D" --facts "$RUN_DIR/pr-$N/facts.json" \
  --expected-head "$("$S/bulk-state.sh" pr-get "$RUN_ID" "$N" .expected_head)" --run-marker "$RUN_ID/pr-$N" \
  --mode "$("$S/bulk-state.sh" posting-mode "$RUN_ID")"
python3 -B "$S/review_draft.py" preview --draft "$D" || exit 1
```

2. Ask one question about this PR only: **Approve**, **Edit** (describe a change in plain words), **Skip** (post nothing), or **Stop (resume later)**. There is no "approve all" choice: every posted review was read.
3. Record the answer the moment it is given (FR-019):

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"; ANSWER="{approved|skipped}"
FP=$(python3 -B "$S/review_draft.py" fingerprint --draft "$RUN_DIR/pr-$N/post") || exit 1
ANSWER="$ANSWER" FP="$FP" "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" \
  '.approval={answer: env.ANSWER, fingerprint: env.FP, at: (now | todate)}' >/dev/null
echo "APPROVAL #$N $ANSWER $FP"
```

- **Approve**: record `approved`. For thread actions alone the fingerprint covers `thread-actions.json` alone, as in `review.md` 7.5h.
- **Edit**: a change to the proposed thread actions (for thread actions alone, the only kind of change) goes to `$RUN_DIR/pr-<n>/post/thread-actions.json` only, with your file-write tool (never through a shell literal): the `reply_body` text of a resolution, a continuation reply or a PR conversation comment, `resolve` from true to false, or removing an entry (this drops that reply or comment); `kind`, `thread_id`, `source_id`, `source_url` and `activity` are not editable. Then run the block below (it skips the assembly when there is no `payload.json`) and ask again. For a review draft, apply a change to the review as `review.md` 7.5k3 describes (slot text, `removed`, `attribution_override` or the downgrade to a plain comment in `$RUN_DIR/pr-<n>/post/slots.json`, with your file-write tool; paths, lines, `commit_id` and the run marker are not editable). Then re-assemble, check and preview in your own context with `review_draft.py` only (no worker), with the draft's own inputs key and facts, record the new fingerprint as `.draft.fingerprint`, and ask again:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"; D="$RUN_DIR/pr-$N/post"; T="$S/review_draft.py"
KEY=$(jq -r '.inputs_key' "$D/draft.json")
MODE=$("$S/bulk-state.sh" posting-mode "$RUN_ID") || exit 1
MARKER="$RUN_ID/pr-$N"; HEAD=$("$S/bulk-state.sh" pr-get "$RUN_ID" "$N" .expected_head)
if [ -f "$D/payload.json" ]; then
  # assemble keeps the inline comment limit recorded in draft.json
  python3 -B "$T" assemble --slots "$D/slots.json" --facts "$RUN_DIR/pr-$N/facts.json" --out "$D" --inputs-key "$KEY" \
    --mode "$MODE" --completion "$RUN_DIR/pr-$N/scope/completion.json" >/dev/null || exit 1
fi
# The check covers the review (when there is one) and the thread-action text
python3 -B "$T" lint --draft "$D" --facts "$RUN_DIR/pr-$N/facts.json" --expected-head "$HEAD" --run-marker "$MARKER" --mode "$MODE"
python3 -B "$T" preview --draft "$D" >/dev/null
FP=$(python3 -B "$T" fingerprint --draft "$D") "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.draft.fingerprint=env.FP' >/dev/null
```

- **Skip**: record `skipped`, then set the status: `skipped` (no review, no marker, no thread action, the next run selects the PR again, FR-021a), or `actioned` with the reason `fixes pushed, review not posted` (thread actions alone: `fixes pushed, review and thread replies not posted`, the FR-020 reason naming the thread replies that were not posted either) when this run already pushed fixes (`.actions.pushed_sha` is set, FR-020). Remove the worktree as in Skip.
- **Stop (resume later)**: the PRs answered so far keep their recorded answers. Leave the run in `applying`, print the summary and how to continue (`--bulk --resume`), and stop. A resume continues with the unanswered previews.

**Unattended mode**: no Approve pass and no question; the [Unattended Policy](#unattended-policy) decides.

#### Post Pass

A PR with status `applying`, a decision that contains `post` and an already recorded `.actions.review_id` was posted by an interrupted run: do not post it again; dispatch only the seeding and thread-action subagent described under `POSTED` below (it skips the replies and resolutions already recorded in `.actions`), then continue to Done.

For each PR in state order with status `applying`, a decision that contains `post`, a review draft (`.draft.thread_actions_only` is not true; thread actions alone follow below) and no recorded `.actions.review_id`, only when `.approval.answer` is `approved` (or `policy`, unattended) and `.approval.fingerprint` equals `.draft.fingerprint`: run the generic head check immediately before the post, then post the approved draft. `post-review.sh` checks the fingerprint, the pinned commit, the live head (briefly retried after a push by this run, `JUST_PUSHED`), that this review is not on the PR yet, the Follow-up Continuity history and the conversation since analysis, and only then posts `payload.json` byte for byte:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"; PR_DIR="$RUN_DIR/pr-$N"; get() { "$S/bulk-state.sh" pr-get "$RUN_ID" "$N" "$1"; }
# --config and --profile of the run, from its recorded options (as in the Prepare pass)
opt() { jq -r --arg f "$1" '.options as $o
  | ([$o | to_entries[] | select(.value == $f) | $o[.key + 1]] + [$o[] | select(startswith($f + "=")) | ltrimstr($f + "=")])
  | map(select(. != null)) | last // ""' "$RUN_DIR/state.json"; }
CONFIG_FLAG=$(opt --config); PROFILE_FLAG=$(opt --profile)
source "$S/resolve-config.sh"
resolve_config_init --config "${CONFIG_FLAG:--}" --profile "${PROFILE_FLAG:--}" >/dev/null || exit 1
set -- --draft "$PR_DIR/post" --owner "$(jq -r '.repo.owner' "$RUN_DIR/state.json")" \
  --repo "$(jq -r '.repo.name' "$RUN_DIR/state.json")" --pr "$N" --user "$(jq -r '.gh_user' "$RUN_DIR/state.json")" \
  --expected-head "$(get .expected_head)" --run-marker "$RUN_ID/pr-$N" --scope "$PR_DIR/scope" \
  --approved-fingerprint "$(get .approval.fingerprint)" --mode "$("$S/bulk-state.sh" posting-mode "$RUN_ID")"
# The user's answer to an UNSETTLED result: posted or retry
[ -n "${EARLIER_ATTEMPT:-}" ] && set -- "$@" --earlier-attempt "$EARLIER_ATTEMPT"
[ -f "$PR_DIR/scope/history.json" ] && set -- "$@" --history "$PR_DIR/scope/history.json"
# JUST_PUSHED: this run pushed fix commits, so GitHub may lag behind the push
[ -n "$(get '.actions.pushed_sha // ""')" ] && set -- "$@" --just-pushed
[ -n "${ACCEPT_CHANGES:-}" ] && set -- "$@" --accept-changes "$ACCEPT_CHANGES"
# CI accounts that are regular users, treated like bots (pr_posting.ignore_authors)
for A in $(resolve_config_list pr_posting.ignore_authors); do set -- "$@" --ignore-author "$A"; done
OUT=$("$S/post-review.sh" "$@" 2>"$PR_DIR/post.err"); RC=$?
printf '%s\n' "$OUT" > "$PR_DIR/post-result.txt"
echo "POST rc=$RC $OUT"
[ "$RC" -eq 0 ] || tail -n 1 "$PR_DIR/post.err"
```

Map the result to the state:
- `POSTED <id> <url>` or `FOUND <id>` (this review was already on the PR): `"$S/bulk-state.sh" record "$RUN_ID" "$N" review_id <id>` and show the review link to the user. Then dispatch one subagent for the PR that seeds the reviewer activity for the posted inline comments (the seeding paragraph of `review.md` 7.5l) and, only when `$PR_DIR/post/thread-actions.json` is not empty, performs the approved thread actions of `review.md` 7.5l2: the resolutions, the continuation replies in existing threads and the PR conversation comments (its continuation and PR comment blocks, with `DRAFT_DIR="$PR_DIR/post"`, `RUN_MARKER="$RUN_ID/pr-$N"` and `POSTING_MODE`). It records each completed action the moment it completes, with `bulk-state.sh record` (`reply` for a resolution or continuation reply, `resolved` for a resolution, `pr_comment <source_id> <comment id>` for a PR conversation comment), skips the entries already recorded in `.actions`, and returns `STATUS ok replies=<n> resolved=<n> pr_comments=<n> unsettled=<n>` (a failure there leaves the PR `partially-applied`), after one line `UNSETTLED <entry index> <started_at> <link>` for each entry it skipped because an earlier attempt may already have posted it (map a nonzero `unsettled` as described under **Unsettled thread actions** below). With `unsettled=0`, continue to Done. Immediately before each reply, each resolution and each PR comment, that subagent runs the check below (`post-review.sh --check-only`: the recorded approval fingerprint, the live head and the conversation since analysis, without posting). Only `OK` lets the action go ahead; with any other result it performs no further thread action for the PR and returns `STATUS failed reason=thread-check: <result line>`. The coordinator maps that result line (FR-024); the review is already on the PR (`.actions.review_id` is recorded) in every case:
  - `CHANGED <hash> <reason>`, deferred mode: show the reason and ask **Post anyway** (dispatch the thread-action subagent again with `ACCEPT_CHANGES=<hash>`; it skips the replies, resolutions and PR comments already recorded in `.actions`, and a further change is reported again), **Skip** (status `actioned` with the reason `review posted, thread replies skipped`), or **Re-run later** (status `stale` with the reason `review posted, thread replies need a re-run: <reason>`; the next run selects the PR again). Never set `partially-applied` for a `CHANGED` result in deferred mode.
  - `CHANGED <hash> <reason>`, unattended mode: set `withheld` with the reason `conversation changed: <reason>`; the summary lists the PR under "Needs attention" as `review posted, thread replies withheld: <reason>`, not as a withheld review.
  - Any other result line (`STALE ...`, `REFUSED ...`, `FAILED ...`): set `partially-applied` with the reason `thread-check: <result line>`. `rc=75`: pause as in Rate Limits.

Record **Skip** and **Re-run later** (deferred) or the withheld thread replies (unattended) with this block; `{CHOICE}` is `skip`, `rerun` or `withhold`. It reads the `CHANGED` line from `$PR_DIR/thread-check.txt`, which the check block below wrote, so the reason is never pasted into the command:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"; CHOICE="{CHOICE}"
CHECK=$(cat "$RUN_DIR/pr-$N/thread-check.txt") || exit 1
case "$CHECK" in
  "CHANGED "*) CHANGE="${CHECK#CHANGED * }" ;;
  *) echo "Error: the last thread-action check was not CHANGED: $CHECK"; exit 1 ;;
esac
case "$CHOICE" in
  skip) PR_STATUS=actioned; REASON="review posted, thread replies skipped" ;;
  rerun) PR_STATUS=stale; REASON="review posted, thread replies need a re-run: $CHANGE" ;;
  withhold) PR_STATUS=withheld; REASON="conversation changed: $CHANGE" ;;
  *) echo "Error: unknown choice '$CHOICE'"; exit 1 ;;
esac
PR_STATUS="$PR_STATUS" REASON="$REASON" "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.status=env.PR_STATUS' '.reason=env.REASON' >/dev/null
echo "THREAD CHECK #$N $PR_STATUS: $REASON"
```

The check the subagent runs before each reply and each resolution:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"; PR_DIR="$RUN_DIR/pr-$N"; get() { "$S/bulk-state.sh" pr-get "$RUN_ID" "$N" "$1"; }
# --config and --profile of the run, from its recorded options (as in the Prepare pass)
opt() { jq -r --arg f "$1" '.options as $o
  | ([$o | to_entries[] | select(.value == $f) | $o[.key + 1]] + [$o[] | select(startswith($f + "=")) | ltrimstr($f + "=")])
  | map(select(. != null)) | last // ""' "$RUN_DIR/state.json"; }
CONFIG_FLAG=$(opt --config); PROFILE_FLAG=$(opt --profile)
source "$S/resolve-config.sh"
resolve_config_init --config "${CONFIG_FLAG:--}" --profile "${PROFILE_FLAG:--}" >/dev/null || exit 1
set -- --draft "$PR_DIR/post" --owner "$(jq -r '.repo.owner' "$RUN_DIR/state.json")" \
  --repo "$(jq -r '.repo.name' "$RUN_DIR/state.json")" --pr "$N" --user "$(jq -r '.gh_user' "$RUN_DIR/state.json")" \
  --expected-head "$(get .expected_head)" --run-marker "$RUN_ID/pr-$N" --scope "$PR_DIR/scope" \
  --approved-fingerprint "$(get .approval.fingerprint)" --check-only
[ -f "$PR_DIR/scope/history.json" ] && set -- "$@" --history "$PR_DIR/scope/history.json"
[ -n "$(get '.actions.pushed_sha // ""')" ] && set -- "$@" --just-pushed
[ -n "${ACCEPT_CHANGES:-}" ] && set -- "$@" --accept-changes "$ACCEPT_CHANGES"
for A in $(resolve_config_list pr_posting.ignore_authors); do set -- "$@" --ignore-author "$A"; done
CHECK=$("$S/post-review.sh" "$@" 2>"$PR_DIR/check.err"); RC=$?
printf '%s\n' "$CHECK" > "$PR_DIR/thread-check.txt"
echo "CHECK rc=$RC $CHECK"
```

Pass the subagent the same `ACCEPT_CHANGES` value the post used, so a change the user accepted with **Post anyway** does not stop the thread actions.
- `UNSETTLED <started_at>`: an earlier attempt of this review may have gone through, but no matching review was found; nothing was posted. Deferred mode: ask one single-select question, "An earlier attempt to post this review on <PR link> at <started_at> may have gone through, but no matching review was found. What should happen?", with the options **It is already there, do not post** (run the block again with `EARLIER_ATTEMPT=posted`) and **Post it now** (run it again with `EARLIER_ATTEMPT=retry`); never answer it on the user's behalf. Unattended mode: never ask and never post; set `withheld` with the reason `an earlier attempt at <started_at> may have posted this review; check the PR`.
- `CONFIRMED <started_at>`: the user said that the review is on the PR. There is no review id to record; do not post again (the local record answers `CONFIRMED` again on a resume). Dispatch the thread-action subagent as under `POSTED`, without the seeding, then continue to Done with the reason `review already on the PR, its link is unknown`.
- `STALE head`, `STALE closed` or `STALE commit`: set `stale` with `stale, re-run needed: the PR head moved; review not posted`.
- `CHANGED <hash> <reason>`: the conversation or the history changed since analysis. Deferred mode: show the reason and ask **Post anyway** (run the block again with `ACCEPT_CHANGES=<hash>`; a further change is reported again), **Skip** (status `skipped`, or `actioned` with the reason `fixes pushed, review not posted` when this run pushed fixes, as in the Approve pass), or **Re-run later** (status `stale` with the reason `review not posted, conversation changed; re-run needed: <reason>`; the next run selects the PR again). Unattended mode: set `withheld` with the reason `conversation changed: <reason>`, as the [Unattended Policy](#unattended-policy) says. Record the choice with the block below (`{CHOICE}` is `skip`, `rerun` or `withhold`); it reads the `CHANGED` line from `$PR_DIR/post-result.txt` (the Post block wrote it), or, for thread actions without a review, from `$PR_DIR/thread-check.txt`, so the reason is never pasted into the command:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"; CHOICE="{CHOICE}"; get() { "$S/bulk-state.sh" pr-get "$RUN_ID" "$N" "$1"; }
# The review was not posted: a CHANGED result of the post, or of the check
# before thread actions without a review
if [ "$(get '.draft.thread_actions_only == true')" = true ]; then
  RESULT="$RUN_DIR/pr-$N/thread-check.txt"; WHAT="review and thread replies"
else
  RESULT="$RUN_DIR/pr-$N/post-result.txt"; WHAT="review"
fi
LINE=$(cat "$RESULT") || exit 1
case "$LINE" in
  "CHANGED "*) CHANGE="${LINE#CHANGED * }" ;;
  *) echo "Error: the last result was not CHANGED: $LINE"; exit 1 ;;
esac
case "$CHOICE" in
  skip)
    if [ -n "$(get '.actions.pushed_sha // ""')" ]; then
      PR_STATUS=actioned; REASON="fixes pushed, $WHAT not posted"
    else
      PR_STATUS=skipped; REASON="$WHAT skipped after a conversation change: $CHANGE"
    fi ;;
  rerun) PR_STATUS=stale; REASON="$WHAT not posted, conversation changed; re-run needed: $CHANGE" ;;
  withhold) PR_STATUS=withheld; REASON="conversation changed: $CHANGE" ;;
  *) echo "Error: unknown choice '$CHOICE'"; exit 1 ;;
esac
PR_STATUS="$PR_STATUS" REASON="$REASON" "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.status=env.PR_STATUS' '.reason=env.REASON' >/dev/null
if [ "$PR_STATUS" != withheld ] && [ -n "$(get '.worktree // ""')" ]; then
  "$S/pr-worktree.sh" remove "$RUN_DIR/pr-$N/wt" && "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.worktree=null' >/dev/null
fi
echo "POST CHANGED #$N $PR_STATUS: $REASON"
```
- `REFUSED fingerprint`: the draft changed after the approval. Deferred mode: show the current preview again and ask as in the Approve pass; post only after a new approval. Unattended mode: never ask; set `withheld` with the reason `the draft changed after the policy check`.
- `REFUSED payload`: the draft is not a plain comment or request for changes, lacks this run's review line in marker mode, or has one in marker-free mode; nothing was posted. Set `withheld` with the reason `the draft payload is not postable` (both modes) and tell the user in deferred mode.
- `FAILED <auth|other> <message>`: set `failed` with the message. The recovery file `$PR_DIR/post/recovery.json` exists only when the POST itself failed; a failure to read the PR or its conversation before the POST leaves none.
- `rc=75`: pause as in Rate Limits.

**Unsettled thread actions** (`unsettled` is not 0, FR-010). Each `UNSETTLED` line names a reply or comment that was not posted, because an earlier attempt may have posted it already and no matching comment was found. The PR is not done, with or without a review:
- Deferred mode: for each line, ask the question of `review.md` 7.5l2 with the link and the time. Then dispatch the thread-action subagent again with the answers as `EARLIER_ATTEMPT` for exactly those entries; it skips everything recorded in `.actions`. A `CONFIRMED` entry needs no record in `.actions`: the local record answers `CONFIRMED` again when a run resumes. When the user does not answer, set `partially-applied` with the reason `<n> thread replies may already be posted; answer needed`, and never record `thread_actions_done`.
- Unattended mode: never ask. Set `withheld` with the reason `<n> thread replies may already be posted by an interrupted attempt; not posted again`; the summary lists the PR under "Needs attention".

**Thread actions without a review** (`.draft.thread_actions_only` is true, FR-001). For each such PR in state order with status `applying`, a decision that contains `post` and no recorded `.actions.thread_actions_done`, only when `.approval.answer` is `approved` (or `policy`, unattended) and `.approval.fingerprint` equals `.draft.fingerprint`: run the generic head check, then the thread-action check block above. It runs `post-review.sh --check-only` with the approved fingerprint over the draft, which holds `thread-actions.json` alone (nothing is posted, and there is no pinned commit to compare). Map its result:
- `CHECK rc=0 OK`: dispatch the thread-action subagent described under `POSTED`, without the seeding (no review was posted), with the same check before each reply, each resolution and each PR comment and the same `ACCEPT_CHANGES`. It performs the resolutions, continuation replies and PR conversation comments of the draft, skips those already recorded in `.actions` (`replies`, `resolved`, `pr_comments`; a resumed run) and records each one with `bulk-state.sh record`. On `STATUS ok replies=<n> resolved=<n> pr_comments=<n> unsettled=0`, record that the thread actions are done, then continue to Done:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"
# Thread actions without a review: there is no review_id, so this mark keeps a
# resumed run from preparing, approving or performing them again
"$S/bulk-state.sh" record "$RUN_ID" "$N" thread_actions_done >/dev/null
echo "THREAD ACTIONS #$N done $("$S/bulk-state.sh" pr-get "$RUN_ID" "$N" '.actions | {replies, resolved, pr_comments: (.pr_comments // {})}' | jq -c .)"
```

  On `STATUS failed reason=thread-check: <result line>`, map that result line as below.
- `CHANGED <hash> <reason>`: the conversation or the history changed since analysis. Deferred mode: show the reason and ask **Post anyway** (run the check again with `ACCEPT_CHANGES=<hash>`, then continue as for `OK`), **Skip** (status `skipped`, or `actioned` with the reason `fixes pushed, review and thread replies not posted` when this run pushed fixes), or **Re-run later** (status `stale` with the reason `review and thread replies not posted, conversation changed; re-run needed: <reason>`). Record the choice with the recording block of the review's `CHANGED` result above (it reads `$PR_DIR/thread-check.txt` for thread actions alone). Unattended mode: set `withheld` with the reason `conversation changed: <reason>`; the summary lists the PR under "Needs attention" as `no review to post, thread replies withheld: <reason>`.
- `STALE head`, `STALE closed` or `STALE commit`: set `stale` with `stale, re-run needed: the PR head moved; thread actions not performed`.
- `REFUSED fingerprint`: `thread-actions.json` changed after the approval. Deferred mode: show the current preview again and ask as in the Approve pass; perform them only after a new approval. Unattended mode: set `withheld` with the reason `the draft changed after the policy check`.
- `FAILED <auth|other> <message>`: set `failed` with the message (a PR with recorded replies becomes `partially-applied`, so a resume performs the rest).
- `rc=75`: pause as in Rate Limits.

**`marker`** (FR-021a), in the Post pass, after the generic head check (`HEAD ok`) immediately before it:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"
set -- marker "$RUN_ID" "$N"
# The user's answer to an UNSETTLED result: posted or retry
[ -n "${EARLIER_ATTEMPT:-}" ] && set -- "$@" --earlier-attempt "$EARLIER_ATTEMPT"
OUT=$("$S/bulk-apply.sh" "$@" 2>"$RUN_DIR/pr-$N/marker.err"); RC=$?
echo "MARKER rc=$RC $OUT"
[ "$RC" -eq 0 ] || tail -n 1 "$RUN_DIR/pr-$N/marker.err"
```

This posts a short no-findings review; its name comes from the hidden line it ends with in marker mode. `POSTED`, `FOUND` (this review was already on the PR), `CONFIRMED` and `RECORDED` are success. `UNSETTLED <started_at>`: as for the review above (deferred: ask, then run the block again with `EARLIER_ATTEMPT`; unattended: `withheld`). `STALE`: the PR is now `stale`. `rc=75`: pause. Any other failure: set `failed` with the error line.

**4. Done.** When every part of the decision succeeded, the PR is `actioned` and its worktree is removed:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"
"$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.status="actioned"' >/dev/null
"$S/pr-worktree.sh" remove "$RUN_DIR/pr-$N/wt" && "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.worktree=null' >/dev/null
```

## Triage Decision and Apply

### Decision table

Print one row per PR in the run:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
jq -r --arg dir "$RUN_DIR" '
  def cell: tostring | gsub("\\|"; "\\|");
  "| PR | Title | Role | Selection reason | Valid/Rejected/Deferred/Human | Status | Resolution actions | Summary | Proposed |",
  "|---|---|---|---|---|---|---|---|---|",
  (.prs[] | "| #\(.number) | \(.title | cell) | \(.triage_role // "-" | cell) | \(.assessment.triage.reason // "-" | cell) | \(if .counts then "\(.counts.bot_valid)/\(.counts.bot_rejected)/\(.counts.deferred)/\(.counts.human)" else "-" end) | \(.status)\(if .reason then " (\(.reason | cell))" else "" end)\(if (.flags | length) > 0 then " [\(.flags | join(", "))]" else "" end) | \(if .triage_role == "reviewer" then "\(.triage_execution.resolutions // 0) resolutions; \(.triage_execution.summaries // 0) PR summary covering \(.triage_execution.summary_threads // 0) threads (author must resolve)" else "author triage" end) | \(if .report then "\($dir)/\(.report)" else "-" end) | \(if .status == "analyzed" and .decision == null then .proposed else ((.decision // ["-"]) | join(" + ")) end) |")' "$RUN_DIR/state.json"
```

Explain the role and shared selection reason separately from execution status. Author counts describe bot suggestions and human comments; reviewer work verifies existing findings and never prepares a fix commit. Questions stay pending in either role. The summary file holds the details. The texts that would be posted (thread replies, the grouped PR comment, human replies) and the commit that would be pushed are not shown here: the [Approve Pass](#triage-approve-pass) shows each PR's in full before anything is pushed or posted, so never ask about them as "shown above" at this point. Missing resolution permission offers a single PR summary, with no individual replies or resolution calls for its covered threads. Explain author flags when relevant (`local-unpushed`: fixes stay unpushed; `cross-repo`: a fork, where an author push may be refused).

### Allowed actions

Only an `analyzed` PR without a decision gets actions (FR-020):

| Action | Meaning | Decision value |
|---|---|---|
| **Apply** | apply the approved role-specific actions: author fixes/replies, permitted reviewer resolutions, or one approved reviewer PR summary; post approved human replies | `["apply"]` |
| **Skip** | nothing is pushed or posted; the threads stay open for the next run | `["skip"]` |

"Apply proposed actions" gives each PR its `proposed` action (`apply`, or `skip` for an empty plan).

**Human comments** (part of the same decision step, deferred mode only). After the per-PR choices, handle the human comments of every PR decided `apply`: the `.human[]` entries with `decision` null (read the PR, file, line, author, comment and drafted reply with `jq`).

**Batch shortcut.** When there are two or more such comments across these PRs, first show all of them in one overview, in state order and numbered (`Comment 2/7`), each with the PR, the file and line, the author, the comment and the drafted reply in full per [Showing Text to the User](#showing-text-to-the-user). Then ask one question:
- **Approve all**: post every drafted reply exactly as shown (its option preview holds all drafts in full, when the harness has previews)
- **One by one**: go through them with the per-comment prompt below
- **Skip all**: post none of them; the comments stay open for the next run

**Approve all** and **Skip all** record every listed comment at once with the batch block below; an entry without a drafted reply is never approved in a batch and stays undecided for the per-comment prompt. With a single comment, skip the overview and go straight to the per-comment prompt.

**Per-comment prompt** (one prompt per comment, as in single-PR Step 12): show the PR, the file and line, the comment and the drafted reply, then offer:
- **Approve**: post the drafted reply as it is
- **Edit**: ask for the reply text, then post that
- **Skip**: post nothing; the comment stays open
- **Approve the rest** (only after the overview above was shown and while every remaining draft is unchanged since): approve this and every later undecided comment of the overview as shown, with the batch block below (`DECISION=approve`)

Record each answer in the plan right away. `DECISION` is `approve`, `edit` or `skip`. The reply text never passes through a shell literal (it quotes an untrusted comment and could contain `$(...)`): for **Approve** the block copies the drafted reply from the plan itself; for **Edit**, first write the user's text with your file-write tool to `$RUN_DIR/pr-<n>/reply-<comment id>.txt` and set `BODY_FILE` to that path; for **Skip** nothing is posted. The body is posted exactly as recorded; the local record keeps a resumed apply from posting it twice:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"; CID="{COMMENT_ID}"
PLAN="$RUN_DIR/pr-$N/triage-plan.json"
case "$DECISION" in approve|edit|skip) ;; *) echo "Error: DECISION must be approve, edit or skip" >&2; exit 1 ;; esac
EDITED=""
if [ "$DECISION" = edit ]; then
  [ -n "${BODY_FILE:-}" ] && [ -s "$BODY_FILE" ] || { echo "Error: an edited reply needs BODY_FILE" >&2; exit 1; }
  EDITED="$BODY_FILE"
else
  EDITED="$(mktemp)"; : > "$EDITED"
fi
jq --argjson cid "$CID" --arg d "$DECISION" --rawfile edited "$EDITED" \
  '.human |= map(if .comment_id == $cid then .decision = $d
     | (if $d == "edit" then $edited
        elif $d == "approve" then (.draft // "")
        else "" end) as $b
     | .body = (if $b == "" then null else $b end)
   else . end)' \
  "$PLAN" > "$PLAN.tmp" && mv "$PLAN.tmp" "$PLAN"
[ "$DECISION" = edit ] || rm -f "$EDITED"
```

The batch block records **Approve all**, **Skip all** and **Approve the rest**. It touches only comments still undecided, so after **Approve the rest** the earlier answers stay as they are. `PRS` lists the PR numbers of the overview. Bodies come from the plan itself, never from a shell literal:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
DECISION="{approve|skip}"; PRS="{PR numbers}"
case "$DECISION" in approve|skip) ;; *) echo "Error: DECISION must be approve or skip" >&2; exit 1 ;; esac
for N in $PRS; do
  PLAN="$RUN_DIR/pr-$N/triage-plan.json"
  jq --arg d "$DECISION" \
    '.human |= map(if .decision == null then
       if $d == "skip" then .decision = "skip" | .body = null
       elif ((.draft // "") | length) > 0 then .decision = "approve"
         | .body = .draft
       else . end
     else . end)' \
    "$PLAN" > "$PLAN.tmp" && mv "$PLAN.tmp" "$PLAN"
  jq -r --arg n "$N" '.human[] | "#\($n) \(.comment_id) \(.decision // "undecided")"' "$PLAN"
done
```

It prints each comment's recorded decision; ask about any still `undecided` with the per-comment prompt.

A human comment left undecided (the step was stopped, or unattended mode) keeps `decision` null: apply does not answer it, and the summary lists it under "Needs attention".

### Triage Approve Pass

**Deferred mode only** (unattended mode applies the [Unattended Policy](#unattended-policy) and records no approval). After the decision step, including its human comment prompts, and before Apply, every PR whose plan will push or post anything is shown and answered on its own. `bulk-apply.sh triage` refuses a deferred-mode PR without a matching approval (`REFUSED approval`), so this pass cannot be skipped.

Go through the PRs decided `["apply"]` with status `analyzed`, `applying` or `partially-applied`, in state order, one at a time. Skip a PR whose `.approval.answer` is `approved` and whose `.approval.fingerprint` equals the plan's current fingerprint: the user already approved exactly this plan (a resumed run). Every other PR is asked, also when an earlier approval belongs to another fingerprint (the plan changed since). For each PR:

1. Render the preview from the plan (deterministic; it reads the plan, the trusted role and flags from the state, the replies an earlier attempt already posted, and the prepared commit from the worktree):

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"
python3 -B "$S/triage_preview.py" render --plan "$RUN_DIR/pr-$N/triage-plan.json" \
  --role "$("$S/bulk-state.sh" pr-get "$RUN_ID" "$N" '.triage_role // ""')" \
  --flags "$("$S/bulk-state.sh" pr-get "$RUN_ID" "$N" '(.flags // []) | join(" ")')" \
  --recorded "$("$S/bulk-state.sh" pr-get "$RUN_ID" "$N" 'if .triage_role == "reviewer" then (.actions.reviewer_replies // {}) else (.actions.replies // {}) end')" \
  --worktree "$RUN_DIR/pr-$N/wt" || exit 1
```

2. Read the printed `triage-preview.md` with your file-read tool and show it **in full as your own message text**, following [Showing Text to the User](#showing-text-to-the-user). Do not shorten, summarize or paraphrase a reply; the user decides on the exact words posted under their name. This preview is the one place besides the findings drill-down where you read a triage plan's content; drop it from your context before the next PR.
3. Ask one question about this PR only: **Approve** (push and post exactly what the preview shows), **Edit** (describe a change in plain words), **Skip** (nothing is pushed or posted for this PR), or **Stop (resume later)**. There is no "approve all" choice. When the question tool supports per-option previews, put the full preview text into the **Approve** option's preview as well.
4. Record the answer the moment it is given:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"; ANSWER="{approved|skipped}"
FP=$(python3 -B "$S/triage_preview.py" fingerprint --plan "$RUN_DIR/pr-$N/triage-plan.json") || exit 1
ANSWER="$ANSWER" FP="$FP" "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" \
  '.approval={answer: env.ANSWER, fingerprint: env.FP, at: (now | todate)}' >/dev/null
if [ "$ANSWER" = skipped ]; then "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.decision=["skip"]' >/dev/null; fi
echo "APPROVAL #$N $ANSWER $FP"
```

- **Approve**: record `approved`; Apply runs the PR.
- **Skip**: record `skipped`; the decision becomes `["skip"]` and Apply skips the PR (the threads stay open for the next run). A PR whose push or replies already started in an earlier attempt (status `applying` or `partially-applied`, with `.actions` recorded) keeps what was done; say so.
- **Edit**: change `$RUN_DIR/pr-<n>/triage-plan.json` with your file-write tool (never through a shell literal: the texts quote untrusted comments). Editable: the `body` text of a `.replies[]` entry or of a `.cc_review_threads[]` entry that already has a non-empty body, `resolve` from true to false on either, and dropping an author `.replies[]` reply by setting its `body` to `""` (its thread stays open and the next run sees it again). A human reply changes through its `.human[]` entry: `body` with `decision` `"edit"`, or `decision` `"skip"`. Not editable: a reply an earlier attempt already posted (an author reply's `comment_id` is a key of the run state's `.actions.replies`, a reviewer reply's `activity.activity_key` is a key of `.actions.reviewer_replies`; the preview lists it under **Already posted in an earlier attempt** because apply neither posts nor updates it, so edit it on GitHub directly), `prepared_commit` (Skip the PR to keep the commit unpushed), ids, paths, lines, `activity`, `outcome`, `stale_resolutions`, and `.resolution_summary` (its `summary_key` binds the body; Skip the PR to withhold it). Then re-render the preview, show it in full, and ask again.
- **Stop (resume later)**: the PRs answered so far keep their recorded answers. Leave the run in `deciding`, print the summary and how to continue (`--bulk --resume`), and stop. A resume asks only for the unanswered PRs and for plans that changed since their approval.

### Apply

For each PR with `["apply"]`, run the generic head check of [Apply](#apply) immediately before this block (`HEAD ok` only; the script pushes and posts), with the status set to `applying`:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
N="{N}"
export TRIAGE_STATE_FILE="$PROJECT_DIR/.cc-review/.triage-state.json"
# The user's answers to UNSETTLED lines, for example "102=posted 103=retry"
set --
for A in $(printf '%s' "${EARLIER_ATTEMPTS:-}"); do set -- "$@" --earlier-attempt "$A"; done
OUT=$("$S/bulk-apply.sh" triage "$RUN_ID" "$N" "$@" 2>"$RUN_DIR/pr-$N/apply.err"); RC=$?
echo "APPLY rc=$RC $OUT"
[ "$RC" -eq 0 ] || tail -n 1 "$RUN_DIR/pr-$N/apply.err"
STATUS=$("$S/bulk-state.sh" pr-get "$RUN_ID" "$N" .status)
if [ "$RC" -ne 0 ] && [ "$RC" -ne 75 ] && [ "$STATUS" = applying ]; then
  REASON="apply failed: $(tail -n 1 "$RUN_DIR/pr-$N/apply.err")" \
    "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.status="partially-applied"' '.reason=env.REASON' >/dev/null
  STATUS=partially-applied
fi
case "$STATUS" in
  actioned|stale|cannot-push|withheld)
    "$S/pr-worktree.sh" remove "$RUN_DIR/pr-$N/wt" && "$S/bulk-state.sh" pr-set "$RUN_ID" "$N" '.worktree=null' >/dev/null ;;
esac
echo "STATUS=$STATUS PUSHED=$("$S/bulk-state.sh" pr-get "$RUN_ID" "$N" '.actions.pushed_sha // "none"')"
```

The script itself records every sub-action (push, each reply, each resolution) and sets the final status:
- `REFUSED approval` (deferred mode): the PR has no approval of its current plan; nothing was pushed or posted. Run the [Approve Pass](#triage-approve-pass) for this PR (show the preview, ask, record), then run this block again only after **Approve**.
- `ACTIONED ...`: done. When it pushed, tell the user that their local branch of this PR (if they have one) is now behind the remote, and that CI was not checked (the summary suggests `/triage --pr <n>` for CI repair).
- Permission-denied reviewer resolutions are recorded as terminal skips, reported with the threads still open, and do not keep the run unfinished. `ACTIONED` may include these skips; the summary links any posted PR notification. Legacy plans never acquire an unapproved comment during resume.
- `UNSETTLED <key> <started_at>` (one line each before the result; `<key>` is a comment id, or `summary`): an earlier attempt may already have posted this reply or summary, but no matching comment was found. It was not posted, and its thread stays open. Deferred mode (`PARTIAL unsettled=<n>`): ask one single-select question per line: "An earlier attempt to reply to <link of the comment> at <started_at> may have gone through, but no matching reply was found. What should happen?" with **It is already there, do not post** (`<key>=posted`) and **Post it now** (`<key>=retry`), then run the block again with all answers in `EARLIER_ATTEMPTS`. Never answer on the user's behalf; without an answer the PR stays `partially-applied`. Unattended mode never asks: `WITHHELD unsettled=<n>` sets the PR to `withheld`, and the summary lists it under "Needs attention".
- `PARTIAL ...` (some replies, summaries or resolutions failed transiently), or a push or thread-read error: the PR is `partially-applied` and keeps its worktree; a resume retries only what is missing.
- `STALE` (the branch moved before the push, so nothing was pushed or posted; or it moved right after the push, so the fixes are pushed but no reply was posted) or `DENIED ...` (no push permission, for example a fork; the fixes are not pushed, the replies that do not depend on them are posted, and the PR is `cannot-push`): go to the next PR.
- `rc=75`: pause the run as in Rate Limits (the PR stays `applying`, so a resume applies it).

**Idea inbox.** When the run was started with `--idea-inbox <path>` and `BULK_MODE=deferred`, offer the single-PR Step 14 capture once, after all PRs are applied, over the deferred and rejected replies of the PRs that were applied (`jq '[.replies[] | select(.action == "deferred" or .action == "rejected")]'` on their plans). Unattended mode never offers it.

## Summary

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
# finished once it is not paused and every PR is finished for the run
echo "RUN_STATUS=$("$S/bulk-state.sh" finish "$RUN_ID")"
SUMMARY=$("$S/bulk-state.sh" summary "$RUN_ID") && cat "$SUMMARY"
```

Show the summary to the user (FR-034): every selected and excluded PR with its outcome and reason, kept worktrees, and links to posted reviews. Then, in plain words:
- the run is finished, or why it is not: PRs that failed (a resume retries them, up to 3 failed attempts per PR in all; a PR that failed 3 times stays failed and no longer keeps the run open, FR-028), a decision step that was stopped, or a pause for the rate limit, each with the command to continue (`--bulk --resume`; scheduled jobs: `--bulk --resume --unattended`). A paused run (status `paused`) always gets the line "GitHub rate limit reached; the run is paused. Continue later with `--bulk --resume` (scheduled jobs: `--bulk --resume --unattended`)."
- the state directory `.cc-review/bulk/<run-id>/` is kept (FR-032); cc-review never deletes it

## Resume

Reached from the [Unfinished-Run Check](#unfinished-run-check) with a run id: the given `RESUME_ID` (unknown ids already failed there with `Error: no unfinished <command> run '<id>'; unfinished runs: ...`), or the newest unfinished run of `BULK_COMMAND`, or the run the user chose to resume in deferred mode. With no unfinished run, that check already decided: unattended starts a new run with the flags given, deferred prints `No unfinished <command> run to resume.` and stops. Before printing `Resuming run <id>.`, print the recorded posting mode header as [Posting Mode](#posting-mode) describes (the first line of output). Keep it as `RUN_ID`.

A paused run (rate limit) and an interrupted run resume the same way.

**1. Validate the state and the flags (FR-029).** The run continues with its recorded selector, mode and options; only `--bulk`, the run id and an `--unattended` that matches the recorded mode may be given alongside `--resume`. Set `PER_PR_GIVEN` to the per-PR options the user passed (space-separated flag names, empty when none), `REQUESTED_MODE` to `BULK_MODE` as computed in Inputs, and `NON_INTERACTIVE=true` when this session cannot ask the user anything (a headless or scheduled run), otherwise `false`:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
# An invalid state file stops the resume and is never rewritten
"$S/bulk-state.sh" validate "$RUN_ID" >/dev/null || exit 1
EXTRA=""
extra() { EXTRA="${EXTRA:+$EXTRA }$1"; }
if [ "${ALL_OPEN_FLAG:-}" = true ]; then extra --all-open; fi
if [ "${SEARCH_GIVEN:-}" = true ]; then extra --search; fi
if [ -n "${LIMIT_FLAG:-}" ]; then extra --limit; fi
if [ "${NO_FIX:-}" = true ]; then extra --no-fix; fi
if [ -n "${CONFIG_FLAG:-}" ]; then extra --config; fi
if [ -n "${PROFILE_FLAG:-}" ]; then extra --profile; fi
if [ -n "${IDEA_INBOX_FLAG:-}" ]; then extra --idea-inbox; fi
if [ -n "${PER_PR_GIVEN:-}" ]; then extra "$PER_PR_GIVEN"; fi
if [ "${MARKERS_FLAG:-}" = true ]; then
  echo "Error: a resumed run keeps its recorded posting mode; remove --markers." >&2; exit 1
fi
if [ "${NO_MARKERS_FLAG:-}" = true ]; then
  echo "Error: a resumed run keeps its recorded posting mode; remove --no-markers." >&2; exit 1
fi
if [ -n "${PR_FLAG:-}" ]; then
  echo "Error: --bulk and --pr cannot be combined; --pr names a single PR" >&2; exit 1
fi
if [ -n "$EXTRA" ]; then
  echo "Error: --resume continues run $RUN_ID with its recorded options; remove $EXTRA" >&2; exit 1
fi
RECORDED_MODE=$(jq -r '.mode' "$RUN_DIR/state.json")
if [ "${REQUESTED_MODE:-deferred}" = unattended ] && [ "$RECORDED_MODE" = deferred ]; then
  echo "Error: run $RUN_ID was started in deferred mode" >&2; exit 1
fi
if [ "$RECORDED_MODE" = unattended ] && [ "${REQUESTED_MODE:-deferred}" != unattended ] && [ "${NON_INTERACTIVE:-false}" = true ]; then
  echo "Error: run $RUN_ID was started in unattended mode" >&2; exit 1
fi
echo "RESUME ok mode=$RECORDED_MODE options=$(jq -c '.options' "$RUN_DIR/state.json")"
```

Set `BULK_MODE` to the recorded mode (an unattended run resumes unattended, FR-025; when the user resumed it interactively without `--unattended`, say so in one line), and restore the per-PR options, `--no-fix`, `--config`, `--profile` and `--idea-inbox` from the recorded `options`.

**2. Re-read the heads and plan the resume.** Read the current head of every PR that is not finished, then let `resume-plan` apply the transition rules: an analysis is kept only at an unchanged head with its report, kept worktree and prepared commit still on disk; `analyzing` and `failed` PRs and moved heads are analyzed again (a PR that already failed 3 times is finished and stays `failed`, FR-028); `applying`, `partially-applied` and decided PRs are applied, with a remote at a recorded `pending_push` counted as pushed:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; RUN_DIR="$PROJECT_DIR/.cc-review/bulk/$RUN_ID"; cd "$PROJECT_DIR" || exit 1
HEADS="{}"
for N in $("$S/bulk-state.sh" open-prs "$RUN_ID"); do
  H=$("$S/pr-worktree.sh" head "$N" 2>"$RUN_DIR/refresh.err"); RC=$?
  if [ "$RC" -eq 75 ]; then "$S/bulk-state.sh" set-status "$RUN_ID" paused >/dev/null; echo "RATE_LIMITED"; exit 0; fi
  # An unreadable head stays unknown; the head check before apply catches a move
  if [ "$RC" -eq 0 ]; then HEADS=$(printf '%s' "$HEADS" | jq -c --arg n "$N" --arg h "$H" '.[$n] = $h'); fi
done
PLAN=$("$S/bulk-state.sh" resume-plan "$RUN_ID" "$HEADS") || exit 1
printf 'PLAN %s\n' "$PLAN"
jq -r '"STATUS \(.status)", "UNDECIDED \([.prs[] | select(.status == "analyzed" and .decision == null) | .number] | join(","))"' "$RUN_DIR/state.json"
```

`RATE_LIMITED`: the run is set to `paused` with its PRs as they were; go to Summary, which tells the user to resume later.

**3. Offer to cut the analysis short.** Only in deferred mode, and only when the plan's `reanalyze` list is not empty (the run stopped during its analysis). Unattended runs skip this step and continue with every PR. Ask the user, in plain words, naming the counts and, when `interrupted` is not null, that PR's number and title:

- **Continue the analysis** (default): analyze all `reanalyze` PRs, as below.
- **Finish #`<interrupted>`, then decide** (offered only when `interrupted` is not null): analyze that PR again, then go to the decision step.
- **Decide now**: go to the decision step with the PRs analyzed so far.

For the two shortcuts, every other pending PR becomes `not-analyzed`: finished for this run, nothing posted on it, so a later bulk run selects it again. Its leftover checkout is removed:

```bash
export CC_REVIEW_CORE_DIR="{CORE_DIR}"; PROJECT_DIR="{PROJECT_DIR}"; RUN_ID="{RUN_ID}"
S="$CC_REVIEW_CORE_DIR/scripts"; cd "$PROJECT_DIR" || exit 1
# KEEP is the interrupted PR for "Finish #<n>, then decide", empty for "Decide now"
KEEP="{KEEP}"
if [ -n "$KEEP" ]; then
  "$S/bulk-state.sh" cut-short "$RUN_ID" "$KEEP"
else
  "$S/bulk-state.sh" cut-short "$RUN_ID"
fi
```

Tell the user how many PRs were left for a later run (`OK not-analyzed=<n>`). When nothing is left to analyze or decide (for example "Decide now" before any PR was analyzed), go straight to Summary.

**4. Continue.** Tell the user in one line how many PRs are analyzed again, wait for a decision, and are applied. Then run the normal flow from [Analysis Loop](#analysis-loop) on: the analysis loop handles the `reanalyze` PRs (they are `pending` now), the [Pre-Decision Refresh](#pre-decision-refresh) and [Decision Step](#decision-step) cover the undecided analyzed PRs (only undecided PRs are offered; actioned PRs are never decided again), and [Apply](#apply) takes the `apply` list together with the new decisions. Skip each part that has nothing to do.

**Nothing is done twice (FR-028).** Every completed sub-action has its id in the state and is skipped: `bulk-apply.sh` skips recorded pushes, replies and resolutions, and the posting step is skipped when `review_id` is recorded. Thread actions without a review have no `review_id`: once they are all done, `.actions.thread_actions_done` is recorded and the Prepare, Approve and Post passes skip the PR; a Post pass interrupted during them runs the check again and performs only the replies, resolutions and PR comments not yet recorded. A continuation reply or PR conversation comment (Follow-up Continuity, `review.md` 7.5l2) is recorded the moment it is posted (`reply`, or `pr_comment <source_id> <comment id>`), and its block first asks the local record and looks for its text in the thread or the PR conversation, so a comment that was posted before the record was written is found (`FOUND`) instead of posted again. Before posting a review that is not recorded, `post-review.sh` asks the local record, looks for this run's review on the PR and reports that review instead (`FOUND`); `bulk-apply.sh marker` does the same for the no-findings review, and `bulk-apply.sh triage` for every reply and summary. A fix push already recorded (`.actions.pushed_sha`) skips the fix rounds.

**Drafts and approvals survive a resume (FR-019, FR-019a).** The drafting worker reuses `$PR_DIR/post` when its `draft.json` inputs key (expected head, findings to post, run facts) is unchanged, so the fingerprint of an approved draft stays the same; it drafts again only when the draft is missing or its inputs changed. The Approve pass skips a PR whose recorded `.approval.fingerprint` equals `.draft.fingerprint` and asks again when the draft changed since approval, and the Post pass posts only such a matching approval. Triage approvals work the same way: `.approval.fingerprint` hashes the whole `triage-plan.json` (`triage_preview.py fingerprint`), the triage Approve Pass skips a PR whose plan is unchanged since approval, and `bulk-apply.sh triage` acts only on such a matching approval.
