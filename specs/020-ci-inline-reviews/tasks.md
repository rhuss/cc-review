# Tasks: CI Inline Reviews

**Input**: [spec.md](spec.md), [plan.md](plan.md), [contracts/review-publishing.md](contracts/review-publishing.md)

## Foundation

- [ ] T001 Share right-side hunk parsing in `review/core/scripts/diff_hunks.py` and delegate the existing local GitHub adapter in `review/core/scripts/platform.sh`. Cover local range compatibility, renamed paths, deleted rows, single-line hunks and range edge cases.

## User Story 1

- [ ] T002 [US1] Validate structured findings and render one CI review with inline and fallback findings, a deterministic limit, and the check footer. Update the proposal prompt and schema in `review/core/scripts/ci.py`; keep sticky status and existing reviews compatible. Test the prepared proposal and posted GitHub payload.

## User Story 2

- [ ] T003 [US2] Verify prior CI thread identity and current patch evidence before linking to the thread in `review/core/scripts/ci.py`. Exclude own threads from automatic triage eligibility and mutations. Test uncertain, stale, resolved and foreign thread candidates.

## User Story 3

- [ ] T004 [US3] Reconcile a failed review submission and handle confirmed anchor errors with bounded fallback in `review/core/scripts/ci.py`. Test lost-success responses, same-head deduplication, GitHub anchor rejections, and a moved PR head.

## Documentation and Gates

- [ ] T005 Update `review/core/commands/unattended.md`, `docs/guide/docs/using/ci.md` and `docs/markers.md`. Run the focused tests, `make test`, `make validate`, and `git diff --check`.

## Dependencies

T001 precedes T002. T002 precedes the follow-up and retry tasks because they depend on the review payload. Verify each story independently using the fixtures described in [quickstart.md](quickstart.md).
