# Research: Inbox Decisive Context

## R1. Where to decide the window

**Decision**: on the raw GraphQL node, before shortening, as the function `decisive_window`. It returns the nodes to keep whole and the sentences about what is missing.
**Rationale**: the decision needs the real authors, timestamps and page metadata, and is testable without I/O.
**Alternatives considered**: raising the limits by path (cannot express "after the user's latest comment"); fetching the cut comments again (extra requests, forbidden).

## R2. Knowing that an earlier comment exists

**Decision**: use the collector's own search results. `commented` in an item's reasons proves that the user commented. When the conversation has unread nodes and no comment by the user was collected, the decisive text is incomplete if the item has that reason, or if the search's silence proves nothing: it failed, lost a match, or was capped. A capped search returns the most recently updated matches, so its silence does prove something for an item updated after its oldest match.
**Rationale**: no extra request. Without it, "never commented" and "commented long ago" look the same.
**Alternatives considered**: treating every long conversation without the user's comment as incomplete (contradicts decision 2 for review requests and mentions on busy items).

## R3. Knowing that an unread review thread may be the user's

**Decision**: with unread threads, look at reviews. Every inline comment belongs to a review by its author. Each review carries its number of inline comments (`inlineComments { totalCount }`, a field in the same request, checked read-only against github.com on 2026-12-24). With all reviews read, the user's numbers added up equal the user's collected inline comments exactly when nothing of theirs is unread. Otherwise a collected review or thread comment by the user, or the reasons `reviewed` or `commented` (or their failed or capped searches) when the review list is cut, make it possible.
**Rationale**: avoids flagging long pull requests that the user never reviewed. Only a pull request with both unread threads and unread reviews, or with unread comments by the user, is flagged.

## R4. Gaps after the anchor

**Decision**: a connection collected with `last: N` misses only older nodes. When its oldest collected node is newer than the user's latest comment, unread nodes may lie in the window, and the item is incomplete. This covers comments, Discussion replies and reviews with one rule.
**Known limit**: replies under Discussion comments that were not collected leave no trace. The existing notice covers them (spec, Edge Cases).

## R5. Bot test

**Decision**: the same test as `reply.py` (`__typename` is `Bot`, or the login ends in `[bot]`), as `is_bot` in `inbox.py`. `reply.py` keeps its private copy, and a test pins that both agree.
**Rationale**: `reply.py` is not part of this feature, and another branch is changing the posting commands.

## R6. Repeated texts

**Decision**: a thread's first comment and a Discussion's answer can appear twice; both copies are whole, so no reader meets a shortened copy. The user's review summary is repeated in every thread comment (up to 220 copies), so only one copy is whole: the one in `reviews`, or the first nested one when that review was not collected.
**Rationale**: keeps the size bounded.

## R7. Reading long texts

**Decision**: `inbox.md` requires checking the length first and reading a long text in slices with `jq`.
**Rationale**: harnesses cut long tool output, which would bring the fragment back at the last step.

## R8. The shared PR assessment

**Decision**: unchanged. It stays the authority for what `review` and `triage` can run; the incomplete-text rule only stops the inbox from recommending or recording an action.
