# Research: Reply Command

All decisions below resolve how the spec's requirements map onto the existing cc-review code. No open NEEDS CLARIFICATION remains.

## R-001: One stdlib script with subcommands, reusing the inbox collector helpers

- **Decision:** add `review/core/scripts/reply.py` (Python 3.9+, stdlib only, run with `python3 -B`) with subcommands `collect`, `check`, `post`, and `refresh`. It imports from `inbox.py`: `GitHub` (gh GraphQL wrapper with host handling, error shaping and the sandbox network hint), `InboxError`, `clean_text`, `REPO_PATTERN`, `snapshot_directory` and `save_snapshot` (private 0700 directory under `$TMPDIR`, outside the checkout). It imports `repair_dashes` from `assessment.py`.
- **Rationale:** the inbox collector already solves gh invocation, GraphQL error handling, host resolution from the repository URL, terminal-control stripping and private temporary files. Reusing them keeps one behavior for every cc-review collector.
- **Alternatives considered:** a shell script with `gh api` (rejected: quoting untrusted bodies and parsing GraphQL in shell is fragile); extending `inbox.py` with a reply mode (rejected: `inbox.py` is the read-only collector and must stay free of writes).

## R-002: Target resolution

- **Decision:** `reply.py collect TARGET [--repo owner/name]` accepts:
  - typed references `issue#N`, `pr#N`, `discussion#N` (N >= 1), repository from `--repo`, else `gh repo view --json nameWithOwner,url` in the invoking directory; failure there yields "use --repo owner/name or the item URL";
  - URLs `https://<host>/<owner>/<repo>/issues/N`, `/pull/N`, `/discussions/N`, with an optional trailing slash and query string (for example `?notification_referrer_id=...`, ignored); a disagreeing `--repo` is refused;
  - anchors `#issuecomment-N` and `#pullrequestreview-N` (conversation targets; the comment becomes the one being answered for drafting) and `#discussioncomment-N` (selects the Discussion comment);
  - refused: bare numbers ("add a type: issue#N, pr#N or discussion#N"), inline review comment forms (`#discussion_rN`, `/pull/N/files`, `/pull/N/files#r...`, `/pull/N/commits`), any other path or anchor.
  The script always runs `gh repo view [<host>/]<owner>/<name> --json nameWithOwner,url` (or without a repository argument for typed references without `--repo`), exactly as `inbox.collect` does, even when `--repo` or a URL names the repository: the host for every later GraphQL call comes from the returned URL, so GitHub Enterprise works wherever the GitHub CLI is authenticated and `GitHub.host` is never unset. Anchors are matched by their fragment id (`issuecomment-N`, `discussioncomment-N`, `pullrequestreview-N`), never by comparing whole URLs.
- **Type check:** one GraphQL query reads `repository(owner, name) { isArchived issueOrPullRequest(number: N) { __typename } discussion(number: N) { id } }`. `inbox.GitHub.graphql` passes every variable with `-f` as a string, and these arguments are `Int!`, so the validated integer is written into the query text (it comes from `parse_target`, digits only), while owner and name stay `-f` string variables. Issues, pull requests and Discussions share one number sequence, so one of the two fields is always null with a NOT_FOUND error and `gh` exits 1; `GitHub.call` already accepts errors next to usable data, and `reply.py` treats that NOT_FOUND for the other type as expected, not as a warning. A typed reference or URL whose type differs is refused with the correct form (for example "#70 is an issue: use issue#70"). An `/issues/N` URL that is a pull request is refused the same way.
- **Rationale:** explicit types avoid guessing; the single query keeps network use small.

## R-003: Thread reading and bounds

- **Decision:** `collect` reads the item once with a reply-specific detail query and writes `snapshot.json`:
  - all types: `id number title url updatedAt lastEditedAt body locked activeLockReason author { login __typename } editor { login __typename }`, viewer login, repository `isArchived`; issues and pull requests add `state`; Discussions have no `state` field, so state is derived from `closed` as `inbox.detail_query` does;
  - issue and pull request conversation: `comments(last: 50)`; pull request also `reviews(last: 20)` (summary bodies only; inline review threads are out of scope);
  - Discussion: `closed isAnswered`, `comments(last: 30)` each with `replies(last: 20)`;
  - every comment: `id url createdAt lastEditedAt body author { login __typename } editor { login __typename }`, plus `totalCount` and page info per connection.
  - Bounds: opening body 20,000 characters, each comment 4,000 characters (the `issue` collector's bounds). Each cut produces a warning naming what was not read (FR-004).
- **Rationale:** a reply needs more conversation than the inbox briefing; matching the `issue` collector's bounds keeps one disclosed limit for "conversation reads".
- **Selected Discussion comment outside the window:** reported as a warning; the command offers a top-level comment or another comment instead of guessing.

## R-004: Change detection (FR-011, FR-026)

- **Decision:** server timestamps, no local clock. The snapshot stores a baseline: the item's `updatedAt` at read (`baseline_at`), the comment and reply IDs with their `lastEditedAt`, each connection's `totalCount`, and the title, body hash and state. `check` re-reads with the same query plus `timelineItems(since: baseline_at, itemTypes: [...])` with `RENAMED_TITLE_EVENT, CLOSED_EVENT, REOPENED_EVENT` for issues and the same plus `MERGED_EVENT` for pull requests (the issue item-type enum has no merged event). A change is:
  - a comment, reply or review summary not in the baseline;
  - a known comment whose `lastEditedAt` differs, unless its `editor` is excluded (below);
  - a body whose `lastEditedAt` is later than the baseline (unless its `editor` is excluded), a different title, or a different state; for issues and pull requests the timeline gives the actor, and excluded actors do not count; Discussions have no timeline, so a title or state change there counts even when the user made it (a stated limitation);
  - a `totalCount` increase larger than the new entries visible in the window ("more changes than visible").
  Changes made by the viewer, by authors whose `__typename` is `Bot` or whose login ends in `[bot]`, or by logins passed with `--ignore-author` do not count. Label changes are never read, so they never count. Timestamps are compared as parsed aware datetimes, so `...Z` and `...+00:00` of the same instant are equal.
- **Fingerprint:** `check` returns the sorted change list and its SHA-256 fingerprint. `post --accept FINGERPRINT` posts only when the current change list has exactly that fingerprint ("post anyway accepts exactly the changes shown"); otherwise it reports the new list.
- **Revise:** `refresh` re-reads the thread into the same directory, replacing the baseline (FR-011 revise).
- **Hand-off baseline:** `collect --since TIME` additionally reports changes after TIME using timestamps only (`createdAt`/`lastEditedAt` later than TIME with the same exclusions, timeline events since TIME, body `lastEditedAt`). The snapshot baseline is still the fresh read, so the shown changes never block the post (FR-026).
- **Ignored authors:** `reply.md` resolves `pr_posting.ignore_authors` once, in its own step, by sourcing `scripts/resolve-config.sh` with `CC_REVIEW_CORE_DIR` set and calling `resolve_config_list pr_posting.ignore_authors`, as `review.md` does. It then passes each login as its own single-quoted `--ignore-author` argument, so `collect`, `check` and `post` each stay one simple command. Inside a checkout the project layer applies; outside, the user layer.
- **Alternatives considered:** the item's `updatedAt` alone (rejected by the spec review: it moves for labels and bot comments and may miss some edits); the review command's history fingerprint (rejected: PR-specific and counts no edits, while the user decided edits count).

## R-005: Posting and the at-most-once guarantee (FR-007, FR-016, SC-008)

- **Decision:** `post --body-file PATH [--reply-to-url URL] [--accept FINGERPRINT] [--ignore-author LOGIN ...]`:
  1. load the snapshot, prepare the body (R-006), resolve the Discussion parent from the snapshot (nested reply resolves to its top-level parent; never from free text);
  2. run the check (R-004) unless the accepted fingerprint matches;
  3. write `attempt.json` (body SHA-256, target, attempt time from the item's server `updatedAt` read just before) to the snapshot directory;
  4. send exactly one mutation: `addComment(subjectId, body)` for issues and pull requests, `addDiscussionComment(discussionId, body, replyToId?)` for Discussions, with the `replyToId` variable omitted when absent;
  5. on success write `posted.json` and print the comment URL.
  When a run finds an `attempt.json` without `posted.json` (an earlier attempt whose outcome is unknown), it first searches for a comment by the viewer whose body hash equals the hash recorded in `attempt.json` (the body that was attempted, not the current draft): the item's latest 50 comments, or for a Discussion reply the parent's latest replies; found means status `already-posted` with its URL and no mutation; a failed search means status `unknown` and no mutation (the command shows the item link and asks the user to check).
- **Rationale:** the attempt record makes retries idempotent without a local clock or a hidden marker in the comment (FR-013 forbids markers).
- **Body transport:** `gh api graphql -f body=<text>` passes raw strings, so a body starting with `@` or containing `=` reaches GitHub verbatim (`-f` is the raw-field flag; `-F` would read `@file`).

## R-006: Body preparation (FR-008, FR-009)

- **Decision:** `prepare_body(text)` normalizes line endings to LF, strips leading and trailing blank lines and trailing whitespace at the end of the body, replaces em and en dashes outside code with `assessment.DASH_RULES`, and returns the body plus counts (`dashes_replaced`, `whitespace_normalized`). A single final newline (every file the file-write tool or `render` writes ends with one) is removed silently and does not count as normalization, so an unchanged draft reports no difference. An empty result is refused. Code and links are protected by reply-specific rules: fenced blocks of three or more backticks or tildes that start a line (closed by a fence of the same character at least as long, so nested shorter fences stay inside), indented code blocks, inline code spans of any backtick run length (also across a line break within a paragraph), autolinks, bare URLs, and Markdown link destinations (real URLs can contain an en dash, for example Wikipedia article names). `assessment.CODE_SPANS` stays unchanged: the renderer's HTML escaping (`_safe`) uses it too, and widening it would let inline `~~~...~~~` text bypass escaping. Mentions and references contain no dashes to repair.
- **Post-result display:** `post` prints the counts; `reply.md` shows the posted text in full whenever a count is non-zero or the user's approval asked for rewording (FR-010).

## R-007: Exit codes and output

- **Decision:** every subcommand prints one JSON line on stdout and never prints thread text. `collect`/`refresh` print a summary (snapshot path, identity, warnings count, `since_changes` count). Exit codes: `0` success (`posted`, `already-posted`, `fresh`, `collected`); `1` error with `{"status":"error","message":...}`; `2` usage error; `3` changed (`check` or `post`) with the change list and fingerprint; `4` unknown outcome (cannot confirm an earlier attempt). Messages are user-safe, without tracebacks.

## R-008: Command, shims and harnesses

- **Decision:** `review/core/commands/reply.md` holds all behavior. Shims: `review/skills/reply/SKILL.md` (Claude Code and Codex), `review/opencode/command/reply.md`, `speckit/commands/speckit.cc-review.reply.md` registered in `speckit/extension.yml`. Each shim resolves core, verifies `commands/reply.md`, `scripts/reply.py` and `templates/participant-voice.md`, forwards arguments, and stays under 50 lines.
- **Arguments:** `reply <target> [--repo owner/name] [--draft-file PATH] [--since TIME] [--help]`. `--draft-file` starts from a given draft (keeps its voice); `--since` shows changes since a time before the first approval. `--unattended` is rejected with a clear message.
- **Voice:** new `review/core/templates/participant-voice.md` (the user's own voice as a participant: direct, first person, answers the question asked, no maintainer assessment structure). The humanizer skill is used when exposed, as `issue.md` step 5 does.

## R-009: `inbox` tour integration

- **Decision:** edit `review/core/commands/inbox.md`:
  - Boundaries: the tour's explicit hand-off now also names `reply`; `inbox` still writes nothing and makes no tool calls of its own besides snapshot reads and clean-up.
  - 6c action lists: PR review/triage/reply/skip (Reply may combine with review or triage); issue `issue`/reply/skip (mutually exclusive); Discussion reply/skip (replaces "textual suggestion only").
  - Hand-off order after confirmation: replies first, one at a time, each as `reply <item url>` with the item's collected `url` (a URL keeps the host: a typed reference with `--repo owner/name` resolves on `gh`'s default host, which can differ from the item's GitHub Enterprise host), or the Discussion comment's collected `url` when the tour identified one; then bulk runs; then issues. A reply that does not post does not stop the batch.
  - Without a local checkout: only Reply and skip are offered.
  - 6d: a batch whose only launched actions were replies offers the next unvisited items or a re-run.
  - Degradation: print `reply ...` commands as a text hand-off like the others.
- **Tests:** `tests/test_inbox_report.py` `TourAndFanoutContract` replaces `test_discussion_is_textual_only` and adds assertions for the new phrases.

## R-010: `issue` hand-off

- **Decision:** `assessment.py render` gains `--output PATH`: it writes the rendered comment to a temporary file in PATH's directory with mode 0600 and moves it into place with `os.replace` (so a re-render after the maintainer asks for a change replaces the previous draft), and still prints it as today. `issue.md` step 5 renders with `--output "$ASSESS_TMP/reply-draft.md"`; when step 4 removed `$ASSESS_TMP` before a maintainer question, step 5 first recreates a private directory with `mktemp -d "${TMPDIR:-/tmp}/cc-review-assess.XXXXXX"` and uses the issue `updated_at` kept in the evidence summary; after presenting a final (non-provisional) draft in interactive mode, it offers the hand-off. On acceptance it runs `reply <issue url> --draft-file "$ASSESS_TMP/reply-draft.md" --since <issue updated_at from the snapshot>` with the issue's collected `url` (a URL keeps the host: a typed reference with `--repo owner/name` resolves on `gh`'s default host, which can differ from the item's GitHub Enterprise host); `reply.py collect` copies the draft into its own private directory. The sequence is pinned in both command files: `issue` runs step 6 clean-up (which now also removes `reply-draft.md` before `rmdir`) only after `reply`'s `collect` has returned (collected or failed), and `reply.md` then continues from its thread-reading step. Never offered under `--unattended` or `--bulk`. Every `issue.md` boundary the hand-off touches is amended for it: "Never implement, post, ..." (issue itself still never posts), "Publishing requires a separate explicit user request" (accepting the hand-off is that request), "Service access is limited to the collector" and the tool limits (the hand-off runs `reply`, which collects under its own rules), and "Do not launch follow-up actions" (except this hand-off).
- **Hidden assessment block:** the rendered draft ends with `<!-- cc-review:assessment {...} -->`. `reply` keeps it (user decision) so later `issue --bulk` and CI runs recognize the issue as assessed, and states before the approval that the draft contains it.
- **Rationale:** the renderer writing the file guarantees the handed-over text is byte-identical to what `issue` showed (SC-007) without the model retyping it.

## R-011: Documentation

- **Decision:** README gains a "Reply" usage section and updates the inbox and issue sections; `docs/guide/docs/using/inbox-and-issue.md`, `docs/guide/docs/reference/cli.md` and `docs/guide/docs/reference/invocation.md` name the new command and flows. Shim summaries for `inbox` and `issue` mention the reply hand-off.
