# Brainstorm Overview

Last updated: 2026-12-09

## Sessions

| # | Date | Topic | Status | Spec | Issue |
|---|------|-------|--------|------|-------|
| 03 | 2026-08-04 | reviewer-abstraction | superseded (by #05 reviewer-plugins) | - | - |
| 13 | 2026-11-04 | skeptic-false-positives | parked | - | - |
| 15 | 2026-11-06 | review-metrics-log | active | - | - |
| 18 | 2026-11-23 | bulk-runner-scripts | idea | - | - |
| 19 | 2026-11-24 | external-finding-verification | idea | - | - |
| 21 | 2026-12-09 | inbox-decisive-context | idea | - | - |
| 22 | 2026-12-09 | inbox-labels-triage-state | idea | - | - |
| 23 | 2026-12-09 | tour-follow-ups-reply-intent | draft | - | - |
| 24 | 2026-12-09 | inbox-run-context-budget | idea | - | - |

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
- Where does the decisive window start when the viewer never commented: at the mention, at the review request, or at the last N comments? (from #21)
- Is 4,000 characters enough for decisive comments, or should they be uncapped up to GitHub's 65,536 limit? (from #21)
- For PR review threads, is the decisive set every thread the viewer commented on, or only threads the viewer owns according to `reviewer_activity.py`? (from #21)
- Does "never recommend Skip on incomplete text" get too pushy on bot-heavy threads? (from #21)
- Should `assess_issue.py` follow the same decisive-window rule for its own shortening? (from #21)
- Bundled default triage label names with project overrides, or purely configuration-driven? (from #22)
- Stale close date: label event plus configured days, or parsing the bot comment? (from #22)
- Should a stale-soon item the user authored count as "Needs your attention" when no human is waiting on them? (from #22)
- Does linked-issue acceptance on PRs belong in inbox, or in `review`'s PR context checks? (from #22)
- Is a foreign checkout's project configuration acceptable input for label classification? (from #22)
- If intent passes to `reply`, how is "the user's verbatim words" enforced, and how does `reply` show it? (from #23)
- Should the 6d recommendation to `/clear` wait until open follow-ups have been shown or copied? (from #23)
- Which step of an inbox run dominates context use in practice? Measure a real tour before choosing. (from #24)
- When the context budget runs out, does the tour shrink the batch up front or stop mid-batch? (from #24)
- Should the tour's issue choice move to worker-based assessment (`issue --bulk` with an explicit list, or a per-issue subagent)? (from #24)
- Can a reply be drafted well from a subagent's thread summary? (from #24)
- Can Claude Code expose context use to the model, and what is the fallback on Codex and OpenCode? (from #24)
- How does a shortened batch fit 6d's "end the tour, then recommend `/clear`"? (from #24)

## Parked Ideas

- A Skeptic that actually finds false positives: blind refutation, reachability proof for Critical/Important, a cross-vendor second skeptic, a labeled eval set (#13)
  Reason: raw idea, to be refined after the cc-review talk.
