# Deep Review Findings

**Date:** 2026-12-07
**Branch:** 016-reply-command
**Rounds:** 3 (initial review, then re-reviews of each fix diff)
**Gate Outcome:** FAIL (strict rule: one Important finding remains; it is a requirement-interpretation decision, not a code defect)
**Invocation:** quality-gate (ship pipeline)

## Summary

| Severity | Found | Fixed | Remaining |
|----------|-------|-------|-----------|
| Critical | 0 | 0 | 0 |
| Important | 13 | 12 | 1 (judgment call) |
| Minor | 44 | 31 | 13 |
| Notable | 7 | 5 resolved | 2 (1 captured, 1 folded into I13) |
| **Total** | **64** | **48** | **16** |

Counts are after deduplication across agents and external tools. Findings filed on spec artifacts (plan, research, contracts, tasks) were counted only when they describe the code (M10, M11); the rest were set aside.

**Internal agents completed:** 5/6 (Correctness, Architecture & Idioms, Security, Production Readiness, Test Quality; Goal Alignment skipped: no PR for the branch), plus two combined correctness and spec re-reviews of the fix diffs.
**External tools:** Codex completed (3 runs: 9, 6 and 5 findings), CodeRabbit completed (3 runs: 9, 3 and 3 findings; the first attempt dropped its connection and was retried), Copilot skipped (disabled in config).

## Findings: Important (fixed)

### I1: Post anyway covered changes the user had not seen
- **Severity:** Important **Confidence:** 85 **Category:** correctness (FR-011)
- **File:** review/core/scripts/reply.py (fingerprint, _change, detect_changes)
- **Source:** correctness (also test-quality, codex; codex round 3 for the cut-short variant)
- **Resolution:** fixed in e77fbc9

**What was wrong:** the `--accept` fingerprint hashed only kind, id and time of each change. A new comment edited after it was shown kept the same fingerprint, so "post anyway" posted over text the user never saw. A round-3 variant made the cut-short "item was updated" notice ignore further updates.

**Why it matters:** FR-011 says post anyway accepts exactly the changes shown and any further change triggers the check again.

**How it was resolved:** changes carry `edited_at`, which the fingerprint hashes; the cut-short notice keeps the update time in `at`. Tests cover both.

### I2: A retry took an identical older comment as proof that the attempt posted
- **Severity:** Important **Confidence:** 70 **Category:** correctness (FR-016)
- **File:** review/core/scripts/reply.py (find_duplicate, _post)
- **Source:** correctness (also codex)
- **Resolution:** fixed in e77fbc9

**What was wrong:** after a failed attempt, any viewer comment with the same body among the last 50 counted as the earlier attempt, so a short reply ("Thanks!") written earlier made `reply` report `already-posted` and drop the approved reply.

**How it was resolved:** the attempt records the ids read right before sending and the item's update time; matches must be new on both counts.

### I3: The duplicate search could miss the attempt and post a second comment
- **Severity:** Important **Confidence:** 75 **Category:** correctness (FR-016, SC-008)
- **File:** review/core/scripts/reply.py (find_duplicate)
- **Source:** codex (P1)
- **Resolution:** fixed in e77fbc9

**What was wrong:** the search reads the last 50 comments; when 50 or more arrived after the attempt, "not found" was taken as "not posted".

**How it was resolved:** when the window is full and does not reach back to the attempt, the search raises and `post` exits 4 `unknown`.

### I4: Lost `post` output could lead to "nothing was posted" and the loss of the attempt record
- **Severity:** Important **Confidence:** 75 **Category:** production-readiness (FR-016, SC-008)
- **File:** review/core/commands/reply.md (step 5, step 6)
- **Source:** production-readiness (also correctness re-review, codex round 3)
- **Resolution:** fixed in e77fbc9 and efa7823

**How it was resolved:** a lost result is an unknown outcome: the user is told, nothing is cleaned up, and only on **Check and retry** the identical `post` runs again, which reports `already-posted`, `pending`, `busy`, `unknown`, or checks before it sends. A busy per-run lock returns `busy` (exit 4) instead of an error.

### I5: Every mutation failure was reported as "maybe posted"
- **Severity:** Important **Confidence:** 70 **Category:** production-readiness (FR-016, edge case "locked conversation")
- **File:** review/core/scripts/reply.py (_post), review/core/scripts/inbox.py (GitHub.call)
- **Source:** production-readiness (also codex round 2)
- **Resolution:** fixed in e77fbc9

**How it was resolved:** `GitHub.call` attaches the GraphQL errors of a failed request; refusals with a known pre-write type (FORBIDDEN, UNPROCESSABLE, NOT_FOUND, RATE_LIMITED, INSUFFICIENT_SCOPES) report "GitHub refused the comment ... Nothing was posted." and drop the attempt record; any other failure keeps it.

### I6: A rerun could race a mutation GitHub was still processing
- **Severity:** Important **Confidence:** 75 **Category:** correctness (FR-016, SC-008)
- **File:** review/core/scripts/reply.py (_post)
- **Source:** codex round 2 (P1)
- **Resolution:** fixed in e77fbc9

**How it was resolved:** for 90 seconds after an attempt, `post` neither searches nor sends and answers `pending` with the wait time; reply.md lets the user decide when to run it again.

### I7: Ignored authors were read without merging the configuration layers
- **Severity:** Important **Confidence:** 80 **Category:** correctness (FR-011, Assumptions)
- **File:** review/core/commands/reply.md (step 1)
- **Source:** codex
- **Resolution:** fixed in efa7823

**How it was resolved:** `resolve_config_init` runs first, as in `review`; each configured login is validated before it reaches a command (also enforced by `--ignore-author` parsing).

### I8: A mutation answer without the new comment was reported as posted
- **Severity:** Important **Confidence:** 70 **Category:** correctness (SC-002)
- **File:** review/core/scripts/reply.py (_post)
- **Source:** coderabbit
- **Resolution:** fixed in e77fbc9

**How it was resolved:** a missing URL is an unknown outcome; the attempt record stays for the next check.

### I9: Reruns lost the FR-010 report of what changed
- **Severity:** Important **Confidence:** 85 **Category:** correctness (FR-010)
- **File:** review/core/scripts/reply.py (_post), review/core/commands/reply.md
- **Source:** correctness re-review round 1 (also correctness, re-review round 2)
- **Resolution:** fixed in e77fbc9

**How it was resolved:** `already-posted` returns the recorded dash and whitespace changes, `earlier_text`, and `posted_file`; a record write failure becomes a warning, not an error.

### I10: Dash repair changed code and links (FR-009)
- **Severity:** Important **Confidence:** 85 **Category:** correctness (FR-009)
- **File:** review/core/scripts/reply.py (prepare_body, _code_blocks)
- **Source:** correctness, codex (rounds 1 to 3), coderabbit round 3
- **Resolution:** fixed in e77fbc9

**How it was resolved:** fences indented any amount (list items) or inside blockquotes, closing only in the opener's container and indentation, ending with their blockquote; indented code after headings; reference link definitions and labels at both sites. Each case has a test.

### I11: The first fix for I13 let visible activity hide an earlier unseen edit
- **Severity:** Important **Confidence:** 80 **Category:** correctness (FR-011, SC-003)
- **File:** review/core/scripts/reply.py (detect_changes)
- **Source:** coderabbit round 2 (also codex round 2, correctness re-review)
- **Resolution:** fixed in e77fbc9 (round-1 relaxation reverted)

**What was wrong:** round 1 let bot, label and own activity explain a newer `updatedAt` on a cut-short read; because `updatedAt` is a maximum, that masked a hidden human edit made earlier.

**How it was resolved:** reverted to the conservative notice; label events left the timeline query (they had also crowded out state events); the live read counts as cut short too.

### I12: A visible change suppressed the cut-short notice
- **Severity:** Important **Confidence:** 75 **Category:** correctness (FR-011, SC-003)
- **File:** review/core/scripts/reply.py (detect_changes)
- **Source:** coderabbit round 3
- **Resolution:** fixed in e77fbc9

**How it was resolved:** the notice is added whenever `updatedAt` is later than the newest shown change, not only when no change is visible.

## Findings: Important (remaining)

### I13: Cut-short reads count bot, label and own activity as "the item was updated"
- **Severity:** Important **Confidence:** 78 **Category:** spec compliance (FR-011)
- **File:** review/core/scripts/reply.py (detect_changes)
- **Source:** production-readiness (also correctness, codex, test-quality)
- **Resolution:** resolved by spec amendment: the user chose option (a) on 2026-12-07, and FR-011 now requires the cautious "the item was updated" stop for updates outside the read window. The code already behaves this way.

**What is wrong:** on a thread `reply` could not read in full (more than 50 conversation comments, 20 review summaries, 30 Discussion comments, or 20 replies on one comment), any `updatedAt` bump that no shown change explains is reported, including one caused by a bot, the user or a label. FR-011 says those do not count. On an active pull request, a further bump during the user's decision needs another look.

**Why it is not simply fixed:** `updatedAt` is the only signal for edits outside the read window, and it is a maximum: treating visible excluded activity as an explanation hides an earlier human edit (I11), which breaks SC-003. The current behavior never posts over an unseen change.

**What needs to happen:** decide one of: (a) accept the conservative behavior and amend FR-011 ("on a cut-short read, an update no visible change explains counts"); (b) add a precise signal for issues and pull requests, `GET repos/{owner}/{repo}/issues/{n}/comments?since=<baseline>` (conversation comment edits by author), keeping the notice only for Discussions and out-of-window review summaries. The README already documents (a).

## Findings: Minor (fixed)

All in e77fbc9 (script, tests) or efa7823 (instructions, docs):

- `--since` offsets of 24 hours or more raised a traceback (correctness, codex, coderabbit).
- Target URLs with userinfo or non-DNS hosts reached `gh`; a URL that GitHub resolves to another repository was accepted; the approval line did not name a GitHub Enterprise host or escape the title (security).
- `load_run` trusted any directory with the prefix; it now requires the user's own 0700 directory and a valid host (security).
- Configured ignored authors went into commands unvalidated (security).
- `--body-file` accepted any readable file, also through a symlinked `draft.md` (security, codex round 2).
- issue.md's clean-up rule deleted the draft before the hand-off offer; the hand-off used `$ASSESS_TMP` in a fresh shell (correctness, architecture, coderabbit).
- An unchanged handed-over draft was retyped by the agent; it is now posted from `draft.md` (correctness).
- Overlapping `post` calls could both send (codex); a per-run lock returns `busy`.
- Lost `collect` output could pick another session's run directory (codex, security).
- Network guidance covered only `collect` (production-readiness).
- Clean-up depended on a shell variable and its guard missed `..` components, then matched any `..` in a name (production-readiness, security, codex round 3).
- reply.md did not model usage errors, warnings, `refresh` failures, or the post baseline after Revise (architecture).
- `refresh` accepted an unused `--ignore-author`; `check` was undocumented (architecture).
- Dead `TYPES`, `isAnswered` and the misnamed `collected_at` (architecture).
- No check of GitHub's 65,536-character limit before the attempt (production-readiness).
- Command lists in install.md, reference/index.md and speckit-guide.md omitted `reply`; the inline-reply design was not marked superseded (architecture, coderabbit).
- `earlier_text` was not kept for reruns; the live read was ignored for the cut-short notice; the `busy` rerun was automatic (correctness re-review round 2).
- Tests: `-f` raw body, rendered issue draft end to end, closed and merged items, ignored author on the post path, sentence-bound command contracts, the first half of the `--reply-to-url` refusal test, private run directory (test-quality).

## Findings: Minor (remaining)

| # | Finding | Source | Kind |
|---|---------|--------|------|
| M1 | Discussions have no timeline, so a title or state change by the user counts (FR-011). | review-code | judgment call (API limitation, conservative) |
| M2 | `detect_changes` and `changes_since` duplicate their rules; `changes_since` has no Discussion fallback (the hand-off is issue-only). | architecture | clear-cut refactor |
| M3 | `resolve_answering` and `resolve_parent` walk replies separately. | architecture | clear-cut refactor |
| M4 | Repository resolution duplicates `inbox.collect` (port handling already differs). | architecture | judgment call (shared helper across modules) |
| M5 | `write_private` and `assessment.write_output` are near-identical atomic writers. | architecture | clear-cut |
| M6 | Unused snapshot `bounds` and `pageInfo` fields. | architecture | clear-cut |
| M7 | The body travels as one argv element; on Linux a body over 128 KiB (multibyte text near GitHub's limit) fails. | production-readiness | clear-cut (send via `--input`, touches the shared client) |
| M8 | A Discussion comment outside the read window cannot be answered by its URL. | production-readiness | judgment call (design) |
| M9 | Test gaps: the fake gh does not project queries; one Discussion parent in the fixture; the invoking directory and the clean-up block are not executed in tests; `changes_since` truncation branch; viewer or item changed guards. | test-quality | clear-cut |
| M10 | Trailing spaces at the very end of a final code line are trimmed by whitespace normalization. | coderabbit | judgment call (FR-008 normalization vs FR-009) |
| M11 | An edit by someone else followed by the user's re-edit is attributed to the user (GitHub exposes only the last editor). | coderabbit | judgment call (API limitation) |
| M12 | 21 or more replies sharing the attempt's timestamp could let an unseen identical reply pass as the attempt. | coderabbit | clear-cut (contrived) |
| M13 | `--draft-file` accepts any readable file (it is shown in full before approval). | security | judgment call |

## Notable Observations

### NOTABLE-1
- **File:** review/core/scripts/reply.py, review/core/scripts/assessment.py
- **Category:** architecture
- **Source:** architecture
- **Description:** two dash-repair engines share only `DASH_RULES`; `issue` drafts pass the weaker one first.
- **Rationale:** one shared `protect(text)` would give every posted draft the same FR-009 protection. Captured in brainstorm/idea-inbox.md.

Resolved Notables: clean-up guard traversal (security, fixed), "the thread never goes to standard output" overstating the boundary and the unescaped title (security, fixed), cut-short masking (two re-reviews, fixed as I11), the automatic `busy` rerun (re-review, now user-gated). The test-quality Notable on the cut-short test is folded into I13.

## Post-Fix Spec Coverage

The fix rounds removed code (label-event handling, `TYPES`, `collected_at`, `isAnswered`). Every FR implementation was re-checked afterwards: target parsing, type resolution, bounded reads, change detection, Discussion threading, duplicate search, posting, refresh, collect, the tour rules in inbox.md and the hand-off in issue.md are present. All 28 requirements verified; FR-011 keeps the partial deviation of I13 and M1.

## Test Suite Results

| Round | Test Command | Exit Code | Failures | Status |
|-------|-------------|-----------|----------|--------|
| baseline | python3 -B tests/test_reply.py | 0 | 0 | 79 passed |
| 1 | make test | 2 | 31 assertions in 6 tests | baseline failures only |
| 2 | make test | 2 | 31 assertions in 6 tests | baseline failures only |
| 3 | make test | 2 | 31 assertions in 6 tests | baseline failures only |
| final | python3 -B tests/test_reply.py (3.15 and 3.9.6) | 0 | 0 | 112 passed |

The six failing tests (test_bulk_md_checkout_block, test_bulk_md_pre_decision_refresh, test_continuation_thread_actions, test_review_md_goals_block_collects_linked_issues, test_review_md_isolated_pr_checkout, test_review_scope) fail on main too; no new failure appeared in any round.
