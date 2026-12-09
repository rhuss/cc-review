# Contract: `review/core/scripts/reply.py`

Python 3.9+, stdlib only, invoked as `python3 -B '<core>/scripts/reply.py' <subcommand> ...`. Every subcommand prints exactly one JSON line on stdout and never prints thread text. Errors are user-safe, without tracebacks.

## Exit codes

| Code | Meaning | stdout |
|---|---|---|
| 0 | success | `{"status": "collected" \| "fresh" \| "posted" \| "already-posted", ...}` |
| 1 | error (network, permission, locked, not found, invalid target) | `{"status": "error", "message": "..."}` |
| 2 | usage error (argparse) | usage on stderr |
| 3 | changed since baseline; nothing posted | `{"status": "changed", "changes": [...], "fingerprint": "<sha256>"}` |
| 4 | outcome not known yet or not confirmable; nothing posted now | `{"status": "unknown" \| "pending" \| "busy", "item_url": "...", "message": "..."}`; `pending` adds `seconds` to wait |

## `collect`

```text
reply.py collect TARGET [--repo owner/name] [--draft-file PATH] [--since TIME] [--ignore-author LOGIN]...
```

- TARGET forms and refusals: research R-002. Refusal messages name the accepted form (`issue#N`, `pr#N`, `discussion#N`, or the item URL) or `triage` for inline review comments.
- Creates the run directory, writes `snapshot.json` (data-model), copies `--draft-file` to `draft.md` byte for byte, computes `since_changes` when `--since` is given.
- stdout: `{"status":"collected","run_dir":...,"snapshot":...,"repository":...,"type":...,"number":...,"title":...,"url":...,"answering":<url or null>,"locked":bool,"archived":bool,"warnings":n,"since_changes":n,"draft":<path or null>}`.
- On any error the run directory is removed (no partial state).
- `--unattended` is not an option (argparse rejects it); `reply.md` rejects it earlier with a clear message.

## `refresh`

```text
reply.py refresh --run-dir DIR
```

Re-reads the thread for the same target and replaces `snapshot.json` (new baseline). Keeps `draft.md`, `reply.md`. stdout like `collect` with `"status":"collected"`.

## `check`

```text
reply.py check --run-dir DIR [--ignore-author LOGIN]...
```

Compares the live item with the baseline (research R-004). Exit 0 `{"status":"fresh"}` or exit 3 with the change list and fingerprint. Never writes.

## `post`

```text
reply.py post --run-dir DIR --body-file PATH [--reply-to-url URL] [--accept FINGERPRINT] [--ignore-author LOGIN]...
```

Order: load snapshot; take the per-run lock (held by another `post`: exit 4 `busy`); refuse when `posted.json` exists (prints `already-posted` with its URL); prepare body (empty is an error); resolve `--reply-to-url` against the snapshot (Discussion only; nested resolves to its top-level parent; unknown URL is an error); when `attempt.json` exists without `posted.json`: within 90 seconds of that attempt exit 4 `pending` (GitHub may still be creating the comment), otherwise run the duplicate search (found: exit 0 `already-posted`; search failed: exit 4 `unknown`); run the check unless `--accept` equals the current fingerprint (changed: exit 3); write `attempt.json`; send exactly one mutation; write `posted.json`.

stdout on success: `{"status":"posted","url":...,"dashes_replaced":n,"whitespace_normalized":bool,"posted_file":<path of the prepared body>}`.

Mutations (named, so tests can match them):

```graphql
mutation ReplyComment($subjectId: ID!, $body: String!) {
  addComment(input: {subjectId: $subjectId, body: $body}) { commentEdge { node { url } } }
}
mutation ReplyDiscussion($discussionId: ID!, $body: String!, $replyToId: ID) {
  addDiscussionComment(input: {discussionId: $discussionId, body: $body, replyToId: $replyToId}) { comment { url } }
}
```

The `replyToId` variable is omitted when there is no parent. Variables are passed with `gh api graphql -f name=value` (raw strings).

Read queries are named `ReplyResolve`, `ReplyThread_<type>` and `ReplyDuplicateSearch` for the fake `gh` in tests. Integer arguments (item number, connection sizes) are written into the query text; only strings (owner, name, node ids, body, timestamps) travel as `-f` variables. `ReplyResolve` tolerates the NOT_FOUND error for the field of the other item type.

## Library functions (unit-tested)

| Function | Contract |
|---|---|
| `parse_target(text)` | returns `{kind: "typed"\|"url", type, number, owner?, repo?, host?, anchor?}` or raises `ReplyError` |
| `prepare_body(text)` | returns `(body, dashes_replaced, whitespace_normalized)`; a single final newline is dropped without counting; raises `ReplyError("reply body is empty")` |
| `resolve_parent(snapshot, url)` | top-level Discussion comment id for a top-level or nested reply URL; raises for unknown URLs or non-Discussions |
| `detect_changes(baseline, live, viewer, ignored)` | list of changes (data-model) excluding viewer, bots, ignored logins; labels never appear |
| `changes_since(live, time, viewer, ignored)` | timestamp-only variant for `--since` |
| `fingerprint(changes)` | SHA-256 over sorted `(kind, id, at, edited_at)` |
| `same_instant(a, b)` | aware-datetime equality for `Z` and `+00:00` forms |
