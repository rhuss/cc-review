# cc-review Markers

Everything cc-review posts to GitHub carries text people read. A **marker** is text that exists
for cc-review's own state rather than for those readers: hidden HTML comments, tool signatures,
and similar machine-only lines. Marker-free mode posts none of them and keeps cc-review's state
in a local record instead; markers mode posts one line only where a later run reads it.

This document lists every marker cc-review can post, with its purpose, its reader, what breaks
without it, what marker-free mode does instead, and the keep, shrink or replace decision the
maintainer confirmed. A change that adds, alters or removes a marker updates this document in
the same change (constitution principle I). Every decision below was confirmed by the maintainer
on 2026-12-16.

## cc-review:assessment

- Format: `<!-- cc-review:assessment -->`, one bare line after the collapsed assessment block. Until phase 1 the line carried the full assessment as JSON: `<!-- cc-review:assessment {json} -->`.
- Surface: issue comment (`issue`, `issue --bulk`, `issue --unattended`, CI assess).
- Reader: `issue_bulk.py classify` skips an issue as already assessed when a maintainer or bot comment contains the `<!-- cc-review:assessment` prefix.
- Purpose: let later runs recognize an assessed issue from any machine.
- Effect of removal: `issue --bulk` re-assesses issues this machine or another machine already assessed.
- Marker-free behavior: the local record holds the assessment (`assessments.<number>`); `classify` counts it.
- Decision: shrink (one line, no payload), posted only when the poster's comment would count (`viewerPermission` TRIAGE, WRITE, MAINTAIN or ADMIN, or the CI bot).
- Phase: 1.
- Decision date: 2026-12-16.

## cc-review:issue-bulk run (removed)

- Format: was `<!-- cc-review:issue-bulk run=<run id> -->` as the last line of a bulk issue comment.
- Surface: issue comment (`issue --bulk`).
- Reader: `issue_bulk.py recheck_verdict` and `without_own_comment` recognized this run's own comment.
- Purpose: find the run's own posted comment after a crash, and keep it from counting as a maintainer reply.
- Effect of removal: none since phase 1; the local record plus the own-comment text match (FR-010) do the same job, and both readers only ever worked on the machine that ran the batch.
- Marker-free behavior: identical: the local attempt record replaces it in both modes.
- Decision: remove (replaced by the local attempt record).
- Phase: 1.
- Decision date: 2026-12-16.

## cc-review:run-id

- Format: `<!-- cc-review:run-id:<run-id> base=<base-oid> cov=<coverage-key> parent=<parent-run-id|->[ incomplete] -->`, one line at the end of Review Details, posted only in marker mode. Without a usable range it is `<!-- cc-review:run-id:<run-id> incomplete -->`; Earlier versions posted that bare line together with the separate scope and incomplete lines below; both forms are still read.
- Surface: PR review body.
- Reader: `post-review.sh` and `bulk-apply.sh` deduplicate reviews (together with the local record); `bulk-select.sh`, `pr_actions.py` and `reviewer_activity.py` use it to select what to re-review; `review_scope.py` reads the reviewed range.
- Purpose: carry the run identity and the reviewed range so follow-up reviews are incremental.
- Effect of removal: follow-up reviews cover the whole pull request; interrupted publications may post twice.
- Marker-free behavior: the local record (`reviews.<pr>`) holds the run, the range and whether it was complete (marker mode writes it too); authorship covers ownership.
- Decision: keep one line that absorbs the scope and incomplete markers below (phase 2).
- Phase: 2.
- Decision date: 2026-12-16.

## cc-review-scope:v1

- Format: was `<!-- cc-review-scope:v1 {json} -->` with identity, head oid, run id, base oid and coverage key. No longer posted; reviews of earlier versions are still read.
- Surface: PR review body.
- Reader: `review_scope.py` derives the incremental baseline.
- Purpose: record the exact reviewed range.
- Effect of removal: none since phase 2 for new reviews; without the reader, a follow-up of an old review covers everything and says why.
- Marker-free behavior: the local record `reviews.<pr>`.
- Decision: shrunk into the run-id line as `base=` and `cov=`; the derivable fields are dropped (phase 2).
- Phase: 2.
- Decision date: 2026-12-16.

## cc-review-incomplete:v1

- Format: was `<!-- cc-review-incomplete:v1 -->` when coverage was incomplete. No longer posted; reviews of earlier versions are still read.
- Surface: PR review body.
- Reader: `review_scope.py`, `pr_actions.py`, `bulk-select.sh` treat the review as partial.
- Purpose: mark incomplete coverage so the next review is not treated as complete.
- Effect of removal: an incomplete review would read as complete; the next run could skip unreviewed files.
- Marker-free behavior: the local record (`complete: false`); the readable line "Coverage: incomplete" in Review Details stays in both modes.
- Decision: shrunk into the run-id line as the word `incomplete` (phase 2).
- Phase: 2.
- Decision date: 2026-12-16.

## cc-review-continuation:v1

- Format: was `<!-- cc-review-continuation:v1 <run> <id> -->` on continuation replies and PR comments. No longer posted in either mode.
- Surface: PR comment.
- Reader: `post-once.sh --old-marker`, called by `review.md`, still finds the replies of an earlier version.
- Purpose: keep a retry from posting a continuation reply twice.
- Effect of removal: none since phase 2; the local attempt record does the same job.
- Marker-free behavior: the local attempt record.
- Decision: removed (replaced by the local attempt record); readers still accept the old line (phase 2).
- Phase: 2.
- Decision date: 2026-12-16.

## cc-review-triage

- Format: was `<!-- cc-review-triage -->` appended to triage thread replies. No longer posted in either mode.
- Surface: thread reply.
- Reader: `bulk-apply.sh` and `triage.md` still count a reply of an earlier version by its signature; `triage_preview.py` hides it.
- Purpose: prove a thread was answered by this triage so it is never replied to or resolved twice.
- Effect of removal: none since phase 3 on the machine that posted; on another machine triage goes by authorship.
- Marker-free behavior: the local record `threads.<pr>` holds own replies; the rule reads "without a reply recorded by this triage", with authorship as fallback.
- Decision: removed (replaced by the local record, phase 3).
- Phase: 3.
- Decision date: 2026-12-16.

## cc-review-triage:deferred

- Format: was `<!-- cc-review-triage:deferred -->` appended to deferred replies. No longer posted.
- Surface: thread reply.
- Reader: none.
- Purpose: mark a thread as deferred.
- Effect of removal: none; no code reads it.
- Marker-free behavior: identical (it was never read).
- Decision: removed (replaced by the local record, phase 3).
- Phase: 3.
- Decision date: 2026-12-16.

## cc-review-activity:v1

- Format: was `<!-- cc-review-activity:v1 {json} -->` with identity, activity digests and the reply digest. No longer posted in either mode.
- Surface: thread reply.
- Reader: `reviewer_activity.py` still recognizes the reply of an earlier version by this line (`matching_activity_reply`, and the fingerprint that drops own replies).
- Purpose: recognize the exact reply this machine posted on a reviewer thread.
- Effect of removal: none since phase 3; the recorded reply ids do the same job.
- Marker-free behavior: the local record keeps the activity key and the id of each reply, so another run never answers the same activity again; the fingerprint drops those replies while their text is unchanged.
- Decision: removed (phase 3); readers still recognize the old line.
- Phase: 3.
- Decision date: 2026-12-16.

## cc-review-triage-summary:v1

- Format: was `<!-- cc-review-triage-summary:v1 <key> -->` on the triage summary comment. No longer posted in either mode.
- Surface: PR comment.
- Reader: `reviewer_summary.py` finds the own summary to reuse it or to refuse a second one.
- Purpose: identify the summary comment across runs.
- Effect of removal: none since phase 3 on the machine that posted; another machine can post a second summary.
- Marker-free behavior: the local record `summaries.<pr>` holds the comment id.
- Decision: removed (phase 3); the old line is still recognized.
- Phase: 3.
- Decision date: 2026-12-16.

## cc-review:ci:v1

- Format: `<!-- cc-review:ci:v1 {json} -->` inside the `### cc-review CI` status comment.
- Surface: PR comment (CI only).
- Reader: `ci.py` status rows, result deduplication, the sweep and `doctor`.
- Purpose: carry the per-operation status table (without the run id, which nothing read).
- Effect of removal: CI cannot update or deduplicate its own status; every event would re-run.
- Marker-free behavior: not applicable (CI always posts markers).
- Decision: keep; the unread `run_id` field was dropped (phase 3).
- Phase: 3.
- Decision date: 2026-12-16.

## cc-review:summary:v1

- Format: `<!-- cc-review:summary:v1 -->` and `<!-- /cc-review:summary:v1 -->` around the sticky review summary inside the status comment.
- Surface: PR comment (CI only).
- Reader: `ci.py read_summary` keeps a legacy summary across status updates.
- Purpose: delimit the part of the status comment that survives updates.
- Effect of removal: an existing legacy review summary would be lost on the next status update. New CI reviews place substantive review content in the PR review and no longer write these delimiters.
- Marker-free behavior: not applicable (CI only; delimiters carry no payload).
- Decision: keep for compatibility with status comments that already contain it; do not write new delimiters.
- Phase: not applicable (CI only).
- Decision date: 2026-12-16.

## cc-review:ci-result:v1

- Format: `<!-- cc-review:ci-result:v1 <sha> -->` at the end of an assess reply or CI review body; a triage reply names its thread in the same line: `<!-- cc-review:ci-result:v1 <sha> thread=<sha(thread id)> -->`. Earlier versions wrote the thread as a separate `<!-- <sha(thread id)> -->` line, which is still read, and put the result line into fix commit messages, where nothing read it.
- Surface: issue comment, thread reply and PR review body (CI only).
- Reader: `ci.py` retry deduplication (bot author only).
- Purpose: recognize what a retry already published, including a CI review on the same analyzed head after an uncertain submission response.
- Effect of removal: a retried CI operation could post twice.
- Marker-free behavior: not applicable (CI only); local unattended runs post no result line in either mode.
- Decision: keep; the unnamed thread line is folded into it as `thread=<sha>`, and fix commit messages no longer carry it (phase 3).
- Phase: 3.
- Decision date: 2026-12-16.

## cc-review:fixed:v1

- Format: `<!-- cc-review:fixed:v1 <sha> -->` on the thread comment that reports a fix.
- Surface: thread comment (CI only).
- Reader: `ci.py thread_fixed` skips threads already fixed.
- Purpose: avoid re-fixing an already fixed thread.
- Effect of removal: CI would offer the same fix again on the next event.
- Marker-free behavior: not applicable (CI only; it names GitHub state, the fix commit).
- Decision: keep.
- Phase: not applicable (CI only).
- Decision date: 2026-12-16.

## Not markers

These pieces of posted text exist for the reader, not for cc-review's state, and stay in both
modes (constitution principle I, amendment 1.0.1):

- `_Source:` lines: the visible `\_Source: <agent>_` line under a review finding names the
  reviewer that produced it.
- The unattended disclosure line: `_Source: cc-review unattended run_`, appended by the posting
  step as the final line of the comment, separated from the body by a blank line, after the
  mechanical body fixes. Posted by the unattended reply mode (`reply <target> --unattended`,
  appended in `reply.py` post) and by the local unattended issue assessment (`issue N
  --unattended` through `ci.py finish --run-kind local-unattended`); unattended triage thread
  replies do not carry it yet and stay gated until the follow-up change that unlocks them. It
  tells the reader that the comment was posted without a human approving its text; it is
  present in both posting modes (mode resolution never removes it), never configurable, and
  nothing reads it back. It never appears on interactive posts (approved text is posted
  unchanged) or on CI posts (CI dispatch requests never carry the local-unattended run kind,
  so CI output is unchanged).
- The attribution sentence: the visible provenance sentence in a review's details.
- `cc-review:*` labels: GitHub state applied to issues (for example `cc-review:pursue`), not
  text in a comment; CI and local unattended runs apply them as before.
