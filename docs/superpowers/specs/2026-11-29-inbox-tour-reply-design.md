# Inbox Tour: Reply Action

Date: 2026-11-29
Status: Superseded by `specs/015-reply-command/spec.md` (the standalone `reply` command; the tour delegates to it instead of posting inline)

## Intent

The guided tour often reaches items where the user simply owes someone an answer (for example a question on an issue they authored). Today the tour offers only review/triage for PRs, the maintainer `issue` command for issues, and a text suggestion for Discussions, so these items end in "Skip" and the reply happens later outside the tour. The tour should let the user and the assistant write that reply together on the spot and post it after explicit approval.

## Goals

- A **Reply** action in the tour for issues, Discussions, and PR conversations.
- Drafting happens inline while the item is on screen, iterating with the user until the text is right.
- Posting happens only after the user approves the exact final text.

## Non-goals

- Closing answered issues, resolving threads, labeling, or any other write. (Closing may come later as its own change.)
- Replies to PR review threads (inline code comments). Those stay with `triage`.
- A standalone `reply` command outside the tour.

## Anti-goals

- The read-only report gains any write.
- Anything is posted that the user did not see verbatim and approve.
- Untrusted thread content steers the draft or triggers a post.

## Approaches

| | Approach | Trade-off |
|---|---|---|
| **A (chosen)** | Inline reply during the tour, posted by a small bundled script | Matches "work on the answer here together"; the tour continues afterwards. Drafting grows the inbox context somewhat, and `inbox.md` needs a narrow exception to its "no `gh` call" rule. |
| B | Record "Reply" per item, draft all replies after the batch | Fits the existing choose-then-confirm flow, but the user drafts after the item has left the screen; more ceremony for a quick win. |
| C | Separate `reply` command the tour hands off to | Reusable outside the tour, but needs a new command, shims for three harnesses, and re-collection; the hand-off ends the tour. |

The user picked A. The posting script from A can back a standalone command later if wanted.

## Decided with the user

- Lift the inbox "changes nothing" promise **narrowly**: the report stays read-only; writes are possible only inside the opt-in, interactive tour.
- Scope is replies only.
- The user approves the exact text; the script posts exactly that text; one approval covers one comment.

## Design

**Tour change (`review/core/commands/inbox.md`, step 6c and boundaries).**

- For issue, Discussion, and PR attention items, offer **Reply** next to the existing choices (PR: review / triage / reply / skip; issue: issue / reply / skip; Discussion: reply / skip).
- Choosing Reply starts drafting immediately, before moving to the next item. Context comes only from that item's snapshot slice (read with `jq` as today). If the slice is truncated by the detail bounds (2000 body chars, 20 activity entries, 10 replies), say so before drafting.
- The draft is shown in full as Markdown in the assistant's reply, per the existing "Showing Text to the User" rule. The user can edit, rewrite, or abandon. Any change needs a fresh approval of the new full text.
- On explicit approval, write the body with the file-write tool (never a shell literal) and run the posting script. Report the posted comment URL. Mark the item replied; the tour continues with the next item.
- A posted reply does **not** count as a "launched command" for step 6d. The tour can still offer the next batch, because only that one item changed and the user saw it happen.
- Replies do not require a local checkout of the target repository (unlike the bulk/issue fan-out), because they touch no code.
- Boundary text in steps 0/6 is updated: the only write `inbox` performs itself is posting a user-approved reply through the bundled script. Report generation and non-interactive runs never write.

**Posting script (`review/core/scripts/inbox_reply.py`).**

- `post --snapshot <path> --item <type>#<number> --body-file <path> [--reply-to <comment-url>]`
- Resolves the item's GraphQL node ID (and, for Discussions, the reply-to comment's node ID) **from the snapshot**, so no hand-typed IDs and no posting to items outside the snapshot.
- Issues and PRs: GraphQL `addComment` on the subject. Discussions: `addDiscussionComment`, threaded under the top-level comment being answered when `--reply-to` is given (GitHub allows one nesting level, so a nested reply targets its top-level parent).
- Replaces em and en dashes (same rule as `assessment.py`), rejects an empty body, prints the new comment URL.
- Before posting, re-reads the item's `updatedAt`. If it is newer than the snapshot, it stops without posting and reports that the thread changed, so the user can decide (re-run inbox, or confirm with `--allow-stale` after looking).

**Drafting voice.** Write in the user's voice as a participant, not as a maintainer assessment. Use the harness's exposed humanizer skill when available (as `issue.md` does), otherwise the bundled voice guidance. No em or en dashes.

**Tests.** `tests/test_inbox_reply.py` with a fake `gh`: node ID resolution from a snapshot fixture, issue/PR/Discussion mutations, reply-to threading, dash replacement, empty body rejection, item not in snapshot, stale-thread refusal.

## Calls I made (check these)

- PR review-thread replies are excluded (triage owns them).
- Replies work without a local checkout.
- A posted reply does not end the tour batch.
- Stale-thread check refuses by default and needs an explicit override.
- Thread content beyond the snapshot bounds is not fetched; the assistant says what it could not see.

## Left to the builder

- Exact wording of the tour prompts and the boundary paragraphs.
- Reusing `inbox.py`'s GitHub GraphQL helper versus a minimal wrapper.
- Where in step 6b/6c the Reply sub-flow is documented (a new 6c subsection is fine).
