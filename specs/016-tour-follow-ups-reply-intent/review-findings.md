# Deep Review Findings

**Date:** 2026-12-09
**Branch:** 016-tour-follow-ups-reply-intent (uncommitted working tree reviewed against HEAD; nothing was staged or committed, so re-review rounds reviewed the whole working-tree diff)
**Rounds:** 2 fix rounds (round 1 from the five agents, CodeRabbit and Codex; round 2 from the Codex re-run and the round-1 re-review)
**Gate Outcome:** FAIL (strict rule: one Important finding remains), no blocker
**Invocation:** quality-gate (ship pipeline)

## Summary

| Severity | Found | Fixed | Remaining |
|----------|-------|-------|-----------|
| Critical | 0 | 0 | 0 |
| Important | 13 | 12 | 1 |
| Minor | 25 | 14 | 10 (plus 1 not applicable) |
| Notable | 5 | - | 5 (captured to brainstorm/idea-inbox.md) |
| **Total** | **43** | **26** | **16** |

**Agents completed:** 5/6 (Goal Alignment skipped: no PR for the branch), plus one correctness and spec re-review of the round-1 fixes.
**External tools:** CodeRabbit completed (2 runs: 1 and 0 findings), Codex completed (2 runs: 4 and 4 findings, 6 unique), Copilot skipped (disabled in config).

## Findings

### I1 Printed reply commands lose note characters in inline code
- **Severity:** Important
- **File:** review/core/commands/inbox.md (6c Degradation); docs/guide/docs/using/inbox-and-issue.md
- **Source:** production-readiness (also reported by: correctness, as Minor)
- **Resolution:** fixed (round 1)

**What is wrong:** The printed `reply ... --intent '<note>'` command was shown as inline code. A backtick in the note ends the code span, so the rendered and copied command differs from the note.
**Why this matters:** FR-010 and SC-004 require the printed command to deliver the note character for character.
**How it was resolved:** Degradation now prints each such command on its own line in a fenced code block (`~~~`, or a backtick fence longer than any backtick run in the note), never inline or in a table cell. The guide says the command is printed in a code block. Pinned by `test_printed_reply_keeps_the_intent`.

### I2 A launched command's "stop" could end the inbox run before the checklist
- **Severity:** Important
- **File:** review/core/commands/inbox.md (6c)
- **Source:** production-readiness
- **Resolution:** fixed (round 1)

**What is wrong:** bulk.md ends **Stop (resume later)** and rate-limit pauses with "and stop". Nothing told the model that this ends only the launched command, so Clean Up and the "Follow-ups" checklist could be skipped after a bulk run.
**Why this matters:** US1 acceptance scenario 2 and FR-006 depend on reaching step 7 after a bulk run.
**How it was resolved:** New 6c paragraph "A launched command that stops early ends only that command", which continues with the remaining hand-offs, 6d, Clean Up and the checklist. Pinned by `test_early_stop_of_a_launched_command_keeps_the_checklist`.

### I3 An `error` with an unknown outcome was mapped as failed or abandoned
- **Severity:** Important
- **File:** review/core/commands/inbox.md (6e Checklist entries)
- **Source:** codex
- **Resolution:** fixed (round 1)

**What is wrong:** reply.md can end with `error` whose message says the outcome is unknown; the mapping covered only `unknown`, `busy`, `pending`, and lost output.
**Why this matters:** FR-006 requires "unknown, check the item" whenever `reply` could not confirm the post; "failed" invites a duplicate post.
**How it was resolved:** The mapping now covers an `error` whose message says the outcome is unknown and any other unconfirmed end ("never as abandoned or failed"); the opening sentence lists unconfirmed and printed Reply notes. Pinned in `test_reply_note_outcomes`.

**External tool analysis (Codex):**
> If GitHub accepts a comment but the response is lost or lacks the comment URL, reply.py can return status: error with a message that explicitly says the outcome is unknown. If the user ends the reply there, the new mapping can label it failed or abandoned rather than telling them to check the item.

### I4 Assess together with Reply on an issue was not re-asked
- **Severity:** Important
- **File:** review/core/commands/inbox.md (6e Unclear answers)
- **Source:** codex (also reported by: correctness, as Minor)
- **Resolution:** fixed (round 1)

**What is wrong:** Free text such as "assess reply, ask for a reproducer" parses as two actions on the single-select issue question; no re-ask rule covered it, although 6c says `issue` and Reply exclude each other.
**Why this matters:** Two reply flows for one issue.
**How it was resolved:** "On an issue, Assess together with Reply is contradictory too ... ask again, and keep the note." Pinned in `test_answer_parsing`.

### I5 OpenCode runs `` !`...` `` in command arguments, including `--intent`, as a shell command
- **Severity:** Important
- **File:** review/opencode/command/reply.md:9
- **Source:** codex (both runs)
- **Resolution:** remaining (needs a human decision)

**What is wrong:** OpenCode 2.4.4 (installed locally; its bundled command code confirms it) appends a command's raw arguments to the template and then runs every `` !`cmd` `` in the result through the shell before the model sees the prompt. An intent containing that syntax runs a local command, and `reply` receives the command's output.
**Why this matters:** FR-017 says the intent never reaches a shell command. The core prompt cannot prevent it, because the expansion happens first. The same applies to every argument of every cc-review OpenCode command, so it predates this feature, but `--intent` is the first free-text argument. The note holds only the user's own words (FR-003), so exploitation needs the user to type that syntax, and it runs on the user's own machine.
**How to resolve:** Decide between (a) documenting the OpenCode caveat (README OpenCode section and the reply docs: do not write `` !` `` in an intent on OpenCode); (b) having the tour warn, without rewording the note, when it prints a reply command whose note contains `` !` ``; (c) scoping FR-017 to `reply`'s own commands and recording the harness limitation in the spec. A shim change cannot fix it.

### I6 Notes were rendered as Markdown in the confirmation and the checklist
- **Severity:** Important
- **File:** review/core/commands/inbox.md (6c confirmation, step 7)
- **Source:** codex (round 2)
- **Resolution:** fixed (round 2)

**What is wrong:** After round 1 the confirmation showed notes "as plain text", so `*literal*` lost its asterisks when rendered.
**Why this matters:** FR-004 (verbatim) and SC-004 compare the intent with the note shown in the confirmation.
**How it was resolved:** Notes are shown as an inline code span (fenced with more backticks than any run in the note), never in a table cell, in both the confirmation and the checklist; the step 7 example follows. Pinned in `test_confirmation_shows_and_can_edit_or_drop_a_note`.

### I7 to I13 Contract tests did not pin the load-bearing rules
- **Severity:** Important (7 findings)
- **File:** tests/test_inbox_report.py, tests/test_reply.py
- **Source:** test-quality (verified by mutating copies of inbox.md and reply.md: each removal passed every test)
- **Resolution:** fixed (round 1)

**What is wrong:** FR-002 (where the actions end, the examples, unclear answers), FR-003 (conversation notes, the earlier-batch ban, no thread text), FR-004 (verbatim display, note kept on an action change), FR-006 (final-message checklist, cancelled batches, no extra question; "Follow-ups" alone matched 6 places), FR-009 (no escaping, exactly as confirmed), FR-013 (the refusal bullet; the pinned phrase also matched the table row), and FR-014 ("Your instructions" also matched the table row) could each be deleted without a failing test.
**How it was resolved:** TourNotesContract now pins each rule's specific sentence (with a shared `assert_phrases` helper); `test_intent_input` pins the FR-013 refusal sentence and the full FR-014 sentence.

### Minor findings fixed
- **M1** (correctness) An empty remainder ("reply", "skip,") could become an empty note and an `--intent ''` refusal: 6e now trims the note and records no empty note (round 1); its parenthetical was tightened after the re-review (round 2).
- **M2** (correctness) A batch cancelled at the confirmation had no defined continuation: 6d counts it as "launched nothing".
- **M3** (architecture) README, guide and 6e listed different checklist outcomes: aligned (refused, cancelled, unknown, printed).
- **M4** (architecture) reply.md's inputs row read "Your instructions for ...", which reads as the model's own: now "The user's instructions for ...".
- **M5** (architecture) The flag-in-intent question named no choices: now **Meant as an argument** and **Part of my instructions**.
- **M6** (architecture) "(spec 016)" in the shipped prompt pointed to an unshipped file: removed.
- **M7** (security) Allowed note sources were not named: 6e now takes notes only from the user's own messages and answers, never from briefings, subagent or command output, or snapshot reads; the per-item subagent never states what the user said.
- **M8 to M12** (test quality) Pinned the step 1 collect wording and the trusted-intent clauses, added `Collect.test_intent_is_not_a_script_option` (reply.py exits 2 on `--intent`), tightened the run.sh shim needle to the full "always last" form, added `test_no_literal_dashes` for inbox.md, and pinned the remaining FR-001, FR-005 and FR-007 clauses.
- **M13, M14** (re-review) Tightened the empty-remainder parenthetical; pinned the 6e "printed" mapping in its unique place.

### Minor finding not applicable
- **CodeRabbit:** "Notes with apostrophes break the printed Reply command" in a POSIX shell. `reply` is an agent command, not a shell command: FR-012 takes the rest of the invocation verbatim, and the spec's clarification chose single quotes with no escaping. No change.

## Remaining Findings

**Important (1):** I5 (above).

**Minor (10):**
- **R1** (architecture) Note and checklist rules are stated in both 6c/6d and 6e/step 7 (kept on action change, no note to other commands, printed entry, cancelled batch, copy first). Suggested: make 6e own note semantics and step 7 own the checklist, with 6c/6d pointing there. Judgment call.
- **R2** (architecture) Out-of-scope edit: inbox.md line 122 changed the report label written with an em dash between "Uncertain" and "check context" (the wording spec 006 FR-012 quotes) to "Uncertain: check context". Matches the no-dash rule; keep it (and mention it) or move it to its own change. Judgment call.
- **R3** (architecture) The examples use a real GitHub handle, `@elezar` (inbox.md, README, guide, a test), taken from the spec's own scenario; every other example uses placeholders. Suggested: `@octocat`. Needs the user's choice (the spec uses the handle too).
- **R4** (architecture) The checklist rules live under "## 7. Clean Up"; a heading such as "7. Clean Up and Follow-ups" would make them findable. Clear-cut, cosmetic.
- **R5** (production) Checklist links come from identity reads made during the tour, which compaction or tool-result clearing can drop in long bulk runs; the confirmation does not show item links. Suggested: show each item as a link in the confirmation and build the checklist links from it.
- **R6** (production) On single-select questions (issue, Discussion) Claude Code's Other replaces the option, so a note without a leading action is asked again; the hint does not say to start with the action, the re-ask does not show the kept note, and a not-offered leading action word is dropped from the note. Partly a FR-002 interpretation question.
- **R7** (production) Printed commands have no harness prefix (`/cc-review:reply`, `$reply`, `/reply`), so "run unchanged" fails in OpenCode. Predates this feature.
- **R8** (test quality) README and guide content (FR-019) is not tested; the project has never had doc tests.
- **R9** (codex) The split at the first standalone `--intent` also matches one inside a quoted value before it, for example `--draft-file 'notes --intent x.md'`. Rare; a quote-aware rule would fix it.
- **R10** (codex) `reply --help` shows only the script's help, which omits `--intent`. FR-012 allows the script help to omit it; whether the command's help should add it is open.

## Notable Observations

Captured to brainstorm/idea-inbox.md: follow-ups-term-collision (architecture), reply-outcome-coupling (architecture), compaction-note-warning (production-readiness), greedy-action-parse (correctness), intent-round-trip-test (test-quality).

## Goal Alignment

Skipped: no PR exists for the branch.

## Post-Fix Spec Coverage

The fix rounds added and tightened text only; no requirement text was removed (the only replaced sentences were rewritten in place: the 6e checklist opening, "Only the user's words", the reply.md inputs row, the flag question, the guide and README outcome lists). All 19 functional requirements were re-checked by the round-1 re-review and remain implemented. Post-fix spec coverage: 19/19 requirements present; FR-017 holds for `reply` itself but not on OpenCode (I5).

## Test Suite Results

| Round | Command | Exit | Failures | Status |
|-------|---------|------|----------|--------|
| baseline | python3 -B tests/test_reply.py; python3 -B tests/test_inbox_report.py | 0 | 0 | 115 and 52 passed |
| 1 | make test (after round 1; covers the run.sh change) | 0 | 0 | 1971 passed, 0 failed |
| 2 | python3 -B tests/test_reply.py; python3 -B tests/test_inbox_report.py | 0 | 0 | 116 and 54 passed |

Round 2 touched only inbox.md and test_inbox_report.py; tests/run.sh has no assertion on inbox.md, so the fast suites cover it.

## Resolution (2026-12-10)

The user decided the remaining findings after the review (stage review-code, oversight smart) and asked to apply all recommendations below.

- **I5** (applied): inbox.md 6e "The OpenCode shell form": a Reply note that contains an exclamation mark directly followed by a backtick is never handed off or printed as it is, on any harness. At the confirmation, before any hand-off, the tour shows the note, explains that OpenCode runs such text as a local shell command before the command prompt sees it, and asks the user to reword it with **Change a choice** (only **Change a choice** and **Cancel** are offered while such a note remains); 6c points there. reply.md's `--intent` row, the guide's CLI reference and the README Reply section say that on OpenCode an intent must not contain `` !`...` ``. The spec scopes FR-017: `reply` itself never places the intent in a shell command, and expansion that a harness performs before the command runs is outside `reply`, documented, and refused by the tour; a new edge case and a clarification record the decision. Only Reply notes are checked, because notes on other choices never reach a command or a printed command. Pinned by `test_opencode_shell_form_is_refused` and `test_intent_opencode_caveat`.
- **R1** (applied): 6e now states each note and checklist rule once: the display in the confirmation and **Change a choice** (moved from 6c), the checklist entries and outcome mapping, and the checklist's content, example and placement (moved from step 7). 6c, 6d and step 7 keep short sentences that point to 6e. The spec 012 and 015 phrases listed in research.md R9 stay. Pinned by `test_note_rules_are_stated_once`.
- **R2** (kept): the "Uncertain: check context" label stays unchanged, by the user's decision.
- **R3** (applied): `@elezar` became `@octocat` in inbox.md, README.md, docs/guide/docs/using/inbox-and-issue.md and the test assertion. specs/ and brainstorm/ keep the original wording.
- **R4** (applied): the heading "## 7. Clean Up" is now "## 7. Clean Up and Follow-ups"; no test or anchor referenced the old heading. Pinned by `test_clean_up_heading_names_the_follow_ups`.
- **R5** (applied): the 6c confirmation shows each toured item as a link (type and number, with the `url` from the identity read before the item's question), and the checklist reuses those links, so it no longer depends on earlier tool output. Spec FR-004 updated. Pinned by `test_confirmation_links_each_item_and_checklist_reuses_them`.
- **R6** (applied as recommended): the hint on the single-select issue and Discussion questions says to start the note with the action, for example 'skip, open the README PR after the run', because the free-text answer replaces the option there; the multi-select pull request hint is unchanged. A question asked again because its answer was unclear shows the kept note. Spec FR-001 and FR-002 updated, plus a clarification. Pinned by `test_single_select_hint_starts_with_the_action` and `test_reasked_question_shows_the_kept_note`. A leading action word that was not offered still leads to a question asked again, as FR-002 states.
- **R7** skipped by the user's decision: printed commands keep no harness prefix.
- **R8** skipped by the user's decision: no doc tests are added.
- **R9** skipped by the user's decision: an `--intent` inside a quoted `--draft-file` value stays unhandled.
- **R10** skipped by the user's decision: `reply --help` still shows only the script's help.

No finding remains open: I5 and R1, R3 to R6 are applied, R2 is kept, and R7 to R10 are skipped by the user's decision. `review/core/scripts/*.py`, `docs/guide/baseline.yaml` and the guide's source blocks are unchanged, and review/skills/reply/SKILL.md is unchanged (21 lines).

| Command | Exit | Result |
|---------|------|--------|
| python3 -B tests/test_reply.py | 0 | 117 passed |
| python3 -B tests/test_inbox_report.py | 0 | 60 passed |
| make test | 0 | 1971 passed, 0 failed (210 tests) |
