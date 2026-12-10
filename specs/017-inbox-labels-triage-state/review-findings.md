# Deep Review Findings

**Date:** 2026-12-09
**Branch:** 017-inbox-labels-triage-state
**Rounds:** 3 fix rounds, each followed by a re-review (internal re-review agent, Codex, CodeRabbit)
**Gate Outcome:** FAIL (strict rule, after 3 rounds), no blocker: 2 Important findings remain (I10 ambiguous, I15 clear-cut)
**Invocation:** quality-gate (ship pipeline)

## Summary

| Severity | Found | Fixed | Remaining |
|----------|-------|-------|-----------|
| Critical | 0 | 0 | 0 |
| Important | 15 | 13 | 2 |
| Minor | 30 | 19 | 11 |
| Notable | 1 | - | 1 (captured) |
| **Total** | **46** | **32** | **14** |

**Agents completed:** 5/6 internal (Correctness, Architecture & Idioms, Security, Production Readiness, Test Quality), plus three re-review agents (one per fix round). Goal Alignment skipped: no PR exists for the branch.
**External tools:** CodeRabbit completed 4 runs (2, 0, 0, 0 findings). Codex completed 4 runs (6, 3, 3, 4 findings; findings on plan.md or brainstorm references were checked against the spec). Copilot skipped (disabled in config).
**Severity mapping for Codex:** P2 is treated as Important and P3 as Minor.
**Live checks:** Two read-only GraphQL queries against public data confirmed I12 (PR `timelineItems.totalCount` is 253 where `filteredCount` is 1; issues report equal counts; `hasPreviousPage` was false, so page info follows the filtered set) and M2 (`TRIAGE_PLUS` is a deprecated alias of `MODERATE`, removal 2027-04-01).

## Findings

### I1
- **Severity:** Important
- **File:** review/core/commands/inbox.md (6b per-item briefing)
- **Category:** correctness
- **Source:** correctness-agent
- **Round found:** 1
- **Resolution:** fixed (round 1)

**What is wrong:** The fresh-context briefing subagent had to state the item's triage state but never received the stale close-date rules (same account, 60-second window, closest comment) or the state the report had already derived.
**Why this matters:** A briefing could compute a close date from a person's "will be closed in 7 days" comment and contradict the report (FR-010, SC-002, FR-019).
**How it was resolved:** 6b now passes in the triage state section 3 derived for the item and, for a stale item, its close date or "commented since" date; the briefing states them as given and never derives them from comment text.

### I2
- **Severity:** Important
- **File:** review/core/scripts/inbox.py (`detail_query`, `hydrate`)
- **Category:** production-readiness
- **Source:** production-agent
- **Round found:** 1
- **Resolution:** fixed (round 1)

**What is wrong:** `timelineItems` is non-null in GitHub's schema, so a field error on the label events nulled the whole `node`, and a display-only label fact cost the item its conversation and PR action eligibility.
**Why this matters:** FR-017 makes labels display and classification input only; losing the conversation over them is error amplification.
**How it was resolved:** The label facts moved into a second alias of the same node in the same request (`labelFacts: node(id: $id)`), so a failure nulls only the alias. FR-005 and SC-004 still hold (one detail request per item, checked by a total-call-count test). Errors are routed by response path; `context_complete` depends on conversation warnings only.

### I3, I4, I5
- **Severity:** Important
- **File:** tests/test_inbox.py
- **Category:** test-quality
- **Source:** test-quality-agent (confirmed by mutation runs)
- **Round found:** 1
- **Resolution:** fixed (round 1)

**What is wrong:** No test pinned that a non-label GraphQL error keeps `context_complete` false (I3); no test joined label events for a pull request (I4); no test reached the last page of the repository label set with fewer labels than `totalCount` (I5). Mutations of each path survived the whole suite.
**How it was resolved:** Added `test_non_label_graphql_errors_keep_context_incomplete`, `test_pr_labels_join_their_adding_events`, and `test_repository_label_set_short_of_its_total_is_incomplete`.

### I6
- **Severity:** Important
- **File:** review/core/commands/inbox.md (acceptance rows, "Cut-off label lists")
- **Category:** external
- **Source:** codex (also reported by coderabbit)
- **Round found:** 1
- **Resolution:** fixed (round 1, refined in rounds 2 and 3)

**What is wrong:** A truncated label list (more than 20 labels) was treated as proof that the acceptance label was absent.
**Why this matters:** An accepted issue could show "not accepted", and its PR could get an unnecessary "Ask a maintainer to accept #X".
**How it was resolved:** An issue lacks acceptance only on a complete label list; a collected acceptance label still counts on a cut-off list; otherwise acceptance is unknown, the collected "needs triage" or stale state still shows, and "acceptance unknown" is used only when neither does.

### I7
- **Severity:** Important
- **File:** review/core/commands/inbox.md ("Stale close date")
- **Category:** external
- **Source:** codex
- **Round found:** 1
- **Resolution:** fixed (round 1)

**What is wrong:** Any day count in the labeling account's comment set the close date, including "no activity for 14 days".
**How it was resolved:** Only a day count given as the time until the item may be closed counts.

### I8
- **Severity:** Important
- **File:** review/core/commands/inbox.md ("Acceptance step, once per run")
- **Category:** external
- **Source:** codex (also reported by coderabbit and security-agent)
- **Round found:** 1
- **Resolution:** fixed (round 1)

**What is wrong:** With a partial label set, the fallback used every label seen, including labels of linked issues in other repositories, which a PR author can choose.
**Why this matters:** A foreign label could establish an acceptance step for this repository and drive spurious acceptance requests.
**How it was resolved:** The fallback uses only labels of this repository (the partial set, item labels, and linked issues with `same_repository` true). This narrows FR-013's wording (see M18).

### I9
- **Severity:** Important
- **File:** review/core/scripts/inbox.py (`attach_label_facts`, `label_nodes`)
- **Category:** external
- **Source:** codex (P3 in round 1, P2 in round 2)
- **Round found:** 1
- **Resolution:** fixed (round 2)

**What is wrong:** Label events were joined to labels after `clean_text`, so two names differing only in a removed character (for example a zero-width joiner) shared one event.
**How it was resolved:** The join uses the raw names; every recorded value is sanitized afterwards (`cleaned()`). Tests: `test_label_events_join_on_unsanitized_names`, `test_every_recorded_label_fact_is_sanitized`.

### I10
- **Severity:** Important
- **File:** review/core/commands/inbox.md ("Stale close date")
- **Category:** external
- **Source:** codex (rounds 2 and 4)
- **Round found:** 2
- **Resolution:** remaining (ambiguous: requirement interpretation)

**What is wrong:** The comment window has a lower bound (60 seconds before the label event) but no upper bound. A bot that labels silently and later posts "closes in 2 days" would have its later count added to the original label date.
**Why this matters:** The report could show a too-early date and a false "Comment now" alert. The error is in the cautious direction and needs a bot that labels without a countdown and posts one later.
**What needs to happen:** FR-010 and its clarification state only the lower bound ("closest comment counts"); the spec rationale ("stale bots post their comment just before they add the label") suggests a window around the label event. Decide whether FR-010 should bound the window (for example within 60 seconds on either side of the label event), then change one sentence in inbox.md and its phrase test.

### I11
- **Severity:** Important
- **File:** review/core/commands/inbox.md ("Asking during the tour")
- **Category:** external
- **Source:** codex
- **Round found:** 2
- **Resolution:** fixed (round 2)

**What is wrong:** A PR whose only next step is an acceptance request has no applicable tour action, leaving a question with only Skip (the question tool needs two options).
**How it was resolved:** New "No applicable action" rule: ask no question, end the briefing with the manual next step, record the item as skipped, move on.

### I12
- **Severity:** Important
- **File:** review/core/scripts/inbox.py (`detail_query`, `connection_total`)
- **Category:** external
- **Source:** codex (verified live)
- **Round found:** 3
- **Resolution:** fixed (round 3)

**What is wrong:** On pull requests GitHub's `timelineItems(itemTypes:).totalCount` counts every timeline item. Every PR would have reported `label_events_complete: false` and a truncation warning.
**How it was resolved:** The label-event selection requests `filteredCount`; `connection_total()` prefers it over `totalCount` in both the truncation warning and the completeness flag. Test: `test_pr_label_event_coverage_uses_the_filtered_count`.

### I13
- **Severity:** Important
- **File:** review/core/scripts/inbox.py, review/core/commands/inbox.md
- **Category:** external
- **Source:** codex
- **Round found:** 3
- **Resolution:** fixed (round 3)

**What is wrong:** `closingIssuesReferences` can include closed issues; without their state, a closed duplicate without an acceptance label could trigger an acceptance request.
**How it was resolved:** Linked issues record `state`; only an open linked issue can need acceptance. Fixture and contract tests updated (additive snapshot field).

### I14
- **Severity:** Important
- **File:** tests/test_inbox.py
- **Category:** test-quality
- **Source:** re-review agent (round 2, confirmed by mutation runs)
- **Round found:** 2
- **Resolution:** fixed (round 3)

**What is wrong:** After I9 moved sanitization to per-field calls, linked-issue labels, URL, repository, `added_at` and `added_by_type` could lose sanitization with no failing test (FR-008).
**How it was resolved:** `test_every_recorded_label_fact_is_sanitized` feeds control and format characters into every recorded field.

### I15
- **Severity:** Important
- **File:** review/core/commands/inbox.md:153 ("Stale close date", first sentence)
- **Category:** external (spec compliance)
- **Source:** codex
- **Round found:** 4 (final re-review)
- **Resolution:** remaining (clear-cut fix)

**What is wrong:** "A stale label is one whose name or description says the item had no recent activity and may be closed for that reason." A label that marks inactivity on a project that never auto-closes is then not a stale label at all.
**Why this matters:** Such items lose the "stale since <date>" state, contradicting US2 scenario 3, FR-012 and the "Stale PR that never closes" edge case, which expect the state to show without an attention item. This deviation predates the review; the initial compliance pass missed it.
**What needs to happen:** Change the sentence to, for example, "A stale label is one whose name or description says the item has had no recent activity, whether or not it says the item will be closed for that reason," and add a phrase assertion in `StaleContract`.

### Minor findings

| ID | File | Source | Finding | Resolution |
|---|---|---|---|---|
| M1 | inbox.py | correctness, codex, architecture | A null label-event node kept `label_events_complete` true and let an older adding event stand in for a lost newer one (FR-002 "never guessed") | fixed r1 (null and malformed events are gaps) |
| M2 | inbox.py:641 | codex (r1, r4; verified) | `TRIAGE_PLUS` (deprecated alias of `MODERATE`) becomes unknown permission and suppresses acceptance advice for the run | remaining, clear-cut: map it to `MODERATE` |
| M3 | inbox.md | security | A label name with a backtick breaks the header code span | fixed r1 |
| M4 | inbox.md Boundaries | security, architecture | Labels missing from the canonical untrusted-text list; no rule against writing label text into `jq` filters | fixed r1 |
| M5 | inbox.py `collect_repository_context` | production | Up to five 30-second requests with no time budget before discovery | remaining, clear-cut: give the step a deadline and its own timeout message |
| M6 | inbox.py `hydrate` | architecture | `context_complete` decided by warning-text prefixes | fixed r1 (structural split by alias) |
| M7 | inbox.py `hydrate` | architecture | Comment claimed labels inform display only | fixed r1 |
| M8 | inbox.py | architecture | Completeness rule duplicated in `normalize_detail` and `read_connection` | remaining, clear-cut refactor (partly shared via `connection_total`) |
| M9 | inbox.py `attach_label_facts` | architecture | Function handles three concerns with reused local names | remaining, clear-cut refactor (style) |
| M10 | inbox.py `hydrate` | architecture | Unused `repository=None` default | fixed r2 |
| M11 | inbox.md rows | architecture | "The user's own" meant authored-or-assigned in one row and authored in the next | fixed r1 |
| M12 | README.md | architecture | Overclaimed next steps for own items | fixed r1 |
| M13 | tests | test-quality | Linked issue with null repository untested | fixed r1 |
| M14 | tests | test-quality | Null repository data untested | fixed r1 |
| M15 | tests | test-quality | SC-006 denylist case-sensitive | fixed r1 |
| M16 | tests | test-quality | Phrase tests missed operative clauses | fixed r1 |
| M17 | tests | test-quality | Request-count test filtered by query name only | fixed r1 (total call count) |
| M18 | inbox.md | re-review r1 | The I8 fix narrows FR-013 and clarification Q6 | remaining, ambiguous: spec evolution |
| M19 | inbox.md | re-review r1 | "Acceptance unknown" replaced collected stale or needs-triage states | fixed r2 |
| M20 | inbox.md | re-review r1 | "Acceptance unknown" and the cut-off rule are not in FR-009, FR-014, FR-015, FR-019 | remaining, ambiguous: spec evolution |
| M21 | inbox.md | re-review r1 | Unreadable label facts had no rule ("more exist", "no linked issue was found" could be false) | fixed r2, r3 |
| M22 | tests | re-review r1 | Malformed-event gap untested | fixed r2 |
| M23 | inbox.md "Commented since stale" | codex r3 | Promises the bot drops the label; `actions/stale` can be configured not to | remaining, ambiguous: FR-011 states this |
| M24 | tests | re-review r2 | Raw-name alignment with skipped nodes untested | fixed r3 |
| M25 | inbox.md | re-review r2 | Unreadable labels also matched the cut-off rule | fixed r3 |
| M26 | inbox.md | re-review r2 | Unreadable-label caveat applied to Discussions, PRs, runs without an acceptance step | fixed r3 |
| M27 | inbox.py | codex r4 | Acceptance label identity can collide after sanitizing; matching should use label IDs | remaining, clear-cut but low value (labels are maintainer-created) |
| M28 | tests | re-review r3 | `connection_total` bool guard and a `filteredCount` above the collected events untested | remaining, clear-cut: two test cases |
| M29 | inbox.md row 126 | re-review r3 | A linked issue whose labels could not be read silently gets no acceptance request | remaining, clear-cut: add a disclosure sentence and phrase test |
| M30 | inbox.md "Unreadable labels" | re-review r3 | Acceptance caveat still fires for assigned-only issues and unknown permission | remaining, clear-cut: narrow to authored issues with known permission |

## Notable Observations

### NOTABLE-1
- **File:** review/core/scripts/inbox.py:383-397
- **Category:** architecture
- **Source:** re-review agent (round 1)
- **Description:** `labelFacts` groups the nullable `labels` and `linkedIssues` with the non-null `timelineItems`, so a timeline failure also loses current labels and linked issues.
- **Rationale:** A third alias for the timeline alone would keep labels and linked issues on a timeline failure, still within one request.

## Goal Alignment

Skipped: no pull request exists for the branch.

## Post-Fix Spec Coverage

Code was removed during the fix loop (label fields from the conversation selection, warning-prefix matching, `LABEL_PATHS`, the normalized-facts path). All 24 functional requirements were re-checked afterwards and remain implemented; FR-005/SC-004 (one detail request per item) is pinned by a total-call-count test. No requirement was dropped.

| Requirement | Implementation | Status |
|---|---|---|
| FR-001 to FR-008 | `detail_query` (`labelFacts` alias), `attach_label_facts`, `collect_repository_context`, `connection_total`, `cleaned` | ✓ |
| FR-009 to FR-018 | inbox.md section 3 and "Labels and triage state" | ✓ except I15 (stale-label definition, pre-existing) and M18 (FR-013 fallback narrowed on purpose) |
| FR-019 to FR-023 | inbox.md section 4 and 6b | ✓ |

## Test Suite Results

| Round | Command | Exit | Failures | Status |
|-------|---------|------|----------|--------|
| baseline | `python3 -B tests/test_inbox.py` / `tests/test_inbox_report.py` | 0 / 0 | 0 | 64 and 68 tests passed |
| baseline | `make test` | 0 | 0 | 1967 passed (210 tests) |
| 1 | inbox suites / `make test` | 0 | 0 | 71 and 72 passed; 1967 passed |
| 2 | inbox suites / `make test` | 0 | 0 | 73 and 74 passed; 1967 passed |
| 3 | inbox suites / `make test` | 0 | 0 | 76 and 74 passed; 1967 passed |

Test suite passed in all fix rounds. No test-originated findings.

## Remaining Findings

- **I10** (Important, ambiguous): needs an FR-010 decision on an upper bound for the stale-notice window. Not a blocker.
- **I15** (Important, clear-cut): one-sentence fix to the stale-label definition in inbox.md plus a phrase test. Not a blocker. Found by the final re-review after the third fix round, so the loop could not apply it.
- **Minor, clear-cut:** M2, M5, M8, M9, M27, M28, M29, M30.
- **Minor, ambiguous (spec evolution):** M18, M20, M23.

## Resolution after the review (2026-12-09)

Resolved: I10, I15, M2, M18, M20, M23, M29, M30 (see REVIEW-CODE.md, "Resolution after the review"). Still open, minor and optional: M5, M8, M9, M27, M28.
