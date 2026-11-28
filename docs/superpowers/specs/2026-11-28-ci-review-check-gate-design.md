# CI review check gate (issue #44)

## Intent

Unattended reviews are withheld whenever another check on the PR head is still running, and the resulting red `cc-review / item` job then blocks every later attempt on the same head. Any other `needs_attention` outcome (for example oversized evidence, rhuss/debaser#15) leaves the same blocking red job. A review is a COMMENT and approves nothing, so check state should not decide whether it is published.

## Goals

- Reviews publish as soon as the analysis is done, regardless of other checks, and state the check status at review time.
- cc-review's own check runs, from any run, never count toward a gate.
- A fix that cannot pass the gate is refused before the model call, so it costs no model run.

## Non-goals

- No waiting, polling or new workflow triggers (`check_suite`, `workflow_run`).
- No change to exit codes: `needs_attention` still exits 1. Once own checks are excluded, a red cc-review job no longer blocks retries.
- No change to sweep eligibility of `needs_attention` rows.
- No configurable gating policy (required checks only, and so on).

## Approaches

- **A. Reviews don't gate, fix keeps the gate (chosen).** Removes the race entirely, adds no machinery. Trade-off: a review may land on code whose tests later fail; the stated check status covers that.
- B. Reviews gate on failures only. Simple, but a red test withholds an advisory review.
- C. Keep gating, add bounded wait plus a "waiting" state and a `check_suite` trigger. Most machinery, new loop risks.

Picked A because a COMMENT review protects nothing by being withheld, and deleting the timing dependency is safer than managing it. Fix keeps the gate because it pushes commits.

## Design

1. **Own-check exclusion** (`ci.py` `snapshot()`): drop check runs whose `name` starts with `cc-review / ` (verified on debaser: `cc-review / item`, `cc-review / select`, app `github-actions`), in addition to the current run-id filter. App slug cannot be used: all Actions jobs share `github-actions`.
2. **Review gate removed** (`validate_proposal`): the `checks_ok` requirement applies to `fix` only.
3. **Fix gate moved earlier** (`prepare`): a `fix` request with failing or pending checks becomes `needs_attention` before the model runs. `finish` keeps the check on the fresh snapshot, since checks can turn red during analysis.
4. **Check status in the review:** the publisher (not the model) appends one deterministic line to the review text, for example `Checks at review time: 3 passed, 1 pending (test (macos-latest))`, built from the `finish` snapshot after own-check exclusion. Failed and pending checks are named; passed ones are counted.
5. **Docs and spec:** update `review/core/commands/unattended.md`, `docs/CI.md` (Unattended policy) and spec 013 FR-003 so all three say reviews publish regardless of checks and fixes require successful checks.
6. **Tests** (`tests/test_ci.py`): own checks from another run are ignored; review publishes with pending and with failed checks and carries the status line; fix with pending checks is refused in `prepare` without a model run.

## Left to the builder

- Exact wording and placement of the status line within the review text in the sticky status comment.
- Whether commit statuses (`statuses`) are listed in the line alongside check runs (my call: yes, same format).
