# Data Model: Posted Marker Modes

## Posting settings (user config)

Stored only in `~/.cc-review/config.yml`.

| Field | Type | Rule |
|---|---|---|
| `posting.mode` | `marker-free` \| `markers` | Optional. Global value for local runs. |
| `posting.repositories` | map of `owner/name` to `marker-free` \| `markers` | Optional. Keys match the target repository case-insensitively; a key that is not `owner/name` is an error. |

Any other value stops the run before anything is posted (FR-005). A `posting` key in the project config, a profile or a `--config` file is ignored with a warning.

## Resolved posting mode (per run)

| Field | Type | Notes |
|---|---|---|
| `mode` | `marker-free` \| `markers` | |
| `source` | `flag` \| `repository` \| `global` \| `default` \| `ci` \| `recorded` | `ci` when running under `GITHUB_ACTIONS`; `recorded` for a resumed bulk run. |
| `repository` | `owner/name` | The target repository. |
| `command` | string | `review`, `triage`, `bulk`, `issue`, `issue-bulk`, `reply`, `unattended-issue`. |
| `still_posts` | list of marker names | Non-empty only in marker-free mode for commands not converted yet (FR-025). |
| `header` | string | The command's first output line (FR-007). |

Resolution: flag, then `posting.repositories[<repository>]`, then `posting.mode`, then `marker-free`. CI ignores all of them. A bulk run stores `mode` in its run options at start, and resume uses that stored value.

## Local record (per target repository and login)

Path: `${XDG_STATE_HOME:-~/.local/state}/cc-review/records/<host>/<owner>/<name>/<login>.json`, mode 0600, directories 0700. Kept until the user deletes it (FR-009a).

```text
LocalRecord
  schema_version: 1
  host, repository, user          identity; must match the run's, else treated as damaged
  attempts:    { <attempt_id>: Attempt }
  posts:       { <post_id>: Post }
  assessments: { <issue number>: Assessment }
  reviews:     { <pr number>: [ReviewRecord] }      phase 2
  threads:     { <pr number>: ThreadState }         phase 3
  summaries:   { <pr number>: SummaryRecord }       phase 3
```

### Attempt

| Field | Type | Notes |
|---|---|---|
| `attempt_id` | string | `<command>:<run id>:<item>:<surface>[:<target>]`. Unique per intended post. |
| `item` | string | `issue/<n>`, `pr/<n>` or `discussion/<n>`. |
| `surface` | `issue-comment` \| `pr-comment` \| `discussion-comment` \| `review` \| `thread-reply` | |
| `target` | string or null | Thread or comment being answered, when any. |
| `body_sha256` | hex | SHA-256 of the exact body after normalization (CRLF to LF, trailing whitespace stripped); for a review without its review line. |
| `started_at` | RFC 3339 UTC | Written before the network call. |
| `command`, `run_id`, `mode` | strings | For reports. |
| `review` | object, optional | Surface `review` only: what the review covers, a ReviewRecord without `review_id` and `submitted_at`. It moves to `reviews` when the attempt becomes a post, whoever settles it. |

### Post

| Field | Type | Notes |
|---|---|---|
| `post_id` | string | GitHub node id or database id. |
| `item`, `surface`, `target`, `body_sha256`, `command`, `run_id`, `mode` | | Copied from the attempt. |
| `url` | string | |
| `posted_at` | RFC 3339 UTC | GitHub's `createdAt` when known. |
| `settled_by` | `response` \| `text-match` \| `user` | How the post was confirmed (FR-010). |

### Assessment

| Field | Type | Notes |
|---|---|---|
| `assessment` | object | The full validated assessment (the fields of `assessment.py`). |
| `recommendation`, `label` | strings | Copied for quick reads. |
| `fingerprint` | hex | Same inputs as `ci.py` assess fingerprint (title, body, non-bot comments) for the unattended path. |
| `comment_url` | string or null | Null when assessed but not posted. |
| `assessed_at` | RFC 3339 UTC | |
| `command`, `run_id`, `mode` | strings | |

### ReviewRecord (phase 2)

`review_id`, `run_id`, `root_run_id`, `parent_run_id`, `base_oid`, `head_oid`, `coverage_key`, `complete` (bool), `submitted_at`, `mode`. The most recent entry, compared with the newest marker line on GitHub, sets the baseline (FR-010a).

### ThreadState and SummaryRecord (phase 3)

ThreadState: per root comment id, `handled_at`, `action`, `reply_ids` (own replies), `resolved` (bool). SummaryRecord: `summary_key`, `comment_id`, `posted_at`. They replace `.cc-review/.triage-state.json`, the bulk `actions` reply maps and the summary marker.

## State transitions

```text
Attempt:  (none) --begin--> open --finish(response)--> Post
                             open --settle(text match, createdAt >= started_at - 120 s)--> Post (settled_by=text-match)
                             open --settle(no match, interactive, user says posted)--> Post (settled_by=user)
                             open --settle(no match, interactive, user says post)--> open (new started_at) --> ...
                             open --settle(no match, unattended)--> open (skipped and reported; FR-010)
```

An open attempt left by an earlier run is settled before the same item and surface is posted again. Two runs never post the same text at once: `begin` reports busy when another run opened an attempt with the same item, surface and body hash less than 30 minutes ago (the lease of `run_state.claim_session`); after the lease, that attempt is settled first. The record lock itself is held only for the read-modify-write of one call.

## Validation rules

- Identity (`host`, `repository`, `user`) must equal the running identity; otherwise the file is treated as damaged (FR-009).
- `schema_version` must be 1. An unknown key is kept on rewrite, so a newer cc-review can add sections.
- Damaged or unreadable file: the run reports `Local record for <owner>/<name> is unreadable; continuing without it.` and treats it as empty; the next write moves it to `<file>.damaged-<UTC timestamp>`.
- "Already done" checks combine the record with markers on GitHub: done if either says so; the reviewed range comes from the most recent review in either source (FR-010a).

## Marker document entry

One per marker in `docs/markers.md`: `name`, literal format, surface, reader (script and function), purpose, effect of removal, marker-free behavior, decision (keep, shrink, replace, remove), phase, decision date. A "Not markers" section lists the `_Source:` lines, the attribution sentence and the `cc-review:*` labels.
