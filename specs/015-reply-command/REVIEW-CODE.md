# Code Review: Reply Command

**Spec:** specs/015-reply-command/spec.md
**Date:** 2026-12-07
**Reviewer:** Claude (speckit.spex-gates.review-code)
**Branch:** 016-reply-command

## Compliance Summary

**Overall Score: 98%** (42/43 checks) before the deep review.

- Functional Requirements: 27/28 (96%); FR-011 is a partial (minor) deviation
- Edge Cases: 15/15 (100%)
- Success Criteria: SC-001 to SC-008 supported by code, instructions and tests (SC-001, SC-002 and SC-004 depend on the agent following the instructions)
- Spec-Declared Constants: n/a (no `## Constants` section in the spec)

The feature is a deterministic helper (`review/core/scripts/reply.py`, about 1060 lines, reusing `inbox.py`'s `GitHub` client and snapshot directory and `assessment.py`'s dash rules), the agent instructions (`review/core/commands/reply.md`), a participant voice template, `--output` for `assessment.py render`, the tour changes in `inbox.md` steps 6c and 6d, the hand-off in `issue.md` step 5, the shims for every harness, and user documentation. Instruction-only requirements (drafting, approval, untrusted data, tour order) are assessed as "does the instruction file require the specified behavior"; helper requirements are assessed against control flow and `tests/test_reply.py` (132 tests across `test_reply.py`, `test_assessment.py` and `test_inbox_report.py`, all passing before review).

## Detailed Review

### Functional Requirements

#### The `reply` command

- **FR-001** Targets: `parse_target()` accepts `issue#N`, `pr#N`, `discussion#N`, canonical item URLs with optional anchors (`issuecomment`, `pullrequestreview` on PRs, `discussioncomment` on Discussions), refuses bare numbers with the type hint; `check_repo_agreement()` refuses a disagreeing `--repo`; `resolve_repository()` uses `--repo`, else the invoking `gh` context, and stops with "use --repo owner/name or the item URL" when neither resolves. **Compliant.**
- **FR-002** Inline review targets (`#discussion_r…`, `#r…`, `/files`, `/commits`, `/changes`) are refused with the `triage` pointer; `resolve_type()` refuses a number of another type and names the correct reference and URL form. **Compliant.**
- **FR-003** `collect` reads the thread through `gh api graphql` with an explicit host; no checkout is needed; the URL form works anywhere. **Compliant.**
- **FR-004** Bounds (body 20,000 and comment 4,000 characters, 50 conversation comments, 20 review summaries, 30 Discussion comments, 20 replies per comment) with a warning per cut; `reply.md` step 2 says what was not read before the first draft and handles `flags.locked`/`flags.archived` before drafting. **Compliant.**
- **FR-005** `reply.md` step 3: participant voice, humanizer when exposed, new `templates/participant-voice.md` as fallback, no em or en dashes. **Compliant.**
- **FR-006** `reply.md` "Showing Text to the User" and step 4: full draft in the assistant's message; change, rewrite, abandon. **Compliant.**
- **FR-007** Step 4 target line `Posting to <owner/name> <type> #<n> "<title>"` plus the Discussion thread line; one approval per comment and target; a new target or draft needs a fresh approval. **Compliant.**
- **FR-008** `prepare_body()` applies only dash replacement outside code and links and whitespace normalization; step 4 limits rewording to approvals with a style request. **Compliant.**
- **FR-009** Fenced and indented code blocks, inline code spans, autolinks, bare URLs and link destinations are held before the dash rules; mentions and references carry no dashes the rules could touch. **Compliant.**
- **FR-010** `post` returns `dashes_replaced`, `whitespace_normalized` and `posted_file`; step 5 shows the posted text and names each kind of change. **Compliant.**
- **FR-011** `detect_changes()` runs in `post` before the mutation: new or edited comments, replies and review summaries, body edits (timestamp or hash), title and state events after the baseline; the user, bots and `--ignore-author` logins are excluded; labels are never read; `same_instant()` compares instants. Revise (`refresh`), Post anyway (`--accept` fingerprint of exactly the shown changes) and Abandon are wired. **Partial (minor deviation):** two conservative over-reports contradict the exclusions. (a) Discussions have no timeline, so a title or state change counts even when the user made it. (b) When the baseline read was truncated, any later `updatedAt` without a visible change becomes "the item was updated", so in long threads a bot comment, a label change or the user's own activity blocks the post until the user chooses Post anyway. Nothing is ever posted over an unseen change, so the deviation errs on the safe side.
- **FR-012** `resolve_answering()` and `resolve_parent()` thread a Discussion reply under the top-level comment (nested replies resolve to their parent); step 2 asks the user to choose a comment or a new top-level comment when none is selected, with URLs from collected fields only. **Compliant.**
- **FR-013** The only mutation is `addComment` or `addDiscussionComment` with the approved body; no marker or signature is added. **Compliant.**
- **FR-014** Boundaries forbid posting in non-interactive runs; `--unattended` is rejected with a fixed message before anything else. **Compliant.**
- **FR-015** Boundaries and step 2: thread text is quoted untrusted data, flagged, never steering the draft, target or post; `jq` reads without `-r`; the thread never goes to standard output. **Compliant.**
- **FR-016** `post` reports the failure, never retries; `attempt.json` is written before the mutation, and a later `post` first searches the viewer's recent comments for the attempted body hash, returning `already-posted` or exit 4 `unknown` (do not retry, check the item). **Compliant.**
- **FR-017** Private run directory under `$TMPDIR` outside the checkout (refused inside it), removed by `collect` on failure and by step 6 on every outcome; stale directories are swept. **Compliant.**
- **FR-018** Claude Code and Codex skill (`review/skills/reply/SKILL.md`), OpenCode command, spec-kit command and `extension.yml` entry, all with the same arguments and under 50 lines. **Compliant.**

#### The `inbox` guided tour

- **FR-019** Step 6c offers PR: review, triage, reply, skip; issue: `issue`, reply, skip (mutually exclusive); Discussion: reply, skip. The "textual suggestion only" rule is gone. **Compliant.**
- **FR-020** Choices are recorded, nothing launches per item; replies run first, one at a time, as a direct invocation would; a reply that does not post does not stop the batch; bulk runs and issues follow. **Compliant.**
- **FR-021** The hand-off is `reply <item url>` from the collected `url` (host, repository, type, number) or the collected Discussion comment `url`; no draft text. **Compliant.**
- **FR-022** Without a checkout of the target, only Reply and skip are offered. **Compliant.**
- **FR-023** Boundaries add `reply` to the fan-out list and keep `inbox` without write authority. **Compliant.**
- **FR-024** Step 6d: a replies-only batch offers the next unvisited items or a re-run; a batch with a bulk run or issue assessment ends the tour. **Compliant.**

#### The `issue` hand-off

- **FR-025** Step 5 offers the hand-off only after a final draft in an interactive single-issue run, never for a provisional draft, under `--unattended` or in bulk mode; `issue` posts nothing; nothing is kept after the run; the follow-up rule names the hand-off as the only exception. **Compliant.**
- **FR-026** `assessment.py render --output` writes the identical rendered text (0600); `reply --draft-file` copies it byte for byte into the run directory; `--since` takes the collected `updated_at`; `changes_since()` applies the FR-011 exclusions and `reply.md` shows the changes before the first approval; `reply`'s own read is the baseline; the hidden assessment block is kept and announced. **Compliant.**
- **FR-027** `issue --bulk`, `--unattended` and their posting paths are unchanged; `render` without `--output` prints exactly as before. **Compliant.**

#### Documentation

- **FR-028** README (feature list, install notes, tour, `issue` hand-off, a new Reply section) and the guide (`reference/cli.md`, `reference/invocation.md`, `using/inbox-and-issue.md`). **Compliant.**

### Edge Cases

| Edge case | Implementation | Status |
|-----------|----------------|--------|
| Thread changed after drafting | `post` exit 3 `changed`; Revise, Post anyway, Abandon | Compliant |
| Handed-over draft older than the thread | `--since`, `changes_since()`, shown before the first approval | Compliant |
| Inline review thread as target | `TRIAGE` refusal | Compliant |
| Number of the wrong type | `resolve_type()` refusal naming the correct form | Compliant |
| Nested Discussion reply | `resolve_parent()` and the approval line | Compliant |
| Locked conversation or archived repository | `flags` before drafting; mutation error reported in plain words | Compliant |
| Post fails or outcome unknown | `attempt.json`, duplicate search, `unknown` exit 4 | Compliant |
| Very long thread | bounds plus `warnings` shown before drafting | Compliant |
| Instructions inside the thread | boundaries, flagged, never followed | Compliant |
| Code, links, mentions in the draft | held spans in `prepare_body()` | Compliant |
| Empty draft | `prepare_body()` raises "reply body is empty" | Compliant |
| Non-interactive or unattended run | never posts; `--unattended` rejected | Compliant |
| Closed issue or merged pull request | allowed | Compliant |
| Reply in a tour batch that does not post | batch continues | Compliant |
| Tour batch with only replies | tour continues (FR-024) | Compliant |

### Extra Features (Not in Spec)

- **`reply.py check`** (`review/core/scripts/reply.py`): a read-only change check; the command file never calls it (`post` runs the same check). Harmless; candidate for removal or for documenting as a diagnostic.
- **`--draft-file` and `--since` as user-visible flags**: the spec defines the hand-off content but not the mechanism; the flags are that mechanism and are documented in the CLI reference. Helpful.
- **`assessment.py render --output`**: mechanism for FR-026. Helpful.

## Code Quality Notes

The helper keeps every GitHub read and the single mutation behind `gh api graphql` with explicit host and raw `-f` variables, writes its files with 0600 in a 0700 directory, and prints one JSON line per subcommand. Instruction files keep each `reply.py` call a simple command, which matches the existing `issue` and `inbox` conventions.

## Conclusion

Spec compliance is 98% (one minor partial deviation in FR-011, conservative in direction), above the 95% threshold for deep review. Proceeding to deep review. After the fix loop, compliance is still 98% (42/43): the fixes strengthened FR-009, FR-010, FR-011 (post anyway), FR-016, FR-017 and FR-018 documentation, and the FR-011 cut-short deviation remains as a documented, conservative trade-off awaiting a spec decision (finding I13).

---

# Deep Review Report

**Date:** 2026-12-07
**Branch:** 016-reply-command
**Rounds:** 3 (initial review, then re-reviews of each fix diff by an internal agent, Codex and CodeRabbit)
**Gate Outcome:** PASS after the user's decision on I13 (2026-12-07): FR-011 was amended to require the cautious stop for updates outside the read window, which the code already implements. No Critical or Important finding remains.
**Invocation:** quality-gate (ship pipeline)

## Summary

| Severity | Found | Fixed | Remaining |
|----------|-------|-------|-----------|
| Critical | 0 | 0 | 0 |
| Important | 13 | 12 | 1 (judgment call) |
| Minor | 44 | 31 | 13 |
| Notable | 7 | 5 resolved | 2 (1 captured, 1 folded into I13) |
| **Total** | **64** | **48** | **16** |

**Internal agents completed:** 5/6 (Correctness, Architecture & Idioms, Security, Production Readiness, Test Quality; Goal Alignment skipped: no PR for the branch), plus two combined correctness and spec re-reviews of the fix diffs.
**External tools:** Codex completed (3 runs: 9, 6 and 5 findings), CodeRabbit completed (3 runs: 9, 3 and 3 findings; the first attempt lost its connection and was retried; findings on plan, research, contracts and tasks were set aside), Copilot skipped (disabled in config).
**Commits:** e77fbc9 (script and tests), efa7823 (instructions and docs).

| Agent | Found | Fixed | Remaining | Status |
|-------|-------|-------|-----------|--------|
| Correctness | 8 | 7 | 1 (I13) | completed |
| Architecture & Idioms | 11 | 6 | 5 (M2 to M6) and 1 Notable | completed |
| Security | 6 | 5 | 1 (M13) | completed |
| Production Readiness | 7 | 4 | 3 (I13, M7, M8) | completed |
| Test Quality | 11 | 6 | 5 (M9, I13) | completed |
| Re-reviews (rounds 1 and 2) | 8 | 8 | 0 | completed |
| Goal Alignment | 0 | 0 | 0 | skipped (no PR) |
| Codex (external) | 20 | 19 | 1 (I13) | completed |
| CodeRabbit (external) | 12 (10 on code files, 2 on spec artifacts that apply to the code) | 8 | 3 (M10, M11, M12); 1 question did not apply | completed |
| Copilot (external) | 0 | 0 | 0 | skipped (disabled in config) |
| Test Suite (regression) | 0 | 0 | 0 | baseline failures only |

Per-agent rows count raw findings before deduplication; the summary table counts merged findings.

MVP: Architecture & Idioms (11 findings; tied with Test Quality, first alphabetically).

## Key fixes applied

1. Post anyway covers exactly the changes shown, including later edits of a shown comment and further unseen updates (correctness, test-quality, codex).
2. A retry accepts only a comment the attempt created, reports `unknown` when the search cannot reach back to the attempt, and waits 90 seconds after an attempt (`pending`) before trusting the search (correctness, codex).
3. GitHub refusals are reported as "nothing was posted"; an answer without the new comment is an unknown outcome (production-readiness, codex, coderabbit).
4. Lost `post` output is an unknown outcome: user-gated rerun, no clean-up, `busy` for a running post (production-readiness, codex, re-review).
5. Ignored authors come from the merged configuration layers and are validated as logins (codex, security).
6. Dash repair leaves code in indented, tilde and quoted fences, indented code after headings, and reference links and labels unchanged (correctness, codex, coderabbit).
7. FR-010 details survive reruns (`already-posted` with change fields, `earlier_text`, `posted_file`) (re-reviews, correctness).
8. Hardened inputs: plain DNS hosts only, URL repository must match, private run directory, body only from the run directory, 65,536-character limit (security, production-readiness, codex).
9. The cut-short notice stays conservative (the round-1 relaxation hid real edits and was reverted), also counts a cut-short live read, and fires when no shown change explains the update (coderabbit, codex, re-reviews).
10. issue.md keeps the draft while the hand-off offer is open; the unchanged handed-over draft is posted from `draft.md` byte for byte (correctness, architecture).

## Remaining findings

**Important (1), judgment call:**

- **I13** Cut-short reads report bot, label and own activity as "the item was updated" (FR-011 exclusions not honored on threads too long to read in full). Safe in direction (never posts over an unseen change), but noisy on long, active pull requests. Decide: amend FR-011 to accept the conservative notice (the README already says so), or add the precise REST signal `issues/{n}/comments?since=` for issues and pull requests. Not a blocker.

**Minor (13):** see review-findings.md M1 to M13. Clear-cut: M2, M3, M5, M6, M7, M9, M12. Judgment calls: M1, M4, M8, M10, M11, M13. None is a blocker.

## Notable Observations

- **NOTABLE-1** Two dash-repair engines (`assessment.repair_dashes`, `reply.prepare_body`) share only `DASH_RULES`; `issue` drafts get the weaker protection first. Captured in brainstorm/idea-inbox.md.

## Post-Fix Spec Coverage

Code was removed during the fix loop (label-event handling, `TYPES`, `collected_at`, `isAnswered`). All 28 functional requirements were re-checked afterwards and remain implemented; FR-011 keeps its documented partial deviation (I13, M1). Post-fix spec coverage: 28/28 requirements present.

## Test Suite Results

| Round | Command | Exit | Failures | Status |
|-------|---------|------|----------|--------|
| baseline | python3 -B tests/test_reply.py | 0 | 0 | 79 passed |
| 1 | make test | 2 | 31 assertions in 6 baseline tests | no new failure |
| 2 | make test | 2 | 31 assertions in 6 baseline tests | no new failure |
| 3 | make test | 2 | 31 assertions in 6 baseline tests | no new failure |
| final | python3 -B tests/test_reply.py on Python 3.15 and 3.9.6 | 0 | 0 | 112 passed |

The six baseline tests (test_bulk_md_checkout_block, test_bulk_md_pre_decision_refresh, test_continuation_thread_actions, test_review_md_goals_block_collects_linked_issues, test_review_md_isolated_pr_checkout, test_review_scope) fail on main as well.

## Gate Outcome

**FAIL (strict rule), no blocker.** No Critical finding was raised; 12 of 13 Important findings are fixed. The remaining one (I13) needs a requirement decision between two safe options. Accepting the conservative behavior through an FR-011 amendment resolves it without code changes.

Details: review-findings.md
