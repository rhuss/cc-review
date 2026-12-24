#!/usr/bin/env bash
# post-lib.sh - The post-once protocol of post-review.sh, post-once.sh and bulk-apply.sh
#
# Sourced under bash with OWNER, REPO, GH_LOGIN and T (a temporary directory)
# set. Every post goes through the local record (local_record.py): an attempt is
# opened before the network call and closed after it, so a retry, a resumed run
# or an answer that never arrived does not post twice, with or without markers.
#
#   record_cli <subcommand> <args...>  local_record.py for this repository and login
#   claim <comments file> <args...>    writes the answer to $T/claim.json. Returns 0,
#                                      or 1 with a one-line reason in $T/claim.err
#   claimed <field>                    a field of the last answer ("" when absent)
#   refused <file>...                  true when the output proves that GitHub did not
#                                      create anything (an HTTP 4xx answer, or gh
#                                      without a login); a timeout, a 5xx answer or a
#                                      lost connection proves nothing
#   last_line <file>...                the last non-empty line of the files
#
# For reviews, with PR, MARKER (the run id of this review), EXPECTED (the reviewed
# commit) and MODE set as well, after platform.sh and rate-limit.sh:
#
#   find_marker, claim_review, posted_review, find_posted, review_covers
#   (described at each function)

record_cli() {
  local subcommand="$1"
  shift
  python3 -B "$SCRIPT_DIR/local_record.py" "$subcommand" --repo "$OWNER/$REPO" --user "$GH_LOGIN" "$@"
}

claim() {
  local comments="$1"
  shift
  record_cli claim --comments-file "$comments" "$@" > "$T/claim.json" 2>"$T/claim.err" && return 0
  sed 's/^Error: //' "$T/claim.err" | awk 'NF { line = $0 } END { print substr(line, 1, 300) }' > "$T/claim.line"
  cp "$T/claim.line" "$T/claim.err"
  return 1
}

claimed() {
  jq -r --arg f "$1" '.[$f] // ""' "$T/claim.json"
}

refused() {
  ! grep -qE 'HTTP 5[0-9][0-9]' "$@" || return 1
  grep -qiE 'HTTP 4[0-9][0-9]|gh auth login|authentication (failed|required)|API rate limit|secondary rate limit' "$@"
}

# last_line <file>...: the last non-empty line of the files, on one line
last_line() {
  cat "$@" 2>/dev/null | awk 'NF { line = $0 } END { print substr(line, 1, 200) }'
}

# This run's review line: the bare line of earlier versions, or the line with the range
HAS_MARKER='def marked($run): any((. // "") | split("\n")[]; sub("^\\s+"; "") | sub("\\s+$"; "")
  | startswith("<!-- cc-review:run-id:" + $run + " ") and endswith("-->"));
'

# find_marker: writes the id of a review by --user of the reviewed commit carrying
# this run's marker line (empty when none) to $T/found; fails when the reviews
# cannot be read. Another author's review with the marker is not this run's
# review, and one of another commit is an earlier review.
find_marker() {
  if ! try "$T/reviews.err" fetch_reviews "$OWNER" "$REPO" "$PR" > "$T/current/reviews.json"; then
    return 1
  fi
  jq -r --arg run "$MARKER" --arg user "$GH_LOGIN" --arg commit "$EXPECTED" \
    "$HAS_MARKER"'[.[] | select((.author.login // "") == $user and (.commit.oid // $commit) == $commit)
       | select(.body | marked($run))] | first | .databaseId // empty' \
    "$T/current/reviews.json" > "$T/found"
}

# claim_review [--check]: asks the local record about this review ($T/claim.json);
# the user's reviews at the reviewed commit are the ones it could be. The attempt
# keeps what the review covers ($T/covers.json of review_covers, when there).
claim_review() {
  set -- "$@" --item "pr/$PR" --surface review --target "$EXPECTED" \
    --body-file "$T/body.md" --command review --run-id "$MARKER" --mode "$MODE"
  [ ! -s "$T/covers.json" ] || set -- "$@" --review-file "$T/covers.json"
  claim "$T/current/reviews.json" "$@" ${EARLIER:+--earlier-attempt "$EARLIER"}
}

# posted_review: prints the result line and returns 0 when the review is on the PR
# (this run's review line, the local record, or the user's word), 1 when not.
# Sets REVIEW_ID ("" for CONFIRMED).
posted_review() {
  REVIEW_ID=""
  if [ -s "$T/found" ]; then
    REVIEW_ID=$(cat "$T/found")
    # The review line is there although the text differs: that settles the attempt
    if [ "$(claimed result)" = unsettled ] && [ "$(claimed run_id)" = "$MARKER" ]; then
      record_cli finish --attempt-id "$(claimed attempt_id)" --post-id "$REVIEW_ID" \
        --url "https://github.com/$OWNER/$REPO/pull/$PR#pullrequestreview-$REVIEW_ID" >/dev/null 2>&1 || true
    fi
    echo "FOUND $REVIEW_ID"
    return
  fi
  case "$(claimed result)" in
    posted) REVIEW_ID=$(claimed post_id); echo "FOUND $REVIEW_ID" ;;
    confirmed) echo "CONFIRMED $(claimed started_at)" ;;
    *) return 1 ;;
  esac
}

# find_posted: after an unclear answer, looks for the review once. A rate limit
# in this search leaves the answer unclear, like not finding the review.
find_posted() {
  ( find_marker ) 2>/dev/null && claim_review --check
}

# review_covers <completion.json>: writes what this review covers to $T/covers.json,
# for the range of the next follow-up. The review is posted either way, so a
# failure only warns: the next run then reviews the whole pull request.
review_covers() {
  local completion="$1"
  [ -f "$completion" ] || { completion="$T/no-completion.json"; printf 'null\n' > "$completion"; }
  if ! jq -n --slurpfile c "$completion" --arg repo "$OWNER/$REPO" --arg user "$GH_LOGIN" --argjson pr "$PR" \
      --arg run "$MARKER" --arg head "$EXPECTED" --arg mode "$MODE" \
      '{completion:$c[0],identity:{host:"github.com",repository:$repo,user:$user,pr:$pr},run_id:$run,head_oid:$head,
        posting_mode:$mode}' > "$T/record-input.json" \
    || ! python3 -B "$SCRIPT_DIR/review_scope.py" record --input "$T/record-input.json" > "$T/covers.json" 2>"$T/record.err"; then
    : > "$T/covers.json"
    echo "Warning: what this review covers cannot be recorded: $(last_line "$T/record.err")" >&2
  fi
}
