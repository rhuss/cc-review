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

## Parked Ideas

- A Skeptic that actually finds false positives: blind refutation, reachability proof for Critical/Important, a cross-vendor second skeptic, a labeled eval set (#13)
  Reason: raw idea, to be refined after the cc-review talk.
