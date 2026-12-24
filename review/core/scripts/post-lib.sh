#!/usr/bin/env bash
# post-lib.sh - The post-once protocol of post-review.sh and post-once.sh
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
