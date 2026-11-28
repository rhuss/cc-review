# CI Review Check Gate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Unattended reviews publish regardless of other checks and state the check status; cc-review's own check runs never gate; fix checks its gate before the model call.

**Architecture:** All logic lives in `review/core/scripts/ci.py`. The snapshot filter drops cc-review's own check runs by name; `validate_proposal` keeps `checks_ok` for `fix` only; `prepare` refuses a gated fix early; the review footer gets a deterministic check-status phrase.

**Tech Stack:** Python 3 stdlib, `unittest` (`python3 -m unittest tests.test_ci`), Markdown docs.

**Spec:** `docs/superpowers/specs/2026-11-28-ci-review-check-gate-design.md`

## Global Constraints

- Own-check name prefix: `cc-review / ` (live names: `cc-review / item`, `cc-review / select`, app `github-actions`). Keep the existing run-id filter as well.
- No new workflow triggers, no waiting or polling, no exit-code changes, no config keys.
- Check-status copy starts with `Checks at review time: ` and is built by the publisher, never the model.
- No em-dash or en-dash characters in code, docs or commit messages. Commits end with `Assisted-By: 🤖 Claude Code`.

## Review Focus

- A check run with no `name` (older fixtures, odd APIs) must not crash the filter or the status phrase. Pinned in Task 1 and Task 3.
- `queued` and `waiting` check runs count as pending, not passed. Pinned in Task 3.
- Commit status `error` counts as failed, `pending` as pending. Pinned in Task 3.
- A PR with dozens of checks keeps the footer short (5 names per group, then `+N more`). Pinned in Task 3.
- A fix whose checks turn red during analysis is still refused in `finish`. Pinned in Task 2 (existing `validate_proposal` path kept).

---

### Task 1: Exclude cc-review's own check runs from any run

**Files:**
- Modify: `review/core/scripts/ci.py:442-446` (`GitHub.snapshot`)
- Test: `tests/test_ci.py` (next to `test_pr_snapshot_only_excludes_its_exact_own_run_and_includes_fix_files`, line 934)

**Interfaces:**
- Produces: module constant `OWN_CHECK_PREFIX = 'cc-review / '`; `snapshot()['checks']` never contains a run whose `name` starts with it.

- [ ] **Step 1: Write the failing test** `test_pr_snapshot_excludes_cc_review_checks_from_any_run`. Copy the API stub of the line-934 test, but return these check runs with `GITHUB_RUN_ID=123`:
  - `{'name': 'cc-review / item', 'status': 'completed', 'conclusion': 'failure', 'details_url': '.../actions/runs/999/job/1'}`
  - `{'name': 'cc-review / select', 'status': 'completed', 'conclusion': 'success', 'details_url': '.../actions/runs/999/job/2'}`
  - `{'name': 'test (ubuntu-latest)', 'status': 'completed', 'conclusion': 'success', 'details_url': '.../actions/runs/555/job/3'}`
  - `{'status': 'completed', 'conclusion': 'success', 'details_url': '.../actions/runs/556/job/4'}` (no `name`)

  Assert `[c.get('name') for c in result['checks']] == ['test (ubuntu-latest)', None]` and `ci.checks_ok(result)` is true.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_ci -k excludes_cc_review` and expect FAIL (the red `cc-review / item` from run 999 is kept).
- [ ] **Step 3: Implement.** In `snapshot()`, also drop runs where `(c.get('name') or '').startswith(OWN_CHECK_PREFIX)`. Update the comment so it says that no cc-review job, from this or any earlier run, gates a later one.
- [ ] **Step 4: Run** `python3 -m unittest tests.test_ci` and expect all tests to PASS, including the line-934 test.
- [ ] **Step 5: Commit** `fix(ci): ignore cc-review's own check runs from every run (#44)`.

### Task 2: Reviews no longer gate; fix gates before the model run

**Files:**
- Modify: `review/core/scripts/ci.py:339-340` (`validate_proposal`), `ci.py:595-599` (`Coordinator.prepare`)
- Test: `tests/test_ci.py:407` (rewrite `test_review_withholds_failed_or_pending_checks`), plus one new test near line 631

**Interfaces:**
- Consumes: `checks_ok(snapshot) -> bool` (unchanged).
- Produces: the same reason text everywhere a fix is gated: `'Checks failed or pending; wait for successful checks and retry.'`

- [ ] **Step 1: Write the failing tests.**
  - Rename to `test_review_ignores_checks_but_fix_is_gated`. For a failed check (`completed`/`failure`) and a pending one (`in_progress`/`None`), `validate_proposal(self.request(), s, review_proposal, config)` returns the proposal without raising. The same snapshots with `self.request('fix', source='comment', comment_id=90)` and `{'status': 'completed', 'reason': '', 'files': [{'path': 'src/app.py', 'content': 'fixed'}]}` raise `CIError`.
  - `test_fix_with_pending_checks_refused_before_model_run` (uses the `FakeGitHub` worker setup): set `self.api.evidence['checks'] = [{'name': 'test', 'status': 'in_progress', 'conclusion': None}]` and `self.api.command_comments[91] = {'body': '/cc-review fix', 'user': {'login': 'alice'}}`. Call `prepare(self.request('fix', source='comment', comment_id=91, comment_kind='issue'))`. Assert `context['terminal']['state'] == 'needs_attention'`, `'Checks failed or pending' in context['terminal']['reason']`, and `self.api.fetched == []` (no fix files fetched).
- [ ] **Step 2: Run** `python3 -m unittest tests.test_ci -k checks -k pending_checks_refused` and expect both to FAIL.
- [ ] **Step 3: Implement.** In `validate_proposal`, change `op in {'review', 'fix'}` to `op == 'fix'`. In `prepare`, raise `CIError` with the same text right before `if request['operation'] == 'fix': self.fix_evidence(...)` when the operation is `fix` and `not checks_ok(snapshot)`.
- [ ] **Step 4: Run** `python3 -m unittest tests.test_ci` and expect all tests to PASS.
- [ ] **Step 5: Commit** `fix(ci): publish reviews regardless of checks; gate fix before the model run (#44)`.

### Task 3: State the check status in the review footer

**Files:**
- Modify: `review/core/scripts/ci.py` (new function near `checks_ok`, line 304; footer at `ci.py:623-624` in `finish`)
- Test: `tests/test_ci.py` (near `test_review_summary_replaces_placeholder_and_survives_later_updates`, line 530)

**Interfaces:**
- Consumes: snapshot `checks` (fields `name`, `status`, `conclusion`) and `statuses` (fields `context`, `state`).
- Produces: `check_summary(snapshot: dict) -> str`.

- [ ] **Step 1: Write the failing tests.**
  - `test_check_summary_groups_and_bounds_names` (pure function):
    - `{'checks': [], 'statuses': []}` gives `'Checks at review time: none'`.
    - Checks `lint` completed/failure, `test (macos-latest)` in_progress, `docs` queued, `test (ubuntu-latest)` completed/success, an unnamed completed/success run; statuses `ci/legacy` success and `ci/old` error. Result: `'Checks at review time: 2 failed (lint, ci/old), 2 pending (test (macos-latest), docs), 3 passed'`. The unnamed run counts but is not named.
    - 7 in_progress checks named `c0` to `c6` give `'Checks at review time: 7 pending (c0, c1, c2, c3, c4, +2 more)'`.
  - `test_review_summary_states_check_status` (worker setup): `self.api.evidence['checks'] = [{'name': 'test (macos-latest)', 'status': 'in_progress', 'conclusion': None}]`. Run `prepare` then `finish(..., {'status': 'completed', 'reason': '', 'body': 'Reviewed'})`. Assert state `completed`, one `POST .../reviews`, and that `ci.read_summary(<status comment body>)` contains `'Checks at review time: 1 pending (test (macos-latest))'`.
- [ ] **Step 2: Run** `python3 -m unittest tests.test_ci -k check_summary -k states_check_status` and expect FAIL (`check_summary` is not defined).
- [ ] **Step 3: Implement `check_summary`.** Group order is failed, pending, passed, and empty groups are left out. A check run is pending unless `status == 'completed'`, passed if `conclusion` is in `{'success', 'neutral', 'skipped'}`, otherwise failed. A status is passed on `success`, pending on `pending`, otherwise failed. Name check runs by `name` and statuses by `context`. Unnamed entries count but are not listed. List at most 5 names per group, then `+N more`. Passed checks are counted only.
- [ ] **Step 4: Wire it into the footer.** In `finish`, extend the review footer to `<sub>Reviewed at `abc1234` · [run](url) · {check_summary(latest)}</sub>`, keeping one `<sub>` line.
- [ ] **Step 5: Run** `python3 -m unittest tests.test_ci` and expect all tests to PASS. Fix any existing assertion that matches the old footer exactly.
- [ ] **Step 6: Commit** `feat(ci): state check status at review time in the review summary (#44)`.

### Task 4: Align policy docs and spec

**Files:**
- Modify: `review/core/commands/unattended.md:11-12`, `docs/CI.md:80-81`, `specs/013-ci-automation/spec.md:94`

- [ ] **Step 1: Edit `unattended.md`.** Replace "Failed or pending checks withhold publication." with "Other checks do not withhold publication; the publisher states their status in the review."
- [ ] **Step 2: Edit `docs/CI.md`.** Replace "Pending or failed checks withhold review/fix publication." with "Reviews publish regardless of other checks and state their status at review time. Fixes are refused, before any model run, while checks are failed or pending. cc-review's own jobs never count as checks." Leave line 86 ("successful existing checks") as it is.
- [ ] **Step 3: Edit spec 013 FR-003.** Change "failed checks withhold publication" to "reviews publish regardless of other checks and state their status; failed or pending checks withhold fix publication".
- [ ] **Step 4: Verify** with `rg -n "withhold" review/core/commands/unattended.md docs/CI.md specs/013-ci-automation/spec.md`. No line may say that checks withhold a review. Then `rg -n '[—–]'` on the three files must return nothing new.
- [ ] **Step 5: Run** `python3 -m unittest tests.test_ci && make test` and expect PASS.
- [ ] **Step 6: Commit** `docs(ci): reviews publish regardless of checks; fix stays gated (#44)`.
