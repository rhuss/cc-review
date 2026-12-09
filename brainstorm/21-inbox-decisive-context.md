# Brainstorm: Inbox Decisive Context

**Date:** 2026-12-09
**Status:** idea
**Related:** #07 (repository-inbox), #14 (inbox-tour-orchestration, spec 012), #20 (reply-command), #22 (inbox-labels-triage-state)

## Problem Framing

An inbox run on ai-openshell/openshell (2026-12-09) put issue #4268 into "Needs your attention" as an Inferred item. The user had commented on 2026-11-11 with feedback on a PR stack. The stack's author posted a numbered follow-up on 2026-12-08. The snapshot cut both comments at 1,000 characters, so neither the report nor the tour briefing could tell whether the follow-up answered the user's points. The assistant's take said no reply was required, and the tour first leaned toward Skip. The user disagreed: deciding whether to answer needs the full text of exactly those two comments.

The same run had a second case. On PR #5858 the user's own Important review finding was cut before the part that named the requested fix. The tour could show the author's answer, but not what the user had asked for.

In both cases the dropped text was the text that decides who acts next. Older or unrelated activity was not the problem.

**Success:** for every attention item, the comments that decide the next action are complete in the snapshot. Where they still are not, the briefing names the cut comment, and the tour offers a way to read it in full before deciding. The take never recommends Skip on the strength of a fragment.

**Anti-goals:** a snapshot that grows without bound or slows the shared 120-second detail deadline; the tour re-collecting repository state (spec 012: the tour reads only the snapshot); the assistant guessing what a cut comment probably said.

## Current Behavior

- `review/core/scripts/inbox.py`, `detail_query`: issues and PRs collect `comments(last: 20)`; PRs add `reviews(last: 20)` and `reviewThreads(last: 20)` with `comments(last: 10)` per thread; Discussions collect `comments(last: 20)` with `replies(last: 10)`. GraphQL returns full bodies.
- `inbox.py`, `normalize_detail`: truncation happens client-side by path. `detail.body` keeps 2,000 characters and every other `body`, `messageHeadline`, `title` and `path` keeps 1,000. Each cut adds a per-path warning, and `scope.detail_bounds` advertises the limits.
- `inbox.py`, `hydrate`: any warning, a cut included, sets the item's `context_complete` to false. The snapshot therefore already flags cut items, but harmless cuts are common, so the flag does not separate a cut decisive comment from a cut bot walkthrough.
- `review/core/scripts/reply.py`: `BODY_LIMIT = 20000`, `COMMENT_LIMIT = 4000`, `CONVERSATION_WINDOW = 50`. A `reply` hand-off therefore reads the same thread with four times the comment budget. `reply` does not read PR review threads at all (`reply.py:58` sends them to triage), and triage covers only the user's own cc-review findings on another author's PR, or feedback on the user's own PR. A hand-written review-thread comment therefore has no tour action that shows it in full.
- `review/core/scripts/assess_issue.py` (the `issue` command) already reads 50 comments at 4,000 characters (`COMMENT_BODY_CHARS`) and the issue body at 20,000.
- `review/core/commands/inbox.md` section 3: "If you cannot inspect all decisive retrieved context, say that in the item's assessment." Nothing defines "decisive", and no rule stops a take from recommending Skip on incomplete text.
- Section 6b: the per-item briefing subagent reads only that item's snapshot slice. Section 6c: Reply reads the full thread itself, and abandoning a reply does not stop the batch.

## Ideas

1. **A decisive window.** Mark a set of decisive nodes per item before capping: the viewer's latest conversation comment, review summary, review-thread comment, Discussion comment or reply, and every node after it in the same conversation or thread. ~~Cap those at 4,000 characters (`reply.py`'s `COMMENT_LIMIT`).~~ Superseded by Decision 1: human text in the window is not capped. The bodies are already fetched, so this needs no extra API call; only the snapshot grows. `scope.detail_bounds` gains an entry that describes the window rule.
2. **A window start when the viewer never commented.** For `review_requested`, `assigned` and `mentioned` items, start the window at the comment that mentions the viewer, or at the last few comments when no such comment is in range.
3. **A per-item completeness flag.** The collector adds `decisive_complete` and lists the decisive nodes it could not keep whole. After Decision 1 that leaves window coverage: `hasPreviousPage` is true and the viewer's latest comment is not among the collected nodes. The briefing states it in one line, for example "Decisive text complete", or "Your latest comment is older than the 20 collected comments".
4. **A tour rule for incomplete decisive text.** When `decisive_complete` is false, the take may not recommend Skip. The item's question lists Reply first, described as "Read the full thread, then decide (abandoning is free)". For PRs where the decisive text lives in review threads, Triage plays that role.
5. **Quote rather than summarize decisive text in briefings.** The 6b subagent prompt asks for the decisive comments quoted within the bounds, since they decide the action, and summaries of everything else.
6. **A read-only "Read in full" tour action (probably dropped).** A hand-off to `reply.py collect` that shows the thread without drafting. Reply with Abandon already covers this, and a separate read action blurs spec 012's "never re-collects" rule.

## Decisions

1. **Human text in the decisive window is not capped; bots keep 1,000 (2026-12-09).** Comments, replies and review summaries a human wrote inside the decisive window are kept whole, up to GitHub's own 65,536-character limit. Bot-authored nodes stay at 1,000 characters even inside the window, and everything outside the window keeps today's caps. Reason: a 4,000 cap would cut the same comments in `reply` too, so the tour's fallback would not show them either. Bot detection uses the same test as `reply.py` (`author.__typename` is `Bot`, or the login ends in `[bot]`); the detail query already fetches `author { login __typename }`.
   - *Proposed, not yet confirmed:* a cut bot comment does not make the decisive text incomplete.

## Open Questions

- Where does the decisive window start when the viewer never commented: at the mention, at the review request, or at the last N comments?
- For PR review threads, is the decisive set every thread the viewer commented on, or only threads the viewer owns according to `reviewer_activity.py`? Hand-written review-thread comments have no tour action that reads them in full (see Current Behavior).
- Does "never recommend Skip on incomplete text" get too pushy on bot-heavy threads? Would "Uncertain, read first" be better phrasing?
- `assess_issue.py` already reads comments at 4,000 characters. Should the `issue` command also lift that cap for human comments, so `issue` does not cut a comment that the inbox showed whole?

## Out of Scope

- Changing `reply`'s own bounds.
- Re-collecting repository state during the tour.
