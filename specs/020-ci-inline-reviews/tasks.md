# Tasks: CI Inline Reviews

**Input**: [spec.md](spec.md), [plan.md](plan.md), [contracts/review-publishing.md](contracts/review-publishing.md)

## Foundation

- [ ] T001 Share right-side hunk parsing in `review/core/scripts/diff_hunks.py` and delegate the existing local GitHub adapter in `review/core/scripts/platform.sh`. Cover local range compatibility, renamed paths, deleted rows, single-line hunks and range edge cases in `tests/test_diff_hunks.py`.

## User Story 1

- [ ] T002 [US1] Validate structured findings and render one CI review with inline and fallback findings, a deterministic limit, and the check footer. Update the proposal prompt and schema in `review/core/scripts/ci.py`; keep sticky status and existing reviews compatible. In `tests/test_ci.py`, check the proposal schema and real publisher payload for malformed input, findings on a different operation, an empty array, mixed anchors, and 51 eligible findings with an important one retained.

## User Story 2

- [ ] T003 [US2] Verify prior CI thread identity and current patch evidence before linking to the thread in `review/core/scripts/ci.py`. Exclude own threads from automatic triage eligibility and mutations. In `tests/test_ci.py`, cover a verified match and uncertain, changed, resolved, and foreign thread candidates.

## User Story 3

- [ ] T004 [US3] Reconcile a failed review submission and handle confirmed anchor errors with bounded fallback in `review/core/scripts/ci.py`. In `tests/test_ci.py`, cover lost-success and unconfirmed responses, same-head deduplication, explicit anchor rejection, generic rejection without a second write, and a fresh open-PR/head check before either submission.

## Documentation and Gates

- [ ] T005 Update `review/core/commands/unattended.md`, `docs/guide/docs/using/ci.md` and `docs/markers.md`. Run the focused tests, `make test`, `make validate`, and `git diff --check`.

## Dependencies

T001 precedes T002. T002 precedes the follow-up and retry tasks because they depend on the review payload. Verify each story independently using the fixtures described in [quickstart.md](quickstart.md).

## Interfaces

- The shared parser exposes right-side hunk records for an individual patch and a full-diff CLI that emits the existing path-to-ranges JSON for local review.
- The CI proposal accepts optional `findings`. Each finding has severity and body plus optional path, line, start line, earlier thread ID and literal current evidence. The coordinator translates it into GitHub's review body and inline comment array.
- Reconciliation uses the existing bot, head and result identity in GitHub review history. A confirmed anchor error can change the payload for one new attempt. An indeterminate failure only permits reconciliation.

All tasks preserve existing evidence bounds, CI timing, and permissions. CI stays COMMENT-only, with no new posted markers.
