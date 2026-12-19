# Implementation Plan: CI Inline Reviews

**Branch**: `020-ci-inline-reviews` | **Date**: 2026-12-19 | **Spec**: [spec.md](spec.md)

## Summary

Extend the CI review proposal with structured findings. The Python publisher validates locations from the observed diff, builds one GitHub review, and uses the existing result identity for reconciliation. The local GitHub path and CI share unified diff hunk parsing. A new review can link a verified thread from an earlier head without changing that thread.

## Technical Context

- Runtime: Python 3 standard library for the publisher and diff parser, Bash for the existing local platform entry point, GitHub CLI and REST/GraphQL for evidence and mutations.
- Storage: Existing GitHub review and sticky status state. No service or new GitHub marker.
- Testing: Python unit and fake GitHub tests under `tests/test_ci.py` and the existing shell suite. Run `make test` and `make validate`.
- Constraints: Bounded snapshots and proposal size, no execution of code in review evidence, no changes to workflow triggers, approval controls or GitHub permissions.

## Constitution Check

Pass. New inline comments have no provenance markers. Use the existing review result identity and native GitHub thread identity for reconciliation. Update the marker inventory to describe the existing legacy summary delimiters and existing review result marker. Review findings do not change the posting permissions or marker policy of other operations.

## Project Structure

- `review/core/scripts/diff_hunks.py` parses unified hunk headers and the new-side lines for CI. A CLI adapter supplies the existing range JSON to the local GitHub platform function in `platform.sh`.
- `review/core/scripts/ci.py` owns proposal validation, evidence, publication, status and triage. Keep GitHub mutation decisions there. Put review-specific proposal normalization and rendering together if doing so keeps the coordinator readable.
- `review/core/commands/unattended.md`, `docs/guide/docs/using/ci.md` and `docs/markers.md` document the shipped behavior.
- `tests/test_ci.py` extends the normal prepare/finish and fake GitHub coverage. Test the shared parser and the local JSON adapter with focused fixtures.

## Delivery Order

1. Share hunk parsing and add CI's stricter changed-line location check.
2. Validate and partition proposed findings. Assemble one review body and inline batch with the existing check footer and the 50-comment limit.
3. Use current thread metadata and the prior CI review identity to turn verified recurrences into links. Exclude own roots from automatic triage selection, content and validation.
4. Reconcile submissions with GitHub using the established review identity. Handle a confirmed anchor rejection with one bounded fallback and a fresh open-PR/head check. Preserve earlier sticky summaries on existing PRs.
5. Update guide and marker inventory. Run focused tests and repository gates.

## Complexity Tracking

The GitHub write layer stays in the CI coordinator. Shared parsing is limited to diff evidence and leaves the broader local draft/publishing workflow independent.
