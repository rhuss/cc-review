# Data Model: Reply Command

All data lives in one private run directory created by `reply.py collect` under `$TMPDIR` (prefix `cc-review-reply.`, mode 0700, outside the invoking checkout). `reply.md` removes it at the end of every run. Nothing is persisted elsewhere.

## Run directory

| File | Written by | Purpose |
|---|---|---|
| `snapshot.json` | `collect`, `refresh` | Target identity, thread content within bounds, baseline for the change check |
| `draft.md` | `collect --draft-file` | Copy of a handed-over draft (from `issue`), byte-identical |
| `reply.md` | the assistant's file-write tool | The text to post (approved text, plus any requested rewording) |
| `attempt.json` | `post` | Record of a mutation attempt, written before the mutation |
| `posted.json` | `post` | Result of a successful post |
| `posted.md` | `post` | The prepared text that was sent, shown when it differs from the approved text |
| `.post.lock` | `post` | Per-run lock, so overlapping `post` calls never send two comments |

## Snapshot (`snapshot.json`)

```text
schema_version   1
host             "github.com" or the Enterprise host from the repository URL
repository       "owner/name"
viewer           login of the authenticated user
target
  type           "issue" | "pr" | "discussion"
  number         int >= 1
  id             GraphQL node id
  title          text
  url            item URL
  state          "OPEN" | "CLOSED" | "MERGED" (Discussion: derived from `closed`, "OPEN" | "CLOSED")
  answering      null, or { comment_id, url, parent_id, parent_url } for the comment being answered
                 (parent_id and parent_url name the top-level comment for Discussions; null for conversation comments)
flags
  locked         bool, plus lock_reason
  archived       bool
thread
  body           { text (bounded), author, editor, last_edited_at }
  comments[]     { id, url, author, author_is_bot, editor, created_at, last_edited_at, body (bounded),
                   replies[] (Discussions only, same shape) }
  reviews[]      pull requests only: { id, url, author, author_is_bot, created_at, last_edited_at, body }
  totals         { comments, reviews, replies_by_comment_id }
baseline
  at             item updatedAt as read (server time)
  title          text
  body_sha256    hash of the full body as read
  state          as above
  known          { node_id: last_edited_at or null } for every comment, reply and review read
  totals         each connection's totalCount at the read
  truncated      true when a connection had more entries than the window read; when either read is cut
                 short, any updatedAt after the baseline also reports "more-than-visible" (the item was updated)
since_changes    [] or the changes after --since (hand-off only); shown before the first approval
warnings[]       every bound that cut something, and every unread selected comment
```

Validation rules:
- `target.type` matches the platform type for `number`; a mismatch never produces a snapshot (FR-002).
- `answering.url` must be a comment of this item collected in the window; it is never taken from item text (FR-015, FR-021).
- All text fields pass through `clean_text` (terminal controls removed) and the bounds of R-003.

## Change (from `check`, `post`, `collect --since`)

```text
kind        "new-comment" | "edited-comment" | "new-reply" | "edited-reply" | "new-review"
            | "body-edited" | "title-changed" | "state-changed" | "more-than-visible"
id          node id (when known)
url         link to the comment or item
author      login (never the viewer, a bot, or an ignored author)
at          server timestamp
excerpt     first 300 characters of the new text (comments only), cleaned
edited_at   the edit time (edited comments and replies)
title       the new title (title-changed)
state       the new state (state-changed)
count       entries outside the read window (more-than-visible from a window count; null for "the item was updated")
```

Fingerprint: SHA-256 over the sorted `(kind, id, at, edited_at)` tuples. `post --accept` compares fingerprints, never texts.

## Attempt (`attempt.json`) and result (`posted.json`)

```text
attempt:  { body_sha256, target_id, reply_to_id, item_updated_at_before, existing_ids, started_at }
          (existing_ids: comment ids seen before the mutation, so an older identical comment is never taken
          as the attempt; started_at: local time of the attempt, for the 90-second wait before a retry)
posted:   { url, body_sha256, dashes_replaced, whitespace_normalized }
```

State transitions of one run:

```text
collected --(draft shown, approved)--> ready
ready --post: no change--> posted
ready --post: changed--> changed --(revise: refresh)--> collected
                                 --(post anyway: --accept FP)--> posted | changed (new changes)
                                 --(abandon)--> done
ready --post: failure, outcome known--> failed --(retry)--> ready
ready --post: failure, outcome unknown--> uncertain --(retry: search finds comment)--> already-posted
                                                    --(retry: search fails)--> unknown (no mutation)
```

At most one `posted` or `already-posted` per run directory (SC-008).

## Hand-off records

- **Tour to `reply`**: `reply <item url>` with the item's collected `url` (it keeps the GitHub Enterprise host that `--repo owner/name` could lose); for a Discussion where the tour identified the comment being answered, the target is that comment's URL taken from the snapshot's collected comment `url` fields instead. No draft text.
- **`issue` to `reply`**: `reply <issue url> --draft-file <rendered file> --since <issue updated_at as collected by issue>`.
