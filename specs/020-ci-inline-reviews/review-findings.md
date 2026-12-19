# Deep Review Findings

**Date:** 2026-12-19
**Branch:** `020-ci-inline-reviews`
**Rounds:** 5
**Gate Outcome:** PASS
**Invocation:** quality-gate

## Summary

| Severity | Found | Fixed | Remaining |
|----------|-------|-------|-----------|
| Critical | 1 | 1 | 0 |
| Important | 7 | 7 | 0 |
| Minor | 5 | 5 | 0 |
| **Total** | **13** | **13** | **0** |

**Spec compliance:** 100% (9/9 functional requirements)

**Agents completed:** 6/6 internal perspectives

| Agent | Found | Fixed | Remaining | Status |
|-------|-------|-------|-----------|--------|
| Correctness | 5 | 5 | 0 | completed |
| Architecture & Idioms | 3 | 3 | 0 | completed |
| Security | 0 | 0 | 0 | completed |
| Production Readiness | 2 | 2 | 0 | completed |
| Test Quality | 2 | 2 | 0 | completed |
| Goal Alignment | 1 | 1 | 0 | completed |
| CodeRabbit | 8 | 8 | 0 | completed; final pass found 0 |
| Copilot | 0 | 0 | 0 | skipped (disabled in config) |
| Codex | 1 | 1 | 0 | initial pass completed; final re-review stopped after diverging into `gh` binary inspection |
| Test Suite | 0 | 0 | 0 | passed |

## Key Fixes

1. Staged the required new modules and tests so the tracked diff can run from a clean checkout.
2. Allowed authorized fork reviews to publish when the analyzed fork head is unchanged.
3. Recognized the real GitHub 422 shapes for rejected inline anchors, including plain-string and `pull_request_review_thread.line` errors.
4. Kept identified and unidentifiable anchor fallbacks bounded, reconciled, and checked against the current open PR/head.
5. Retained trusted body-only findings as bounded PR-wide fix evidence while excluding unrelated history from thread-scoped fixes.
6. Preserved fallback line/range coordinates in review bodies.
7. Kept automatic triage from touching configured-CI threads, as required by FR-005.
8. Resolved the local diff parser's script directory when `platform.sh` is sourced before the caller changes directories.
9. Updated the primary and generated CI guides and the marker inventory to describe the new review surface without adding a marker type.

## Spec Compliance

| Requirement | Implementation | Status |
|-------------|----------------|--------|
| FR-001 | `ci.py:validate_proposal` and `ci_review.py:validate_findings` validate bounded proposals before publication. | Compliant |
| FR-002 | `diff_hunks.py:changed_range` and `ci_review.py:partition` validate new-side changed anchors; `platform.sh` shares the parser locally. | Compliant |
| FR-003 | `ci_review.py` enforces the 50-comment limit, severity order, fallback reasons, check state, and one review body. | Compliant |
| FR-004 | `ci.py:prior_review_links` verifies unchanged open own-authored roots from prior CI reviews; current literal diff evidence is required. | Compliant |
| FR-005 | Review publication creates no thread mutations; `operation_snapshot` removes configured-CI threads from automatic triage. | Compliant |
| FR-006 | `review_payload` emits one commit-pinned COMMENT review; `review_already_posted` reconciles retries by trusted result identity. | Compliant |
| FR-007 | `assert_publication_current` checks open state, head, and analyzed head repository before both submissions. | Compliant |
| FR-008 | `anchor_rejection` recognizes explicit GitHub anchor failures; `publish` performs one bounded fallback after reconciliation. | Compliant |
| FR-009 | No marker type was added; existing marker semantics are documented in `docs/markers.md`. | Compliant |

All three edge cases are also covered: invalid paths/ranges fall back, changed or resolved prior roots are not linked, and uncertain submissions reconcile before another write.

## Rejected Or Refuted Findings

- A concern that a failed review POST could persist a body without all inline comments was not established. GitHub rejects the review atomically on validation failures, and a lost successful response is reconciled by the existing trusted marker.
- A suggestion to make fixed configured-CI threads eligible for automatic triage was rejected because it directly contradicts FR-005.

## Goal Alignment

All declared goals from `spec.md` were delivered. The only additional behavior added during review was preservation of existing fix-evidence semantics for body-only findings; it prevents this feature from regressing the established PR-wide fix workflow.

## Test Suite

| Check | Result |
|-------|--------|
| `python3 -B tests/test_ci.py` | 103 tests passed |
| `python3 -B tests/test_diff_hunks.py` | 5 tests passed |
| `make test` | 2,187 assertions and 217 tests passed |
| `make validate` | passed, with the pre-existing missing-plugin-icon warning |
| `git diff --cached --check` | passed |

## Remaining Findings

None. The final CodeRabbit pass reported zero findings. The final Codex re-review was stopped as a failed external tool run after it left the staged diff and began inspecting the installed `gh` binary; its initial required-files finding was fixed and verified by the full suite.
