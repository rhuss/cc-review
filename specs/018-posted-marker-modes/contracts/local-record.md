# Contract: Local Record

Schema and transitions: [data-model.md](../data-model.md).

## Location

```text
${XDG_STATE_HOME:-~/.local/state}/cc-review/records/<host>/<owner>/<name>/<login>.json
${XDG_STATE_HOME:-~/.local/state}/cc-review/records/<host>/<owner>/<name>/<login>.json.lock
```

- `<owner>` and `<name>` are lowercased; `<host>` is `github.com` unless `gh` reports another host.
- `CC_REVIEW_RECORD_FILE` overrides the full path (tests only).
- Directories 0700, file 0600. Writes: `flock` on the `.lock` file, mkstemp in the same directory, write, fsync, `os.replace`, fsync of the directory.
- Nothing is pruned. Deleting the file loses: recognition of earlier posts, assessments and reviews on this machine (falls back to markers and authorship), incremental reviews, and duplicate protection for unsettled attempts.

## Python API (`local_record.py`)

```text
open_record(host, repository, user) -> Record          never raises for a damaged file; Record.warning is set
Record.warning -> str | None                            "Local record for <owner>/<name> is unreadable; continuing without it."
Record.begin(item, surface, body, *, target=None, command, run_id, mode) -> Attempt
Record.finish(attempt, *, post_id, url, posted_at=None) -> Post
Record.open_attempts(item=None, surface=None) -> [Attempt]
Record.settle(attempt, comments) -> Post | None         comments: [{id, url, author, createdAt, body}]; matches author == user,
                                                        createdAt >= attempt.started_at - 120 s (CLOCK_ALLOWANCE), same normalized
                                                        body hash; None means unsettled: the caller asks (interactive) or skips
                                                        and reports (unattended), FR-010
Record.settle_by_user(attempt, *, post_id=None, url=None) -> Post   the user said the earlier attempt was posted (settled_by=user)
Record.retry(attempt) -> Attempt                        the user chose to post again: same attempt_id, new started_at
Record.posted(item, surface, body) -> Post | None       a recorded post with the same body hash on the same item and surface
Record.put_assessment(number, assessment, *, label, fingerprint, comment_url, command, run_id, mode)
Record.assessment(number) -> Assessment | None
```

Phase 2 adds `put_review(pr, ReviewRecord)`, `reviews(pr)`, `latest_review(pr)` and `claim(...)` (see CLI); phase 3 adds `thread_state(pr)`, `put_thread(pr, root_id, ...)` and `summary(pr)`, `put_summary(pr, ...)`.

`settle` and `posted` never call GitHub; callers pass the comments they already fetched. The normalization is the one `reply.py prepare_body` applies before posting (CRLF to LF, leading blank lines and trailing whitespace stripped).

## CLI (for Bash callers, used from phase 2)

```text
python3 -B <core>/scripts/local_record.py <subcommand> --repo owner/name --user <login> [--host github.com] ...
  show                                          the record as JSON (debugging)
  begin  --item pr/12 --surface review --body-file F --command review --run-id R --mode markers
  finish --attempt-id A --post-id P --url U [--posted-at T]
  settle --attempt-id A --comments-file F       comments JSON as in the API
  open-attempts [--item I] [--surface S]
  abandon --attempt-id A                        the post provably never happened (GitHub refused it)
  claim  <options of begin> [--target T] [--comments-file F] [--earlier-attempt posted|retry] [--check] [--review-file F] [--activity K]
  put-review --pr N --review-file F             F holds one ReviewRecord
  latest-review --pr N
  thread-state --pr N [--import-file F]         handled threads; F is .cc-review/.triage-state.json of an earlier version, read once
  put-thread --pr N --root ID [--action A] [--reply-id R]... [--handled-at T] [--resolved] [--import-file F]
  settle-threads --pr N --threads-file F        looks for interrupted triage replies among the fetched threads
  answer-thread --pr N --root ID --answer posted|retry
  summary --pr N
  put-summary --pr N --summary-key K --comment-id C [--posted-at T]
```

`claim` answers "may this be posted now?" in one step, so every Bash caller follows the same protocol. Its `result` is `posted` (the record or the comments show the post), `confirmed` (the user said an earlier attempt is on GitHub), `unsettled` (an earlier attempt may have gone through: ask, or skip and report, FR-010), `claimed` (an attempt was opened) or, with `--check`, `free`. A post counts as done when the same run made it for the same target, or when the same text is recorded for the same target; the target of a review is the reviewed commit, and its text goes without the review line. Every open attempt at the same target must be settled first, whatever its run or text; an attempt at another commit is another review. A comment that is already recorded never settles another attempt. `--activity` is the reviewer activity key a thread reply answers: a reply of any run to the same activity counts as done. The same text of another run does not count once somebody else commented in the thread after it. `--review-file` holds what the review covers (a ReviewRecord without `review_id` and `submitted_at`); it stays on the attempt and is stored under `reviews` when the attempt becomes a post, whoever settles it. Comments files take the rows of the API or the nodes that the fetch functions of `platform.sh` return.

Each subcommand prints one JSON line. Exit codes: 0 ok; 1 error; 2 usage; 4 busy (another run opened an attempt for the same post less than 30 minutes ago, or another process holds the lock past 10 seconds). A damaged record adds `"warning": "..."` to the line and continues.

## Callers

| Phase | Caller | Uses |
|---|---|---|
| 1 | `issue_bulk.py post` | `begin` before the POST, `finish` after it; `settle` on a resumed item with comments from the recheck (now with `createdAt`, `databaseId`); `put_assessment` when an assessment is posted; `assessment` in `classify` |
| 1 | `reply.py post` | `posted` and `open_attempts`/`settle` before posting; `begin`/`finish` around the mutation; `put_assessment` for a hand-off from `issue` |
| 1 | `ci.py prepare/finish` (local runs only) | `assessment` with fingerprint for "already assessed"; `begin`/`finish`/`put_assessment` for the post |
| 2 | `post-review.sh`, `bulk-apply.sh marker`, `post-once.sh` (`review.md` continuation replies and PR comments), all through `post-lib.sh` | CLI `claim` with `--review-file` (written by `review_scope.py record`)/`finish`/`abandon` |
| 2 | `review_scope.py prepare` | `settle_reviews`, `reviews` |
| 2 | `pr_actions.py`, `inbox.py` | `reviews(pr, fetched)`, which also finds interrupted reviews and changes nothing |
| 3 | `bulk-apply.sh`, `triage.md`, `reviewer_summary.py`, `reviewer_activity.py` | threads and summaries |
