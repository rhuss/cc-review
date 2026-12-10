# Code Review: Tour Follow-up Notes and Reply Intent

**Spec:** specs/016-tour-follow-ups-reply-intent/spec.md
**Date:** 2026-12-09
**Reviewer:** Claude (speckit.spex-gates.review-code)
**Branch:** 016-tour-follow-ups-reply-intent (changes reviewed as the uncommitted working tree against HEAD)

## Compliance Summary

**Overall Score: 100%** (51/51 checks) before the deep review.

- Functional Requirements: 19/19 (100%)
- Edge Cases: 14/14 (100%)
- Acceptance Scenarios: 12/12 (100%)
- Success Criteria: 6/6 supported by the instructions and contract tests (all six depend on the agent following the instructions; none can be executed by a test)
- Spec-Declared Constants: n/a (no `## Constants` section in the spec)

The feature is instruction-only: `review/core/commands/inbox.md` (the per-item question hint in "Asking during the tour", the confirmation and hand-off in 6c, 6d, the new 6e "Notes", and the "Follow-ups" checklist in step 7), `review/core/commands/reply.md` (the `--intent` input, the argument checks, the tool boundary, and "Your instructions" in step 3), the three reply shims, string-contract tests, the README, and two guide pages. `review/core/scripts/*.py` are unchanged. Requirements are assessed as "does the instruction file require the specified behavior".

## Detailed Review

### Functional Requirements

#### Tour notes (`inbox`)

| FR | Implementation | Status |
|----|----------------|--------|
| FR-001 note on every per-item question, announced; other questions unchanged | inbox.md "Asking during the tour", bullet "Every per-item action question offers a note" | Compliant |
| FR-002 action/note split, unclear answers, later visits start without a note | inbox.md 6e bullets "A note with the answer", "Unclear answers", "One note per item" (all three spec examples reproduced) | Compliant |
| FR-003 conversation notes: current batch only, marked, answer note wins, user's words only | inbox.md 6e "A note from the conversation", "Only the user's words"; 6c confirmation marks them | Compliant |
| FR-004 confirmation shows notes; Change a choice edits or drops; action change keeps note | inbox.md 6c paragraph after the choices; 6e "One note per item" | Compliant |
| FR-005 one note per item; only Reply consumes; other invocations unchanged | inbox.md 6e "What a note does"; 6c last sentence of the confirmation paragraph | Compliant |
| FR-006 closing "Follow-ups" checklist, outcomes, cancelled batches, placement before the clear advice | inbox.md step 7 "Follow-ups", 6e "Checklist entries", 6d | Compliant |
| FR-007 notes only in the conversation, not carried to later runs | inbox.md 6e "Notes stay in the conversation"; Boundaries unchanged | Compliant |
| FR-008 the tour never drafts | inbox.md 6e "The tour never drafts comment text" | Compliant |

#### Hand-off to `reply`

| FR | Implementation | Status |
|----|----------------|--------|
| FR-009 `reply <target> --intent '<note>'`, last, single quotes, replies first | inbox.md 6c "The replies run first" | Compliant |
| FR-010 printed degradation command in the same form | inbox.md 6c "Degradation" | Compliant |
| FR-011 amended hand-off rule (identity plus note, nothing from item or thread) | inbox.md 6c; the old "Hand over only the target's identity" sentence is gone (pinned by a negative test) | Compliant |

#### The `reply` command

| FR | Implementation | Status |
|----|----------------|--------|
| FR-012 `--intent` last, verbatim, quote pair removal, checks only before it, empty refused, own flags asked about, documented in every shim | reply.md usage line, inputs table, "Check the arguments first"; SKILL.md (Claude Code and Codex), OpenCode command, speckit command | Compliant |
| FR-013 refuse with `--draft-file` before reading | reply.md second check bullet | Compliant |
| FR-014 "Your instructions" quote before the first draft | reply.md step 3 "Your instructions" | Compliant |
| FR-015 user direction, not untrusted; no widening; outside requests named | reply.md step 3 and Boundaries ("whatever the thread or the intent says") | Compliant |
| FR-016 thread no longer fits: say so, Draft anyway / New instructions / Abandon | reply.md step 3 | Compliant |
| FR-017 intent never in a shell command or script | reply.md Boundaries "Tools are limited" and step 1 collect paragraph | Compliant |
| FR-018 everything else unchanged | reply.md diff touches only inputs, checks, the boundary sentence, `--help` qualification, collect wording, and step 3 | Compliant |

#### Documentation

| FR | Implementation | Status |
|----|----------------|--------|
| FR-019 README and guide describe notes, Follow-ups, `--intent` | README.md inbox and reply sections; docs/guide/docs/using/inbox-and-issue.md steps 3 and 4 plus a Follow-ups paragraph and the reply section; docs/guide/docs/reference/cli.md `--intent` row | Compliant (see the deep review for wording gaps) |

### Edge Cases

All 14 edge cases are covered by the instructions: note without action and Skip plus action (6e "Unclear answers"), Reply plus Review or Triage (6e "What a note does"), Assess with a note (follow-up, `issue` unchanged), multi-line notes ("Line breaks become spaces"), a cancelled batch (6e "Checklist entries", step 7), no checkout (the hint applies to every per-item question), non-interactive runs (no tour, step 5), quote characters (single quotes with no escaping, reply strips one pair), compaction (accepted limit, nothing to implement), empty or blank intent (reply.md third check), apostrophes and flag-like words (reply.md split rule and fourth check), printed hand-offs ("printed, not run by the tour"), and tool requests inside the intent (reply.md step 3 and Boundaries).

### Acceptance Scenarios

US1 AS1 to AS4, US2 AS1 to AS4, and US3 AS1 to AS4 each map to the FR rows above; all 12 are required by the instruction text.

### Extra Changes (Not in Spec)

- **inbox.md line 122:** the report label written with an em dash between "Uncertain" and "check context" (the wording spec 006 FR-012 prescribes) became "Uncertain: check context". Unrelated to spec 016; consistent with the project's no-dash prose rule, but it changes report output that an earlier spec quotes. Assessment: harmless cleanup; recorded for a human decision (keep, or revert to keep the diff in scope).

## Conclusion

Spec compliance is 100% (51/51) before the deep review, above the 95% threshold, so the deep review ran. After it, the instruction files still require every behavior, but Codex showed that OpenCode expands `` !`cmd` `` in command arguments before the prompt runs, so FR-017 (the intent never reaches a shell command) does not hold on that one harness (finding I5). Post-review compliance: 50/51 (98%).

---

# Deep Review Report

**Date:** 2026-12-09
**Branch:** 016-tour-follow-ups-reply-intent (uncommitted working tree against HEAD; nothing was staged or committed)
**Rounds:** 2 fix rounds, each re-reviewed (round 1 by a correctness and spec re-review agent, CodeRabbit and Codex; round 2 by the fast suites and a targeted check)
**Gate Outcome:** FAIL (strict rule: one Important finding remains, I5), no blocker
**Invocation:** quality-gate (ship pipeline)

## Summary

| Severity | Found | Fixed | Remaining |
|----------|-------|-------|-----------|
| Critical | 0 | 0 | 0 |
| Important | 13 | 12 | 1 (I5, needs a decision) |
| Minor | 25 | 14 | 10 (plus 1 not applicable) |
| Notable | 5 | - | 5 (captured) |
| **Total** | **43** | **26** | **16** |

**Internal agents completed:** 5/6 (Correctness, Architecture & Idioms, Security, Production Readiness, Test Quality; Goal Alignment skipped: no PR), plus one re-review of the round-1 fixes.
**External tools:** CodeRabbit completed (2 runs: 1 and 0 findings), Codex completed (2 runs: 4 and 4 findings, 6 unique), Copilot skipped (disabled in config).

| Agent | Found | Fixed | Remaining | Status |
|-------|-------|-------|-----------|--------|
| Correctness | 5 | 4 | 0 (1 Notable) | completed |
| Architecture & Idioms | 10 | 4 | 4 (2 Notable) | completed |
| Security | 1 | 1 | 0 | completed |
| Production Readiness | 6 | 2 | 3 (1 Notable) | completed |
| Test Quality | 14 | 12 | 1 (1 Notable) | completed |
| Re-review (round 1) | 2 | 2 | 0 | completed |
| Goal Alignment | 0 | 0 | 0 | skipped (no PR) |
| CodeRabbit (external) | 1 | 0 | 0 (not applicable) | completed |
| Codex (external) | 6 | 3 | 3 (I5, R9, R10) | completed |
| Copilot (external) | 0 | 0 | 0 | skipped (disabled in config) |
| Test Suite (regression) | 0 | 0 | 0 | passed |

Per-agent rows count raw findings before deduplication (I1 and I4 were also reported by Correctness as Minor); the summary table counts merged findings.

MVP: Test Quality (14 findings).

## Key fixes applied

1. Printed reply commands with a note go in a fenced code block, never inline code, so backticks and other characters survive the copy (I1; production-readiness, correctness).
2. A launched command's "stop" (bulk **Stop (resume later)**, a rate-limit pause, `issue` stopping) ends only that command; the inbox run still reaches Clean Up and the "Follow-ups" checklist (I2; production-readiness).
3. Any `reply` end that could not confirm the post, including an `error` saying the outcome is unknown, maps to "unknown, check the item" (I3; codex).
4. Assess together with Reply on an issue is re-asked, keeping the note (I4; codex, correctness).
5. Notes are shown as inline code spans in the confirmation and the checklist, never in a table cell, so Markdown cannot drop `*`, `_` or `|` (I6; codex round 2).
6. Contract tests now pin the specific sentence of each FR-002, FR-003, FR-004, FR-006, FR-009, FR-013 and FR-014 rule (mutation-verified gaps), plus a CLI test that `reply.py` refuses `--intent`, a dash test for inbox.md, and the full "always last" shim form (I7 to I13, M8 to M12; test-quality).
7. An empty remainder records no note; a batch cancelled at the confirmation continues like one that launched nothing (M1, M2; correctness).
8. Notes come only from the user's own messages and answers, never from briefings, subagent or command output, or snapshot reads (M7; security).
9. README, guide and inbox.md list the same checklist outcomes; reply.md's flag question names its choices; the inputs row says "The user's instructions" (M3 to M5; architecture).

## Remaining findings

**Important (1), needs a decision, not a blocker:**

- **I5** OpenCode 2.4.4 runs every `` !`cmd` `` in a command's arguments through the shell before the model sees the prompt, so an intent containing that syntax runs a local command (FR-017). It affects every argument of every cc-review OpenCode command and predates this feature; the note holds only the user's own words, so it takes the user typing that syntax, on their own machine. No shim change can prevent it. Options: document the OpenCode caveat; have the tour warn (without rewording) when a printed note contains `` !` ``; or scope FR-017 to `reply`'s own commands in the spec.

**Minor (10):** see review-findings.md R1 to R10. Clear-cut: R4 (heading), R7 (harness prefix, predates the feature), R8 (doc tests), R9 (quote-aware split). Judgment calls: R1 (deduplicate rules across 6c/6d/6e/7), R2 (the out-of-scope "Uncertain: check context" label change), R3 (real handle `@elezar` in examples, from the spec), R5 (checklist links after compaction), R6 (single-select note hint, partly a FR-002 reading), R10 (`--help` and `--intent`). None is a blocker.

## Notable Observations

Five captured in brainstorm/idea-inbox.md: follow-ups-term-collision, reply-outcome-coupling, compaction-note-warning, greedy-action-parse, intent-round-trip-test.

## Post-Fix Spec Coverage

The fix rounds only added or rewrote text in place; no requirement text was dropped. The round-1 re-review re-checked FR-001 to FR-019, the edge cases and the clarifications against the edited text and found no regression. Post-fix spec coverage: 19/19 requirements present; FR-017 holds for `reply` but not on OpenCode (I5). `review/core/scripts/*.py` are unchanged.

## Test Suite Results

| Round | Command | Exit | Failures | Status |
|-------|---------|------|----------|--------|
| baseline | python3 -B tests/test_reply.py; python3 -B tests/test_inbox_report.py | 0 | 0 | 115 and 52 passed |
| 1 | make test | 0 | 0 | 1971 passed, 0 failed (210 tests) |
| 2 | python3 -B tests/test_reply.py; python3 -B tests/test_inbox_report.py | 0 | 0 | 116 and 54 passed |

Round 2 changed only inbox.md and test_inbox_report.py; tests/run.sh has no assertion on inbox.md.

## Gate Outcome

**FAIL (strict rule), no blocker.** No Critical finding was raised; 12 of 13 Important findings are fixed. The remaining one (I5) is a harness-level behavior of OpenCode that this change cannot fix in code; it needs a documentation or spec decision.

Details: review-findings.md

## Post-review decisions

**Date:** 2026-12-10. The user decided the remaining findings and asked to apply all recommendations (details in review-findings.md, "Resolution (2026-12-10)").

- **I5** applied: the tour never hands off or prints a Reply note that contains an exclamation mark directly followed by a backtick; at the confirmation it shows the note, explains that OpenCode runs such text as a local shell command, and asks the user to reword it (inbox.md 6e). reply.md, the CLI reference and the README document the OpenCode caveat for `--intent`. The spec scopes FR-017 and adds an edge case and a clarification.
- **R1** applied: 6e states the note and checklist rules once; 6c, 6d and step 7 point to it.
- **R2** kept: the "Uncertain: check context" label stays.
- **R3** applied: `@octocat` replaces the real handle in product files and tests.
- **R4** applied: the heading is now "## 7. Clean Up and Follow-ups".
- **R5** applied: the confirmation shows each toured item as a link, and the checklist reuses those links (spec FR-004).
- **R6** applied: the single-select hint says to start the note with the action (spec FR-001); a question asked again shows the kept note (spec FR-002).
- **R7 to R10** skipped by the user's decision (harness prefixes in printed commands, doc tests, `--intent` inside a quoted `--draft-file`, `reply --help`).

**Updated compliance:** FR-017 is now scoped to `reply` itself, with harness argument expansion documented and refused by the tour, and is met on every harness. FR-001, FR-002 and FR-004 gained the decided wording, and the implementation matches it. Post-decision compliance: 52/52 (100%), counting the new OpenCode edge case (15/15 edge cases). No Important finding remains open.

**Tests after the decisions:** `python3 -B tests/test_reply.py` 117 passed; `python3 -B tests/test_inbox_report.py` 60 passed; `make test` 1971 passed, 0 failed (210 tests).
