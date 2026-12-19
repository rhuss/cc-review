# Brainstorm Overview

Last updated: 2026-12-19

## Sessions

| # | Date | Topic | Status | Spec | Issue |
|---|------|-------|--------|------|-------|
| 03 | 2026-08-04 | reviewer-abstraction | superseded (by #05 reviewer-plugins) | - | - |
| 13 | 2026-11-04 | skeptic-false-positives | parked | - | - |
| 15 | 2026-11-06 | review-metrics-log | active | - | - |
| 18 | 2026-11-23 | bulk-runner-scripts | idea | - | - |
| 19 | 2026-11-24 | external-finding-verification | idea | - | - |
| 21 | 2026-12-09 | inbox-decisive-context | idea | - | - |
| 22 | 2026-12-09 | inbox-labels-triage-state | spec-created | 017 | - |
| 23 | 2026-12-09 | tour-follow-ups-reply-intent | spec-created | 016 | - |
| 24 | 2026-12-09 | inbox-run-context-budget | idea | - | - |
| 25 | 2026-12-10 | implementer-handoff | active | - | - |
| 26 | 2026-12-15 | posted-marker-modes | active | - | [#48](https://github.com/rhuss/cc-review/issues/48) |
| 27 | 2026-12-16 | inbox-auto-modes | active | - | - |
| 28 | 2026-12-19 | ci-status-signal | active | - | - |
| 28 | 2026-12-19 | ci-inline-reviews | spec-created | 020 | [#51](https://github.com/rhuss/cc-review/issues/51) |

Archived in `attic/`: #01, #02, #04 to #12, #14, #16, #17, #20 (specs 001 to 015).

## Open Threads

- Should the descriptor support multiple output formats (structured JSON vs delimited text vs free-form)? (from #03)
- Should there be a "test" subcommand that runs a reviewer's detection + auth check + sample invocation? (from #03)
- How should reviewer descriptors handle tools that post directly to the PR (like CodeRabbit's bot) vs tools that output to stdout? (from #03)
- Should the abstraction support internal agents too (unifying the dispatch model), or stay external-only? (from #03)
- Is removal the right action, or should the Skeptic only demote to Notable and let the posting step drop them? (from #13)
- How to label "resolved without reply": false positive, low value, or silently fixed elsewhere? (from #13)
- What extra cost per run is acceptable for blind refutation and reachability proofs? (from #13)
- Should the eval set live in `tests/` as a regression suite for the meta-review prompts? (from #13)
- Where does the back-fill hook live: in follow-up review, in `triage`, or in both, and how are outcomes matched when a finding was edited before posting? (from #15)
- How is "resolved without reply" labeled: addressed, low value, or unknown? (from #15)
- Retention: rotate the log by size or age, or keep everything (it is small)? (from #15)
- Bulk runs: one line per PR worker, plus a bulk summary line? (from #15)
- Should a project be able to commit an anonymized rollup (for example for team-wide tuning), and what exactly is safe to share? (from #15)
- Is the Calibrator's precision worth keeping at all once outcome data exists, or only as a cheap early signal? (from #15)
- Which inline blocks move first, and how is parity with current behavior tested? (from #18)
- One runner with item kinds, or shared libraries used by per-kind scripts? (from #18)
- How do existing run directories and resume ids migrate? (from #18)
- How much of the prompt shrinks, and what remains as the contract between runner and model? (from #18)
- Should a refuted external finding be removed, or demoted to Notable with the refutation attached? #13 asks the same for internal findings. (from #19)
- Is a command plus its output enough evidence, or does a removal also need agreement from a second source (another reviewer, or the orchestrator's check)? (from #19)
- Does a network-enabled Codex in trusted checkouts widen the attack surface in ways the trust model of #05 does not cover (for example, a PR that adds a URL the tool then fetches)? (from #19)
- How do we detect "the tool tried and failed to verify" across tools whose logs differ (Codex, CodeRabbit, Copilot)? Per-reviewer parsing notes, or a shared pattern list? (from #19)
- Does the cross-vendor value of external tools (#13 idea 5) need its own protection, for example the Skeptic may not mark an external finding weak on judgment alone? (from #19)
- `assess_issue.py` already reads comments at 4,000 characters. Should the `issue` command also lift that cap for human comments, so `issue` does not cut a comment that the inbox showed whole? (from #21)
- Is the repository label set paged in full or capped with a coverage warning, and are 10 label events enough where bots relabel often? (from #22)
- Do stale attention items sort by close date within `Explicit`, or by the usual update order? (from #22)
- How strong must "the thread shows the user intends to implement it" be before "Ask for acceptance" becomes a next step? (from #22)
- #21 and #22 both change `detail_query` and the 6b briefing prompt: land the specs one after the other. (from #22)
- Can `reply --intent` and `--draft-file` be combined, or do they exclude each other? (from #23)
- In the 6c degradation path, how is the intent quoted so the printed command stays copyable? (from #23)
- In the multi-select PR question, how does a free-text answer combine with the ticked options? (from #23)
- Does the intent need a length limit? (from #23)
- Which step of an inbox run dominates context use in practice? Measure a real tour before choosing. (from #24)
- When the context budget runs out, does the tour shrink the batch up front or stop mid-batch? (from #24)
- Should the tour's issue choice move to worker-based assessment (`issue --bulk` with an explicit list, or a per-issue subagent)? (from #24)
- Can a reply be drafted well from a subagent's thread summary? (from #24)
- Can Claude Code expose context use to the model, and what is the fallback on Codex and OpenCode? (from #24)
- How does a shortened batch fit 6d's "end the tour, then recommend `/clear`"? (from #24)
- Is the review verdict a new label, or existing GitHub state such as the follow-up review's "no outstanding material concerns"? (from #25)
- Where does the written project scope live, and what exactly are the hard acceptance criteria for feature requests? (from #25)
- Does the advisory risk rating go into the posted assessment (see #48) or stay in local and CI output? (from #25)
- How do `cc-review:pursue` and `ready-for-agent` relate: two labels, or one? (from #25)
- Does the small fix lane of `issue --bulk` stay in cc-review once cc-implement's plan-first route exists? (from #25)
- Inside the review loop, who fixes findings: cc-implement's agent, or `/cc-review fix`? (from #25)
- Order of the prerequisite fixes #44, #32, #43. (from #25)
- Where do local records live so that resumed runs, later runs and other worktrees of the same repository find them (a per-repository store rather than the per-run directory)? (from #26)
- In marker-free mode, does triage recognize "owned" review threads by authorship alone when the local record is missing (everything the user posted counts as theirs), consistent with brainstorm #21's decision B? (from #26)
- Can a local attempt record plus a text match of the user's own recent comments replace `cc-review:issue-bulk run=<id>` and the review `run-id` duplicate check reliably? (from #26)
- Which payloads survive the "read by code" rule in marker mode: `cc-review-scope:v1`, `cc-review-activity:v1`, `cc-review:ci:v1`? (from #26)
- Where does the per-repository override live for repositories the user cannot commit to: in user config keyed by repository? (from #26)
- Names of the config key, its values and the per-run flag. (from #26)
- Exact check name format, and whether the green no-op paths show a check summary line (`Skipped: already reviewed at abc1234`) or nothing beyond green? (from #28)
- Does `finish` exiting 1 stay the mechanism for red, or should the annotation step set it explicitly? (from #28)
- Should the re-post also happen for `skipped` when it follows a needs-attention row (state recovered), so the earlier alarm gets a visible all-clear? (from #28)
- How are older status comments found for cleanup when a repository changed `identity.bot_login`? (from #28)
- What evidence should CI require to link a finding to an older thread when the surrounding code has moved or the available patch is incomplete? (from #28)
- If GitHub rejects an anchor after local validation, how should CI preserve the remaining inline comments and keep the affected finding visible without duplicating a review on retry? (from #28)

## Parked Ideas

- A Skeptic that actually finds false positives: blind refutation, reachability proof for Critical/Important, a cross-vendor second skeptic, a labeled eval set (#13)
  Reason: raw idea, to be refined after the cc-review talk.
