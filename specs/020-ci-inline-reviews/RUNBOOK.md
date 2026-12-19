---
runbook_version: 1
feature: 020-ci-inline-reviews
status: drafted
mode: light
steps_total: 4
step_results: pending,pending,pending,pending
drafted_at: c74ccda
drafted_fingerprint: c6dbef46b67b50c65a984aee6d6c62a5b0090540031b71ce1c5fc2528db2b0e0
tested_at:
tested_fingerprint:
updated: 2026-12-19
---

# Try it: CI Inline Reviews

<!-- runbook-status -->
> **Status:** drafted · 0 of 4 steps · Mode: light · Drafted at c74ccda · 2026-12-19
<!-- /runbook-status -->

## What you're testing

This journey checks that CI review proposals become one commit-pinned COMMENT review with valid inline findings, verified continuation links, safe retry behavior, and bounded anchor fallback. It starts with the focused fake-GitHub coverage, then runs the repository suite and packaging checks.

## Test environment

No fixtures are required. The tests use repository fixtures and fake GitHub clients without publishing anything externally.

## Steps

### Step 1 of 4: Run the focused CI publisher tests (US1)

**Why this step:** These tests inspect the review payload, inline and fallback findings, thread matching, retry reconciliation, and anchor recovery without a live PR.

**Needs:** None

**Run:**

```
python3 -B tests/test_ci.py
```

**What you should see:** The test runner reports 103 tests, no failures, and no errors, ending with `OK`.

**If you see something else:** A failure or error names the publisher behavior that regressed; start with that test and the corresponding code path in `review/core/scripts/ci.py`.

**Result:**

### Step 2 of 4: Run the shared diff parser tests (US1)

**Why this step:** Inline locations are only valid on changed new-side lines, and this focused suite checks the parser used by both local and CI review paths.

**Needs:** Step 1 of 4

**Run:**

```
python3 -B tests/test_diff_hunks.py
```

**What you should see:** The test runner reports 5 tests, no failures, and no errors, ending with `OK`.

**If you see something else:** A parser failure usually points to hunk-header, renamed-path, deleted-row, or range-edge handling in `review/core/scripts/diff_hunks.py`.

**Result:**

### Step 3 of 4: Run the full repository suite (US2)

**Why this step:** The full suite verifies the publisher alongside local review behavior, triage, fixes, assessments, and the shell integration.

**Needs:** Steps 1 and 2 of 4

**Run:**

```
make test
```

**What you should see:** The suite reports 217 passing tests and 2187 passing assertions, with no failing tests.

**If you see something else:** A failure outside the focused suites may indicate an integration regression; inspect the named fixture or test before changing publisher behavior.

**Result:**

### Step 4 of 4: Validate the plugin packaging (US3)

**Why this step:** This confirms the changed command and script wiring still satisfy the plugin manifest and marketplace validation gates.

**Needs:** Step 3 of 4

**Run:**

```
make validate
```

**What you should see:** Both plugin validations pass. A warning about a missing plugin icon may appear; it is pre-existing and does not fail validation.

**If you see something else:** A manifest or validation failure names the affected plugin path; inspect that path and the packaging metadata.

**Result:**

## Not covered here

A live GitHub pull request is not used because it would require a remote repository, credentials, and a real CI run. The fake-GitHub tests cover those API and review-thread behaviors locally.

## Coverage

The journey covers all three user stories through deterministic tests: inline and fallback publication, verified continuation and triage protection, and retry or anchor-error recovery. It does not cover the GitHub Files-changed UI itself, which needs a live pull request.

## Results
