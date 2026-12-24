#!/usr/bin/env bash
# triage-state.sh - The handled review threads of a pull request
#
# Usage:
#   triage-state.sh init <pr>                         INIT pr=<pr> recorded=<threads>
#   triage-state.sh get <pr> <comment_id>             JSON (handledAt, action, ourReplyId,
#                                                     resolved) or NOT_FOUND
#   triage-state.sh set <pr> <comment_id> <action> <reply_id>
#   triage-state.sh resolved <pr> <comment_id>        the thread was resolved on GitHub
#   triage-state.sh may-resolve <pr> <comment_id>     YES, or NO and exit 1: a thread without a
#                                                     recorded reply is never resolved
#   triage-state.sh list-unhandled <pr> <comment_ids_json>
#   triage-state.sh settle <pr> <threads_file>        after an interruption: looks for replies that
#                                                     may have been posted; one line per thread,
#                                                     FOUND <comment_id> <reply_id> or
#                                                     UNSETTLED <comment_id> <started_at>
#   triage-state.sh answer <pr> <comment_id> posted|retry   the user's answer to UNSETTLED
#
# <comment_id> is the REST database id of the thread's first comment.
#
# The state is in the local record of the repository and login (local_record.py), shared by
# every clone and worktree. TRIAGE_REPOSITORY (owner/name) and TRIAGE_USER name them; without
# them gh is asked. TRIAGE_STATE_FILE (default .cc-review/.triage-state.json) is the file in
# which earlier versions kept the state: it is read once, and never written.

set -euo pipefail

SCRIPT_DIR="$(CDPATH='' cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
STATE_FILE="${TRIAGE_STATE_FILE:-.cc-review/.triage-state.json}"

usage() {
  echo "Usage: triage-state.sh {init <pr>|get <pr> <comment_id>|set <pr> <comment_id> <action> <reply_id>|resolved <pr> <comment_id>|may-resolve <pr> <comment_id>|list-unhandled <pr> <comment_ids_json>|settle <pr> <threads_file>|answer <pr> <comment_id> posted|retry}" >&2
  exit 2
}

record() {
  local subcommand="$1"
  shift
  python3 -B "$SCRIPT_DIR/local_record.py" "$subcommand" --repo "$REPOSITORY" --user "$LOGIN" --pr "$PR" "$@"
}

threads() {
  record thread-state --import-file "$STATE_FILE"
}

[ $# -ge 2 ] || usage
COMMAND="$1" PR="$2"
shift 2
[[ "$PR" =~ ^[1-9][0-9]*$ ]] || { echo "ERROR: pr must be a positive integer" >&2; exit 2; }
case "$COMMAND:$#" in
  init:0|get:1|set:3|resolved:1|may-resolve:1|list-unhandled:1|settle:1|answer:2) ;;
  *) usage ;;
esac
for value in "$@"; do
  [ -n "$value" ] || { echo "ERROR: all arguments must be non-empty" >&2; exit 2; }
done
REPOSITORY="${TRIAGE_REPOSITORY:-$(gh repo view --json nameWithOwner -q .nameWithOwner)}"
LOGIN="${TRIAGE_USER:-$(gh api user -q .login)}"

case "$COMMAND" in
  init)
    STATE=$(threads)
    WARNING=$(printf '%s' "$STATE" | jq -r '.warning // ""')
    [ -z "$WARNING" ] || echo "Warning: $WARNING" >&2
    echo "INIT pr=$PR recorded=$(printf '%s' "$STATE" | jq '.threads | length')" ;;
  get)
    threads | jq -r --arg c "$1" '.threads[$c] | if . == null then "NOT_FOUND"
      else {handledAt: .handled_at, action, ourReplyId: (.reply_ids | last), resolved} | tojson end' ;;
  set)
    # An action without a reply (skipped) passes a word such as "none" as the reply id
    case "$3" in
      user-confirmed) set -- "$1" "$2" --reply-id "$3" ;;
      *[!0-9]*) set -- "$1" "$2" ;;
      *) set -- "$1" "$2" --reply-id "$3" ;;
    esac
    ROOT="$1" ACTION="$2"
    shift 2
    record put-thread --root "$ROOT" --action "$ACTION" --import-file "$STATE_FILE" "$@" >/dev/null
    echo "SET pr=$PR comment=$ROOT action=$ACTION" ;;
  resolved)
    record put-thread --root "$1" --resolved --import-file "$STATE_FILE" >/dev/null
    echo "RESOLVED pr=$PR comment=$1" ;;
  may-resolve)
    if threads | jq -e --arg c "$1" '(.threads[$c].reply_ids // []) | length > 0' >/dev/null; then
      echo YES
    else
      echo NO
      exit 1
    fi ;;
  list-unhandled)
    printf '%s' "$1" | jq empty 2>/dev/null || { echo "ERROR: comment_ids_json is not valid JSON" >&2; exit 1; }
    threads | jq --argjson ids "$1" '.threads as $t | [$ids[] | select($t[tostring] == null)]' ;;
  settle)
    record settle-threads --threads-file "$1" | jq -r '
      (.settled[] | "FOUND \(.root) \(.post_id)"), (.unsettled[] | "UNSETTLED \(.root) \(.started_at)")' ;;
  answer)
    case "$2" in posted|retry) ;; *) usage ;; esac
    record answer-thread --root "$1" --answer "$2" >/dev/null
    echo "ANSWER pr=$PR comment=$1 $2" ;;
esac
