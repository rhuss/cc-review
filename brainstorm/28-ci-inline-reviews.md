# Brainstorm: CI Inline Reviews

**Date:** 2026-12-19
**Status:** active
**Issue:** https://github.com/rhuss/cc-review/issues/51

## Problem Framing

On Debaser PR #22, cc-review put file-specific findings in a sticky conversation comment. The submitted GitHub review linked to that comment and contained no inline threads. Authors had to locate the relevant code themselves and had no thread for replying to or resolving each finding. [CI summary](https://github.com/rhuss/debaser/pull/22#issuecomment-7864065460) · [Submitted review](https://github.com/rhuss/debaser/pull/22#pullrequestreview-6422596001)

CI should put actionable findings next to the relevant code in **Files changed** by default. The review should still explain the overall assessment and keep findings visible when they lack a usable diff location. On a subsequent push, the author should be able to return to the same discussion when the concern is clearly still present.

The local review already groups its comments in one GitHub review and checks their locations against diff hunks. CI has a bounded snapshot of the PR, a text-only review proposal, and a publisher that rechecks the head before posting. CI triage currently treats any bot-authored root as eligible, so publishing inline findings also affects which threads triage sees. [Local review command](../review/core/commands/review.md) · [CI publisher](../review/core/scripts/ci.py) · [Original review design](attic/01-pr-review-comments.md)

## Approaches Considered

### A. Extend the CI publisher and share diff checks with local review

- CI proposes discrete findings and an overall assessment. The publisher validates their locations and submits the review and inline comments together.
- Both review paths can apply the same rules for diff locations. CI retains its bounded evidence and unattended publication path. Some drafting and history handling remain specific to CI.

### B. Use one review draft and publishing pipeline for CI and local review

- Both modes share formatting, previous-thread handling, and publication behavior.
- The shared pipeline would also need to accommodate the local checkout and interactive approval on one path and bounded evidence and unattended publication on the other. That makes delivery of the inline review behavior depend on a wider refactor.

## Decision

The maintainer chose approach A and confirmed that the first version should link to an existing open thread after a new push when the evidence clearly identifies the same unresolved concern. Sharing the diff checks with local review gives authors a familiar GitHub review and keeps the CI change focused.

The proposed presentation is one GitHub review whose body contains the overall assessment, findings without an inline location, and links such as “Still open” to matching discussions. New actionable findings appear in **Files changed**. The sticky CI comment carries run status.

## Key Requirements

- Post new actionable findings inline by default, using valid paths and lines or ranges from the diff for the reviewed head. A finding without a valid anchor or beyond the inline comment limit stays visible in the review body.
- When a later review finds the same unresolved concern and can substantiate the match with current code evidence, link to the original open thread in the review body. Keep findings with uncertain matches visible. An open thread remains available for the author and reviewer to continue the discussion.
- Publish one commit-pinned GitHub `COMMENT` review. Preserve the stale-head check and same-head retry protection. Use existing review identity for deduplication and follow the constitution’s rule against new posted markers.
- The proposed guard for CI triage is to exclude threads opened by the configured CI reviewer from automatic reply and resolution. A review links to the existing thread without mutating it.
- The proposed starting point for the inline comment limit is the local review limit. Keep the assessment and fallback findings readable together.
- Check timing, expanded code access, and broader local review pipeline changes are tracked separately. [Check timing #44](https://github.com/rhuss/cc-review/issues/44) · [Code context #43](https://github.com/rhuss/cc-review/issues/43)

## Open Questions

- What evidence should CI require to link a finding to an older thread when the surrounding code has moved or the available patch is incomplete?
- If GitHub rejects an anchor after local validation, how should CI preserve the remaining inline comments and keep the affected finding visible without duplicating a review on retry?
