# Contract: Snapshot

`decisive_window(node, kind, viewer, reasons, searched)` returns `(whole, missing)`.

- `node`: the raw conversation answer; `kind`: `pr`, `issue` or `discussion`; `viewer`: the user's login (compared without case); `reasons`: the item's discovery reasons; `searched`: the reasons whose search would have returned this item if it matched.
- `whole`: the nodes whose `body` stays whole. `missing`: sentences for `decisive_missing`.

| Text | Window |
|---|---|
| The user's comment, reply, answer, review summary, thread comment | always |
| Conversation text at or after the user's latest comment | yes |
| All conversation text and the description, when the user never commented | yes |
| Human comments of an unresolved thread the user wrote in | yes |
| Bot text | never |
| Everything else | no |

| Missing when | Sentence names |
|---|---|
| The user commented (or may have), no comment of theirs was collected, and earlier comments are unread | the user's latest comment |
| Unread comments, replies or reviews may be newer than the user's latest comment | the kind of text |
| Unread threads may include one the user wrote in | review threads |
| Reviews are unread, none by the user was collected, and the user may have reviewed | earlier review summaries |
| An unresolved thread the user wrote in (or may have) has unread comments in the middle | the thread's link |
| A conversation part could not be read | the part |
| The item could not be read, including the expired time limit | a fixed sentence; the raw error stays in `warnings` |
