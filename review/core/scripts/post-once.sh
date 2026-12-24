#!/usr/bin/env bash
# post-once.sh - Post one approved thread reply or PR conversation comment, once
#
# Usage:
#   post-once.sh thread-reply --thread <thread node id> <options>
#   post-once.sh pr-comment [--source <id>] <options>
#
# Options: --owner <o> --repo <r> --pr <n> --user <login> --command <c>
#          --run-id <id> --mode marker-free|markers --body-file <file>
#          [--old-marker <text>] [--earlier-attempt posted|retry] [--check]
#          [--activity <key>]
#
# The body is posted as it is. Whether it is already on the PR is decided by the
# local record and by the text of the user's own comments (post-lib.sh);
# --source is the discussion a PR comment continues: one comment per run and
# source. --old-marker recognizes a post that an earlier version of cc-review
# marked with this hidden text. --activity names the reviewer activity that a
# reply answers: another run's reply to the same activity counts as this one. --check posts nothing: it answers FREE when
# nothing speaks against posting.
#
# Stdout is exactly one result line (<root> is the root comment id of the
# thread, only for thread-reply):
#   POSTED <id> [<root>]      posted now
#   FOUND <id> [<root>]       already there; nothing was posted
#   CONFIRMED <time> [<root>] the user said that the attempt started at <time> is there
#   UNSETTLED <time>          an attempt started at <time> may have gone through, but no
#                             matching comment was found; nothing was posted. Ask the
#                             user and run again with --earlier-attempt, or skip and report
#   FREE                      only with --check
#   FAILED <message>
# Exit codes: 0 POSTED, FOUND, CONFIRMED, FREE; 1 UNSETTLED and FAILED; 2 usage error;
# 75 hosting-service rate limit (stderr "Error: RATE_LIMITED").
#
# CC_REVIEW_POST_RECHECK_DELAY (default 20): seconds to wait after an unclear
# answer before looking for the post.

set -euo pipefail

SCRIPT_DIR="$(CDPATH='' cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
RECHECK_DELAY="${CC_REVIEW_POST_RECHECK_DELAY:-20}"

usage() {
  echo "Usage: post-once.sh thread-reply|pr-comment --owner <o> --repo <r> --pr <n> --user <login> --command <c> --run-id <id> --mode marker-free|markers --body-file <file> [--thread <id>] [--source <id>] [--old-marker <text>] [--earlier-attempt posted|retry] [--activity <key>] [--check]" >&2
  exit 2
}

KIND="${1:-}"
case "$KIND" in thread-reply|pr-comment) shift ;; *) usage ;; esac
OWNER="" REPO="" PR="" GH_LOGIN="" COMMAND="" RUN_ID="" MODE="" BODY_FILE="" THREAD="" SOURCE="" OLD_MARKER="" EARLIER="" CHECK="" ACTIVITY=""
while [ $# -gt 0 ]; do
  if [ "$1" = --check ]; then CHECK=--check; shift; continue; fi
  [ $# -ge 2 ] || usage
  case "$1" in
    --owner) OWNER="$2" ;;
    --repo) REPO="$2" ;;
    --pr) PR="$2" ;;
    --user) GH_LOGIN="$2" ;;
    --command) COMMAND="$2" ;;
    --run-id) RUN_ID="$2" ;;
    --mode) MODE="$2" ;;
    --body-file) BODY_FILE="$2" ;;
    --thread) THREAD="$2" ;;
    --source) SOURCE="$2" ;;
    --activity) ACTIVITY="$2" ;;
    --old-marker) OLD_MARKER="$2" ;;
    --earlier-attempt) EARLIER="$2" ;;
    *) usage ;;
  esac
  shift 2
done
for value in "$OWNER" "$REPO" "$PR" "$GH_LOGIN" "$COMMAND" "$RUN_ID" "$BODY_FILE"; do
  [ -n "$value" ] || usage
done
[[ "$PR" =~ ^[0-9]+$ ]] || usage
case "$MODE" in marker-free|markers) ;; *) usage ;; esac
case "$EARLIER" in ""|posted|retry) ;; *) usage ;; esac
[ "$KIND" = pr-comment ] || [ -n "$THREAD" ] || usage
[ -s "$BODY_FILE" ] || { echo "Error: $BODY_FILE is missing or empty" >&2; exit 2; }

T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
# shellcheck source=rate-limit.sh
. "$SCRIPT_DIR/rate-limit.sh"
# shellcheck source=platform.sh
. "$SCRIPT_DIR/platform.sh"
# shellcheck source=post-lib.sh
. "$SCRIPT_DIR/post-lib.sh"

ROOT=""

# result <word> <value>: the result line, with the thread's root for a reply
result() {
  echo "$1 $2${ROOT:+ $ROOT}"
}

fail() {
  echo "FAILED $1"
  exit 1
}

# read_comments: the comments among which this post would be, in $T/comments.json
read_comments() {
  if [ "$KIND" = pr-comment ]; then
    try "$T/read.err" fetch_issue_comments "$OWNER" "$REPO" "$PR" > "$T/comments.json"
    return
  fi
  # Another thread that could not be read completely does not matter here
  try "$T/read.err" fetch_pr_threads "$PR" "$OWNER" "$REPO" > "$T/threads.json" \
    || jq -e --arg t "$THREAD" 'any(.[]; .id == $t and .comments.pageInfo.hasNextPage != true)' \
      "$T/threads.json" >/dev/null 2>&1 || return 1
  jq --arg t "$THREAD" '[.[] | select(.id == $t) | .comments.nodes[]]' "$T/threads.json" > "$T/comments.json"
}

# claim_args: what this post is, for the record
CLAIM_ARGS=()
claim_args() {
  CLAIM_ARGS=(--item "pr/$PR" --surface "$KIND" --body-file "$BODY_FILE" --command "$COMMAND" --run-id "$RUN_ID" --mode "$MODE")
  if [ "$KIND" = thread-reply ]; then CLAIM_ARGS+=(--target "$ROOT"); elif [ -n "$SOURCE" ]; then CLAIM_ARGS+=(--target "$SOURCE"); fi
  [ -z "$ACTIVITY" ] || CLAIM_ARGS+=(--activity "$ACTIVITY")
}

# lookup: asks the record and opens the attempt; prints the result line and exits
# when nothing may be posted
lookup() {
  claim "$T/comments.json" "${CLAIM_ARGS[@]}" ${EARLIER:+--earlier-attempt "$EARLIER"} $CHECK || fail "$(cat "$T/claim.err")"
  case "$(claimed result)" in
    posted) result FOUND "$(claimed post_id)"; exit 0 ;;
    confirmed) result CONFIRMED "$(claimed started_at)"; exit 0 ;;
    unsettled) echo "UNSETTLED $(claimed started_at)"; exit 1 ;;
    free) echo FREE; exit 0 ;;
  esac
}

read_comments || fail "the conversation could not be read: $(last_line "$T/read.err")"
if [ "$KIND" = thread-reply ]; then
  ROOT=$(jq -r '.[0].databaseId // empty' "$T/comments.json")
  [ -n "$ROOT" ] || fail "thread $THREAD is not on the PR"
fi
if [ -n "$OLD_MARKER" ]; then
  found=$(jq -r --arg u "$GH_LOGIN" --arg m "$OLD_MARKER" \
    'first(.[] | select(.author.login == $u and ((.body // "") | contains($m))) | .databaseId) // empty' "$T/comments.json")
  if [ -n "$found" ]; then result FOUND "$found"; exit 0; fi
fi
claim_args
lookup
ATTEMPT=$(claimed attempt_id)

rc=0
if [ "$KIND" = thread-reply ]; then
  post_reply "$PR" "$ROOT" "$(cat "$BODY_FILE")" > "$T/out" 2>"$T/err" || rc=$?
  anchor=discussion_r
else
  jq -n --rawfile b "$BODY_FILE" '{body: $b}' > "$T/payload.json"
  post_pr_comment "$OWNER" "$REPO" "$PR" "$T/payload.json" > "$T/out" 2>"$T/err" || rc=$?
  anchor=issuecomment-
fi
id=$(tr -d '[:space:]' < "$T/out")
if [ "$rc" -eq 0 ] && [[ "$id" =~ ^[0-9]+$ ]]; then
  record_cli finish --attempt-id "$ATTEMPT" --post-id "$id" \
    --url "https://github.com/$OWNER/$REPO/pull/$PR#$anchor$id" >/dev/null \
    || echo "Warning: comment $id was posted, but the local record could not be written" >&2
  result POSTED "$id"
  exit 0
fi
if [ "$rc" -ne 0 ] && refused "$T/out" "$T/err"; then
  record_cli abandon --attempt-id "$ATTEMPT" >/dev/null || true
  if rate_limited "$T/out" "$T/err"; then echo "Error: RATE_LIMITED" >&2; exit 75; fi
  fail "$(last_line "$T/out" "$T/err")"
fi
# The answer does not say whether the post exists: look for it once
message=$(last_line "$T/out" "$T/err")
sleep "$RECHECK_DELAY"
if ( read_comments ) 2>/dev/null && claim "$T/comments.json" "${CLAIM_ARGS[@]}" --check \
    && [ "$(claimed result)" = posted ]; then
  result FOUND "$(claimed post_id)"
  exit 0
fi
fail "${message:-GitHub returned no comment id}"
