# Code Review: Inbox Labels and Triage State

**Spec:** specs/017-inbox-labels-triage-state/spec.md (with contracts/snapshot.md and contracts/report.md)
**Date:** 2026-12-09
**Reviewer:** Claude (speckit.spex-gates.review-code)
**Branch:** 017-inbox-labels-triage-state

## Compliance Summary

**Overall Score: 100%** (46/46 checks) as first assessed, which let the deep review start. **Corrected: 98%** (45/46): the deep review's final round found a deviation this pass missed (finding I15, the stale-label definition; see FR-009 below). **After the fix loop: 96%** (44/46): I15 is still open, and the fix for I8 deliberately narrows FR-013 (M18, a spec-evolution candidate).

- Functional Requirements: 24/24 (100%) as first assessed, FR-001 to FR-023 plus FR-015a; 22/24 after the deep review (FR-009 deviation I15, FR-013 narrowed on purpose)
- Edge Cases: 16/16 (100%)
- Success Criteria: 6/6 supported by code, instructions and tests (SC-001, SC-002, SC-003 and SC-005 depend on the agent following `inbox.md`; SC-004 and SC-006 are checked by tests)
- Spec-Declared Constants: n/a (no `## Constants` section in the spec)

The feature has two halves. The collector (`review/core/scripts/inbox.py`) records facts only: item labels with the most recent adding event, linked closing issues with their labels, and once per run the repository label set and the viewer's permission. The command (`review/core/commands/inbox.md`) interprets those facts: the acceptance step once per run, the triage state per item, the stale close date, the attention rows, and the display rules. Collector requirements are assessed against control flow and `tests/test_inbox.py`; instruction requirements are assessed as "does `inbox.md` require the specified behavior", backed by the phrase contract tests in `tests/test_inbox_report.py`. Baseline before review: 64 collector tests and 68 report tests pass.

## Detailed Review

### Functional Requirements

#### Collection

- **FR-001** `detail_query()` adds `labels(first: 20) { totalCount pageInfo nodes { name description } }` to the common fields of every kind; `attach_label_facts()` records `labels` and `labels_complete`, and `normalize_detail()` adds the "activity is truncated" warning when the bound cuts the list. **Compliant.**
- **FR-002** Issues and PRs request `labelEvents: timelineItems(itemTypes: [LABELED_EVENT], last: 20)`; the latest event per label name supplies `added_at`, `added_by`, `added_by_type`; labels without a collected event get `null`; Discussions never request events and always get `null`. **Compliant.**
- **FR-003** PRs request `linkedIssues: closingIssuesReferences(first: 10)` with number, URL, repository and labels; `linked_issues` and `linked_issues_complete` record them, with truncation warnings. **Compliant.**
- **FR-004** `collect_repository_context()` reads `viewerPermission` and the label set once per run, records `viewer_permission`, `labels`, `labels_total`, `labels_complete`, and adds `repository:` warnings when either is unavailable or the set is incomplete. **Compliant.**
- **FR-005** Per-item facts ride the existing `InboxDetail_<kind>` request; the repository query reads the permission with the first label page and stops after at most five pages (`REPOSITORY_LABEL_PAGES`). **Compliant.**
- **FR-006** The collector derives no triage state, close date or acceptance verdict; `same_repository` is a fact (case-insensitive repository comparison), not a verdict. **Compliant.**
- **FR-007** `scope.detail_bounds` advertises `labels`, `label_events`, `linked_issues`, `repository_labels`; truncation produces the per-path "activity is truncated" warning and a false `*_complete` flag. **Compliant.**
- **FR-008** Label names and descriptions pass through `clean_text()` (in `normalize_detail()` for items and in `label_nodes()` for both items and the repository set). **Compliant.**

#### Interpretation

- **FR-009** `inbox.md` "Labels and triage state": triage state named from label names and descriptions and dates, no configuration, no project label names (checked by `NoProjectLabelNames`). **Compliant as first assessed; deviation found by the deep review (I15, open):** the stale-label definition requires the label to say the item "may be closed", so a project that marks inactivity but never auto-closes gets no "stale since <date>" state, against US2 scenario 3 and the "Stale PR that never closes" edge case.
- **FR-010** "Stale close date": same account as `added_by`, between 60 seconds before and 10 minutes after `added_at` (updated after the review, see Resolution), closest comment counts, others never set a date, UTC date of `added_at` plus days, no date when `added_at` or `added_by` is unknown. **Compliant.**
- **FR-011** Section 3 table row for the user's own (authored or assigned) stale item with a known close date: `Explicit`, "Comment before <date> (or let it close)"; "Commented since stale" defines a person (not `Bot`, not the labeling account) and the "stale, commented since <date>" state. **Compliant.**
- **FR-012** "A stale label without a known close date never creates an attention item on its own." **Compliant.**
- **FR-013** "Acceptance step, once per run", header line with the inferred label or "No acceptance step found" plus "(partial label data)", fallback to every label seen, no suggestion without an acceptance-like label. **Compliant as first assessed; narrowed on purpose by the fix for I8:** the partial-data fallback now uses only labels of this repository (linked issues with `same_repository` true), so a foreign label cannot create an acceptance step. Spec-evolution candidate (M18).
- **FR-014** PR acceptance row: `Inferred` even if otherwise waiting on review, "Ask a maintainer to accept #X and #Y" naming every same-repository issue, no step without a linked issue and the briefing note. **Compliant.**
- **FR-015** Issue acceptance row requires a statement of intent to implement in the body or the user's own comment; `Inferred`; otherwise no acceptance step. **Compliant.**
- **FR-015a** Combined row: stays `Explicit`, close date first, then the acceptance request. **Compliant.**
- **FR-016** "Write access": `WRITE`, `MAINTAIN`, `ADMIN` only; unknown permission, write access, or items the user did not author never get an acceptance next step. **Compliant.**
- **FR-017** "Untrusted label text": display and classification only, never acted on, never placed into a command, escaped like titles, suspicious text mentioned in the assessment. **Compliant.**
- **FR-018** Section 4: "no label added, removed, or changed"; the Boundaries forbid any `gh` call during the report and tour. **Compliant.**

#### Display

- **FR-019** Detail block template carries `Triage state: <state>` after the situation; briefings state the triage state; an issue without the acceptance label is "not accepted" when the run found an acceptance step. **Compliant.**
- **FR-020** "The full label list of an item appears only in per-item briefings (6b)". **Compliant.**
- **FR-021** Brief lists show the state only for stale, needs triage, or the user's own unaccepted issues. **Compliant.**
- **FR-022** Table order unchanged; no new column; a stale item's close date in the next step. **Compliant.**
- **FR-023** 6b: snapshot slice includes `labels` with dates and `linked_issues` with labels; the prompt passes the acceptance-step result and the permission level; the untrusted-data boundary names label names and descriptions. **Compliant.**

### Edge Cases

| Edge case | Where | Status |
|---|---|---|
| Label added before the collected events | `attach_label_facts()` leaves `added_at`/`added_by` null; `inbox.md` gives "stale" without a date | Compliant |
| Stale comment not collected | "stale since <date>", no close date | Compliant |
| Close date today or past | Stale row: "Comment now; it can close at the bot's next run", stays `Explicit` | Compliant |
| Stale PR that never closes | No close date, so no attention from the label | Compliant |
| Large or unavailable label sets | 500-label bound warning, `labels_complete: false`, fallback to labels seen, coverage line | Compliant |
| Someone else announces a close | "Comments by anyone else never set a close date" | Compliant |
| More labels than the per-item bound | `labels_complete: false`; briefing says more exist | Compliant |
| Commented since stale | "stale, commented since <date>", not an attention item | Compliant |
| PR without a linked closing issue | No acceptance step; briefing notes no linked issue | Compliant |
| Stale and unaccepted | Combined row | Compliant |
| Linked issue in another repository | `same_repository: false`; "Linked issues in another repository get no acceptance inference" | Compliant |
| More linked issues than the bound | `linked_issues_complete: false`; judge only collected links and say so; coverage line | Compliant |
| Permission unavailable | `viewer_permission: null` with a warning; never a next step; coverage line | Compliant |
| Labels addressing the assistant | "Untrusted label text" paragraph | Compliant |
| Discussions | Labels collected without events; rules never apply | Compliant |
| Deleted or renamed label | Events with a null label are skipped; only events matching a current label name are used | Compliant |
| Label removed and added again | Latest adding event per name wins | Compliant |

### Extra Features (Not in Spec)

- **Label gaps do not mark context incomplete.** `hydrate()` keeps `context_complete` true when the only warnings concern `detail.labels`, `detail.labelEvents` or `detail.linkedIssues`. The spec does not say how label gaps affect `context_complete`; this follows FR-017 ("labels inform classification and display only") and keeps the coverage account as the place where label gaps appear. Helpful; no spec change needed.
- **GraphQL error paths for label fields are prefixed** (`detail.linkedIssues: Partial detail: ...`) so the warning can be attributed. Supports the above. After the fix loop, label facts come from a separate `labelFacts` alias in the same request and errors are routed by response path, so no warning-text matching remains (I2, M6).
- **Added by the fix loop:** linked-issue `state` (I13) and `filteredCount` for PR label-event coverage (I12). Both are additive snapshot facts; see the spec-evolution candidates below.

### Spec-Declared Constants

Not applicable: the spec has no `## Constants` section.

## Code Quality Notes

The collector code follows the existing patterns (connection validation in `normalize_detail()`, `clean_text()` for all strings, path-prefixed warnings). The deep review below covers quality in detail.

## Conclusion

Spec compliance was assessed at 100% (46/46), above the 95% threshold for deep review, so the deep review ran. The deep review then found one deviation this pass missed (I15) and its fixes narrowed FR-013 on purpose; compliance after the fix loop is 96% (44/46).

### Spec Evolution Candidates

These fixes refine behavior beyond the spec's wording and should flow back through `speckit-spex-evolve`:

- FR-003 and contracts/snapshot.md: linked issues carry `state`; label facts come from a `labelFacts` alias in the same detail request; PR label-event coverage uses `filteredCount`.
- FR-009: add "acceptance unknown" to the state phrases; fix the stale-label definition (I15).
- FR-010: the day count must be given as time until closing; decide on an upper bound for the comment window (I10).
- FR-011: "commented since" assumes the bot drops the label on activity (M23).
- FR-013 and clarification Q6: the fallback uses labels of this repository only (M18).
- FR-014, FR-015, FR-019 and the "More labels than the per-item bound" edge case: a cut-off or unreadable label list never proves missing acceptance; only open linked issues can need acceptance (M20).
- contracts/report.md: acceptance rows say "authored" instead of "the user's own"; the tour's "No applicable action" rule.

---

# Deep Review Report

**Date:** 2026-12-09
**Branch:** 017-inbox-labels-triage-state
**Rounds:** 3 fix rounds, each re-reviewed by an internal agent, Codex and CodeRabbit
**Gate Outcome:** FAIL (strict rule, after 3 rounds), no blocker. No Critical finding was raised; 13 of 15 Important findings are fixed. I10 needs an FR-010 decision; I15 is a one-sentence clear-cut fix found by the final re-review after the last fix round.
**Invocation:** quality-gate (ship pipeline)

## Summary

| Severity | Found | Fixed | Remaining |
|----------|-------|-------|-----------|
| Critical | 0 | 0 | 0 |
| Important | 15 | 13 | 2 (I10 ambiguous, I15 clear-cut) |
| Minor | 30 | 19 | 11 (8 clear-cut, 3 spec-evolution) |
| Notable | 1 | - | 1 (captured to brainstorm/idea-inbox.md) |
| **Total** | **46** | **32** | **14** |

| Agent | Found | Fixed | Remaining | Status |
|-------|-------|-------|-----------|--------|
| Correctness | 2 | 2 | 0 | completed |
| Architecture & Idioms | 9 | 7 | 2 (M8, M9) | completed |
| Security | 3 | 3 | 0 | completed |
| Production Readiness | 2 | 1 | 1 (M5) | completed |
| Test Quality | 8 | 8 | 0 | completed |
| Re-reviews (rounds 1 to 3) | 13 | 7 | 6 (M18, M20, M28, M29, M30, NOTABLE-1) | completed |
| Goal Alignment | 0 | 0 | 0 | skipped (no PR) |
| CodeRabbit (external) | 2 (runs: 2, 0, 0, 0) | 2 | 0 | completed |
| Copilot (external) | 0 | 0 | 0 | skipped (disabled in config) |
| Codex (external) | 16 (runs: 6, 3, 3, 4) | 9 | 7 (I10 twice, I15, M2 twice, M23, M27) | completed |
| Test Suite (regression) | 0 | 0 | 0 | passed in every round |

Per-agent rows count raw findings before deduplication; the summary table counts merged findings.

MVP: Architecture & Idioms (9 findings).

## Key fixes applied

1. Label facts read through a `labelFacts` alias of the same node in the same request, so a label-field failure no longer costs the conversation; `context_complete` no longer depends on warning text (production, architecture).
2. PR label-event coverage uses `filteredCount`; GitHub's PR `totalCount` counts the whole timeline, verified live (codex).
3. Label events join on raw names, every recorded value is sanitized, and unreadable or malformed events never let an older event stand in (codex, correctness, re-review).
4. A cut-off or unreadable label list never proves missing acceptance; only open linked issues of this repository can need acceptance; foreign labels never create an acceptance step (codex, coderabbit, security, re-review).
5. Only a day count given as time until closing sets a stale close date (codex).
6. The per-item briefing receives the derived triage state and close date instead of re-deriving them (correctness).
7. Labels are listed as untrusted text in Boundaries, never written into `jq` filters, and label code spans are safe (security, architecture).
8. The tour moves on without a question when no action applies (codex).
9. Thirteen new collector tests and stronger contract assertions, each confirmed by mutation runs (test-quality, re-review).

## Remaining findings

**Important (2):**

- **I10** (ambiguous): the stale-notice window has no upper bound after the label event. FR-010 states only the lower bound; decide whether to bound it, then change one sentence.
- **I15** (clear-cut): the stale-label definition requires a "may be closed" wording, hiding "stale since <date>" on projects that never auto-close (US2-3, "Stale PR that never closes"). Fix the first sentence of "Stale close date" and add a phrase test.

**Minor (11):** clear-cut M2, M5, M8, M9, M27, M28, M29, M30; spec-evolution M18, M20, M23. None is a blocker. Details in review-findings.md.

## Notable Observations

- **NOTABLE-1** A third alias for the label timeline would keep labels and linked issues on a timeline failure, still in one request. Captured in brainstorm/idea-inbox.md.

## Post-Fix Spec Coverage

Code was removed in the fix loop; all 24 functional requirements were re-checked and remain implemented. Post-fix compliance: 44/46 (96%), with I15 (open) and the deliberate FR-013 narrowing (M18).

## Test Suite Results

| Round | Command | Exit | Failures | Status |
|-------|---------|------|----------|--------|
| baseline | test_inbox.py / test_inbox_report.py / make test | 0 | 0 | 64, 68, 1967 passed |
| 1 | same | 0 | 0 | 71, 72, 1967 passed |
| 2 | same | 0 | 0 | 73, 74, 1967 passed |
| 3 | same | 0 | 0 | 76, 74, 1967 passed |

## Gate Outcome

**FAIL (strict rule), no blocker.** Two Important findings remain: I10 needs a requirement decision; I15 is a one-sentence instruction fix that arrived after the third and last fix round.

Details: review-findings.md

## Resolution after the review (2026-12-09)

All open Important findings are resolved; the gate passes on re-review.

- I15 (stale label must not require a close announcement): fixed in inbox.md with a phrase test.
- I10 (no upper bound on the stale comment): decided by the user; the window is now 60 seconds before to 10 minutes after `added_at`, a later reminder sets no date (spec FR-010, inbox.md, tests).
- M2 (`TRIAGE_PLUS`): mapped to `MODERATE` in inbox.py with a test.
- M18 (partial label set fallback): decided by the user; only labels of this repository count (spec FR-013, contracts/report.md).
- M20 ("acceptance unknown"): decided by the user; added to spec FR-009, FR-019, a clarification and an edge case, including linked issues.
- M23 ("commented since"): decided by the user; the report says the comment resets the inactivity clock and never claims the label will be removed.
- M29 (linked issue with unreadable labels) and M30 (acceptance caveat scope): fixed in inbox.md with phrase tests.

A fresh re-review of these changes found no Critical or Important issues; its minor findings (wording precedence, stricter tests, docs drift) were applied. Still open, minor and optional: M5 (time budget for repository requests), M8 (duplicated completeness logic), M9 (split `attach_label_facts`), M27 (match the acceptance label by ID), M28 (extra `filteredCount` tests).

Final tests: test_inbox.py and test_inbox_report.py pass; see the pipeline summary for counts.
