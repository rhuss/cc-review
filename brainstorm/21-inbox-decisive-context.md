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
2. **A window start when the viewer never commented.** ~~For `review_requested`, `assigned` and `mentioned` items, start the window at the comment that mentions the viewer, or at the last few comments when no such comment is in range.~~ Superseded by Decision 2: the whole collected conversation.
3. **A per-item completeness flag.** The collector adds `decisive_complete` and lists the decisive nodes it could not keep whole. After Decision 1 that leaves window coverage: `hasPreviousPage` is true and the viewer's latest comment is not among the collected nodes. The briefing states it in one line, for example "Decisive text complete", or "Your latest comment is older than the 20 collected comments".
4. **A tour rule for incomplete decisive text.** When `decisive_complete` is false, the take may not recommend Skip. The item's question lists Reply first, described as "Read the full thread, then decide (abandoning is free)". For PRs where the decisive text lives in review threads, Triage plays that role.
5. **Quote rather than summarize decisive text in briefings.** The 6b subagent prompt asks for the decisive comments quoted within the bounds, since they decide the action, and summaries of everything else.
6. **A read-only "Read in full" tour action (probably dropped).** A hand-off to `reply.py collect` that shows the thread without drafting. Reply with Abandon already covers this, and a separate read action blurs spec 012's "never re-collects" rule.

## Decisions

1. **Human text in the decisive window is not capped; bots keep 1,000 (2026-12-09).** Comments, replies and review summaries a human wrote inside the decisive window are kept whole, up to GitHub's own 65,536-character limit. Bot-authored nodes stay at 1,000 characters even inside the window, and everything outside the window keeps today's caps. Reason: a 4,000 cap would cut the same comments in `reply` too, so the tour's fallback would not show them either. Bot detection uses the same test as `reply.py` (`author.__typename` is `Bot`, or the login ends in `[bot]`); the detail query already fetches `author { login __typename }`.
   - Confirmed 2026-12-10: a cut bot comment does not make the decisive text incomplete.
2. **When the viewer never commented, the window is the whole collected conversation (2026-12-09).** This covers review requests, assignments and mentions: the description plus every human comment in the collected conversation (at most 20; Discussion replies included). Other people's PR review threads stay outside the window. Reason: these are the items where the user has no context of their own, so a partial window brings the guessing back. Alternatives dropped: anchoring at the review request (the snapshot has no request timestamp, so it needs an extra API call) and anchoring at the `@login` mention (misses team mentions and saves space only on long threads).
   - *Proposed, not yet confirmed:* when the viewer authored the item but never commented, the description counts as their latest text, so the window is again the whole collected conversation.
3. **The window when the viewer did comment (2026-12-09).** The decisive set is:
   - every comment, reply, review summary and review-thread comment the viewer wrote anywhere in the item, kept whole wherever it sits;
   - everything after the viewer's latest conversation comment (or Discussion comment or reply) in the conversation;
   - every unresolved PR review thread the viewer wrote in, whole, whether the viewer typed the comment by hand or cc-review posted it as a finding.

   Resolved threads keep today's caps. Threads on the viewer's own PR that the viewer never joined stay outside, because author triage reads them in full. Reason for keeping all of the viewer's comments whole: a short later ping ("any update?") would otherwise start the window after the real request, and #4268 would be cut again. Reason for all unresolved threads: triage re-reads owned findings in full, so hand-typed review comments are the ones with no other path (the #5858 shape).
   - **No markers.** The window uses only facts GitHub returns for every node: the author's login, the bot test from Decision 1, and the thread's resolved state. It does not use `owned_root`'s `_Source:` line or `cc-review:run-id` marker, so it works the same on projects that forbid markers. Option "only owned threads" was dropped for that reason as well.
4. **No recommendation on incomplete decisive text (2026-12-10).** After Decisions 1 to 3, the decisive text is incomplete only when the window reaches past what the collector read: the viewer's latest comment is older than the collected conversation comments, a review thread the viewer joined is older than the collected threads, or the shared detail deadline ran out. In that case the item's certainty is Uncertain, the take recommends no action at all (neither Skip nor Reply), and the briefing names what is missing and links the item so the user can read it in the browser. The tour question carries no "(Recommended)" label; Skip stays available. Reasons: recommending Reply on a fragment is the same guess as recommending Skip, in the other direction; and `reply` drafts straight from the thread without showing it (`reply.md` step 2 and 3), so describing Reply as "read the full thread first" would mislead. This answers the "too pushy on bot-heavy threads" worry, since bot cuts no longer count. Idea 6 ("Read in full" tour action) stays dropped.

## Open Questions

- `assess_issue.py` already reads comments at 4,000 characters. Should the `issue` command also lift that cap for human comments, so `issue` does not cut a comment that the inbox showed whole?

## Out of Scope

- Changing `reply`'s own bounds.
- Re-collecting repository state during the tour.
- Marker policy (decided 2026-12-10, tracked separately): no new markers in posted content; existing ones stay for now. The rule goes into the constitution as its first principle: a minimal set of state markers that readers would not take for noise, used only when the alternatives are much worse; every new marker is proposed with an alternative, its pros and cons, and the user's explicit OK; a document explains every marker and its purpose. The marker inventory, that document and rhuss/cc-review#48 (plain `issue` comments) form their own spec. #21 adds no marker, so it does not depend on that work.
