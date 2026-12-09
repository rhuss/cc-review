# Quickstart: validating the reply command

## Prerequisites

- Python 3.9+, `jq`, `yq`, and `gh` authenticated for the test repository.
- A scratch repository you own with Discussions enabled (for the live checks), for example `you/reply-sandbox`, holding one open issue, one open pull request, and one Discussion with a top-level comment and one nested reply.
- cc-review installed from this branch (`make install` or the harness's local plugin install).

## 1. Automated checks (no network)

```bash
python3 -B tests/test_reply.py          # script: targets, bounds, change detection, posting, duplicates
python3 -B tests/test_inbox_report.py   # tour contract incl. Reply
python3 -B tests/test_assessment.py     # renderer --output and ~~~ fence protection
bash tests/run.sh                       # full suite, shim checks, extension registration
```

Expected: all pass. `tests/test_reply.py` uses a fake `gh` on `PATH`, so no request leaves the machine.

## 2. Direct reply (US1)

1. `reply issue#1 --repo you/reply-sandbox`: the assistant shows a full draft headed by `Posting to you/reply-sandbox issue #1 "<title>"`. Nothing is posted yet.
2. Ask for one change; the full revised draft appears again.
3. Approve with "yes, but a bit shorter": one comment appears; the result shows its link and the posted text in full.
4. Repeat on `pr#2` and on the Discussion's nested reply URL; the Discussion reply appears under the top-level comment, and the approval line said so.
5. Run `reply 1` (no type) and a `.../pull/2/files#r...` URL: both are refused with the accepted forms or a pointer to `triage`.

## 3. Thread changed before posting (FR-011)

1. Start `reply issue#1 --repo you/reply-sandbox`, let it draft, and before approving add a comment from a second account.
2. Approve: nothing is posted; the new comment is shown with Revise / Post anyway / Abandon.
3. Choose Post anyway: exactly one comment is posted.
4. Repeat, but add a label instead of a comment: the post goes through without a stop.

## 4. Tour (US2)

1. `inbox --repo you/reply-sandbox`, accept the tour, record Reply on the Discussion and the issue, and review plus Reply on the PR.
2. Confirm: the three replies run first, one by one, then the bulk review.
3. Run `inbox --repo you/reply-sandbox` from outside any checkout: only Reply and skip are offered.

## 5. `issue` hand-off (US3)

1. `issue 1 --repo you/reply-sandbox`, let it finish with a final draft, accept "Post this reply with `reply`".
2. `reply` shows the identical draft (reply and assessment section); approve unchanged; the posted comment equals the shown draft.
3. With `--unattended`, no hand-off is offered (unattended posting stays as before).

## 6. Clean-up check

After each run: `ls -d "${TMPDIR:-/tmp}"/cc-review-reply.*` lists nothing, and `git status` in the invoking checkout is unchanged.
