# Brainstorm: CI Status Signal

**Date:** 2026-12-19
**Status:** active
**Sequences after:** spec 020 (CI inline reviews, [#52](https://github.com/rhuss/cc-review/pull/52)); today's CI review body links to the status comment, which this change moves

## Problem Framing

On [rhuss/debaser#21](https://github.com/rhuss/debaser/pull/21) the cc-review CI jobs went red and it looked as if cc-review never ran. It did run: `prepare` found the diff too large (477,089 bytes against `limits.diff_bytes: 400000`), recorded "Needs attention: Evidence or diff exceeds limits; inspect manually or raise limits.diff_bytes." and skipped the model. The signal existed but nobody saw it:

- The sticky `### cc-review CI` status comment is edited in place. It sat where it was first posted (the day before), and edits send no notification.
- The job log shows only `Process completed with exit code 1`. `finish` writes the reason to the step summary and the status comment, never to stderr.
- The check name is unreadable: `cc-review / item (21, review, event, rhuss, none, rhuss/debaser)`.
- The reason gives no numbers, and the same text covers five different causes (diff bytes, files without a patch, review-thread paging, 3,000+ files, total evidence size).
- Two paths write nothing at all: "already completed for this head" and "automatic triage with no open bot threads".

**Success:** a maintainer always sees that cc-review picked up the PR, gets notified when a run completes or needs attention, and can read why in one short sentence that names the setting and the numbers.

**Non-goals:** changing what the limits are or their defaults; new configuration; changing when CI runs.

**Anti-goals (a failure even if it works):**
- a notification on every state change (running, then completed is two pings per push);
- signals that are ambiguous next to other review bots on the same PR;
- a new hidden marker (Principle I, Minimal Posted Markers);
- verbose, over-explained reason text.

## Approaches Considered

### Pickup signal

- **Reactions on the PR description (rejected).** Greptile does this ([docs](https://www.greptile.com/docs/code-review-bot/emoji-reactions): 👀 started, 👍 done, 😕 failed), Kody too with other meanings ([docs](https://docs.kodus.io/how_to_use/en/code_review/flow): 🚀 processing, 🎉 done, 👀 skipped). GitHub groups reactions by emoji, so with several bots the user sees "👀 2" and cannot tell which tool is still working or failed. Meanings also clash across tools. Too ambiguous exactly when it matters.
- **The check (chosen).** CodeRabbit shows progress as a `CodeRabbit` check run ([changelog](https://docs.coderabbit.ai/changelog)). cc-review's Actions job already appears in the checks box at pickup; it only needs a readable name and its reason as an annotation. The existing reactions on `/cc-review` command comments stay: there they answer one person and cannot be confused.

### Where the human gets notified

- **Every status change (rejected).** Two notifications per normal run.
- **Completed or needs attention only (chosen, Roland).** Running, skipped and available states edit in place, silently.

### How the status comment reaches the bottom

- **A: Delete and re-post (chosen).** On completed or needs attention, post a fresh status comment (same table, same `cc-review:ci:v1` marker), then delete the older ones. Still one comment, notifies, no new marker. Breaks `#issuecomment` links, which is why it lands after spec 020 removes the review body's link to the status comment. Posting before deleting means a crash leaves two comments rather than none; the next outcome converges them.
- **B: Post new, minimize the old (rejected).** Old links keep resolving, but collapsed comments pile up, each with a marker copy (against Principle I), and it needs a GraphQL minimize mutation the token may lack.
- **C: Keep the sticky comment, add a plain notice comment (rejected).** Two bot comments per outcome; Roland preferred moving the one comment.

## Decision

1. **Readable check.** Name the `item` job by item and operation (for example `cc-review review #21`), not by the raw matrix tuple.
2. **Reason in the check and log.** `finish` emits the needs-attention reason as an error annotation (visible in the PR's checks view) and on stderr. A needs-attention outcome keeps the check red (Roland).
3. **Short, specific reasons.** Each incomplete-evidence cause carries its own one-sentence reason with the numbers and the setting, for example `Not reviewed: diff is 477 KB, limit is 400 KB (limits.diff_bytes).` No long remedies.
4. **Moving status comment (approach A)** on completed or needs attention; in-place edits otherwise.
5. **Silent paths stay silent on the PR.** "Already completed for this head" and "automatic triage with nothing to answer" add no table row; the check (green, with a one-line summary) is their pickup signal.
6. **No reactions on the PR description.**

## Key Requirements

- The snapshot records which completeness cause fired and its numbers. Data check (my finding): every number is already a local value at the point where `complete` is set to false in `GitHub.snapshot()`, so this is about five one-line changes, not a new data source. Roland asked to be told if it got complex; it does not.
- Reason text stays one sentence plus the setting name (Roland: "don't overdo it").
- Moving the comment must not lose the sticky review summary still stored in older status comments (`cc-review:summary:v1`); carry it over on re-post as the edit path does today.
- No new marker. `docs/markers.md` gets a note on the changed lifecycle of the status comment (re-posted on outcome), per the repository's marker rule.
- The `item` job's concurrency group (`cc-review-<repo>-<number>`, no cancel) already serializes jobs per item; the delete-older-comments step is a convergence safety net, not a lock. (My reading of the reusable workflow.)
- Renaming the check is safe for branch protection: today's names embed the item number, so no repository can require them. (My reasoning; verify in spec.)

## Open Questions

- Exact check name format, and whether the green no-op paths show a check summary line (`Skipped: already reviewed at abc1234`) or nothing beyond green.
- Does `finish` exiting 1 stay the mechanism for red, or should the annotation step set it explicitly?
- Should the re-post also happen for `skipped` when it follows a needs-attention row (state recovered), so the earlier alarm gets a visible all-clear?
- How are older status comments found for cleanup when a repository changed `identity.bot_login`?
