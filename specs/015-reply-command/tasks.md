---
description: "Task list for the reply command"
---

# Tasks: Reply Command

**Input**: Design documents from `specs/015-reply-command/` (plan.md, spec.md, research.md, data-model.md, contracts/reply-script.md, contracts/reply-command.md, quickstart.md)

**Tests**: Included. The plan defines `tests/test_reply.py`, contract assertions in `tests/test_inbox_report.py`, renderer tests in `tests/test_assessment.py`, and shim checks in `tests/run.sh`; this project writes the failing test before the code.

**Organization**: Grouped by user story (US1 direct reply, US2 inbox tour, US3 `issue` hand-off). Paths are repository-relative to the worktree root.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: US1, US2, US3

---

## Phase 1: Setup (Shared Test Infrastructure)

**Purpose**: fixtures and a fake `gh` so every later task can be test-first without network access.

- [X] T001 Create thread fixtures in `tests/fixtures/reply/`: `issue-210.json` (open issue `I_210`, `updatedAt` `2026-11-28T10:00:00Z`, three comments by `alice`, `dependabot[bot]` (`__typename: Bot`) and the viewer `maint`), `pr-109.json` (open PR `PR_109`, two conversation comments, one review summary), `discussion-12.json` (Discussion `D_12`, top-level comment `DC_3` with URL `https://github.com/acme/widget/discussions/12#discussioncomment-3` and one nested reply `DC_4` `...#discussioncomment-4`), and `resolve.json` (repository `acme/widget`, `isArchived: false`, number 70 is an Issue, 109 a PullRequest, 12 a Discussion; every resolve answer carries a GraphQL `errors` entry of type NOT_FOUND for the other field and the fake `gh` exits 1, as GitHub does). Every comment and the opening body carry `id url createdAt lastEditedAt body author { login __typename } editor { login __typename }`; Discussions carry `closed` and no `state`; connections carry `totalCount` and `pageInfo`.
- [X] T002 Create the test module skeleton `tests/test_reply.py` (`unittest`, import `reply` from `review/core/scripts` via `sys.path`, as `tests/test_inbox.py` does) with a `FAKE_GH` script modeled on `tests/test_inbox.py`: it logs argv as JSON lines to `$REPLY_TEST_LOG`, answers `repo view`, and answers GraphQL by operation name (`ReplyResolve`, `ReplyThread_issue`, `ReplyThread_pr`, `ReplyThread_discussion`, `ReplyDuplicateSearch`, `ReplyComment`, `ReplyDiscussion`) from a fixture file named by `$REPLY_TEST_FIXTURE`, with switches for errors, a timeout-like failure, and a modified "live" thread for change detection. Add a `run_cli(*args)` helper that sets `PATH`, `TMPDIR` (a temp dir outside the checkout) and `PYTHONDONTWRITEBYTECODE=1`, and a helper that returns the logged GraphQL calls with their `-f` variables, so tests can assert that integer arguments appear in the query text and never as `-f` variables.
- [X] T003 Wire the suite into `tests/run.sh`: add `test_reply()` next to `test_inbox_report()` with the same shape (run `python3 -B "$ROOT/tests/test_reply.py"`, pass/fail with output), and add `run_test test_reply` to the run list.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: pure library functions every subcommand uses. No network.

- [X] T004 [P] Write failing tests in `tests/test_reply.py` class `TargetParsing` for `parse_target` (contracts/reply-script.md, research R-002): accepts `issue#210`, `pr#109`, `discussion#12`; accepts `https://github.com/acme/widget/issues/210`, `/pull/109`, `/discussions/12`, Enterprise host `https://ghe.example.com/acme/widget/issues/1`; a trailing slash and a query string such as `?notification_referrer_id=NT_1` are accepted and ignored; anchors `#issuecomment-5`, `#pullrequestreview-7` (conversation, answering comment) and `#discussioncomment-3` (selected Discussion comment) are returned as fragment ids; refuses `210`, `issue#0`, `commit#1`, `#discussion_r9`, `/pull/109/files`, `/pull/109/files#r9`, `/pull/109/commits`, other paths; refusal messages name the accepted forms, and inline review forms name `triage`.
- [X] T005 [P] Write failing tests in `tests/test_reply.py` class `BodyPreparation` for `prepare_body`: `"Yes — that works"` gives `("Yes, that works", 1, False)` (exact replacement per `assessment.DASH_RULES`); `"Thanks!\n"` gives `("Thanks!", 0, False)` (a single final newline is not a difference); a backtick-fenced block and a `~~~` fenced block starting at the beginning of a line, each containing `a — b` and `--flag`, stay unchanged (count 0); an inline `x ~~~ a — b ~~~ y` (not a fence) is repaired; inline code unchanged; CRLF becomes LF; leading/trailing blank lines and trailing whitespace are stripped and reported as `whitespace_normalized: True`; `"  \n "` raises `ReplyError("reply body is empty")`; `"@tals thanks!\nkey=value"` is returned unchanged.
- [X] T006 [P] Write failing tests in `tests/test_reply.py` class `TimeAndFingerprint`: `same_instant("2026-11-28T10:00:00+00:00", "2026-11-28T10:00:00Z")` is True, one second later is False; `fingerprint` is order-independent over `(kind, id, at)` and changes when any tuple changes.
- [X] T007 Add a regression case to `tests/test_assessment.py` that `render` still HTML-escapes an inline `~~~<b>x</b>~~~` in the body (guards against anyone widening `assessment.CODE_SPANS`, which `_safe` shares); `assessment.CODE_SPANS` itself stays unchanged.
- [X] T008 Create `review/core/scripts/reply.py` with a module docstring in the style of `inbox.py` (purpose, usage, exit codes 0/1/2/3/4 from contracts/reply-script.md, "Needs network access to the GitHub API"), `sys.path.insert(0, <script dir>)`, imports from `inbox` (`GitHub`, `InboxError`, `clean_text`, `REPO_PATTERN`, `snapshot_directory`) and `assessment` (`DASH_RULES`), `class ReplyError(Exception)`, a reply-specific code pattern (backtick fences, `~~~` fences anchored at line start with `re.M`, inline code), and implement `parse_target`, `prepare_body`, `same_instant`, `fingerprint` until T004 to T006 pass (`python3 -B tests/test_reply.py`).

**Checkpoint**: library functions green; `bash tests/run.sh reply` passes.

---

## Phase 3: User Story 1 - Reply to a conversation with one approval (Priority: P1) MVP

**Goal**: `reply <target>` reads the thread, the assistant drafts and shows it with the target line, and one approved comment is posted, with change detection and an at-most-once guarantee.

**Independent Test**: quickstart.md sections 1 to 3 (`python3 -B tests/test_reply.py`; live: `reply issue#1 --repo you/reply-sandbox`, approve, exactly one comment; a comment from another account before approval stops the post; a label does not).

### Tests for User Story 1

- [X] T009 [P] [US1] Write failing CLI tests in `tests/test_reply.py` class `Collect`: `collect issue#210 --repo acme/widget` exits 0 and prints one JSON line with `status: collected`, `run_dir`, `title`, `answering: null`, `locked`, `archived`, `warnings`; the run dir is under `$TMPDIR` with mode 0700 and holds `snapshot.json` matching data-model.md (`schema_version 1`, `host`, `repository`, `viewer`, `target`, `flags`, `thread`, `baseline` with `at`, `title`, `body_sha256`, `state`, `known`); stdout never contains comment text; the logged `ReplyResolve` call has the number in the query text and no numeric `-f` variable, and `gh repo view acme/widget --json nameWithOwner,url` was called even though `--repo` was given; `issue#210` with neither `--repo` nor a gh repository context (fake `repo view` fails) exits 1 with "use --repo owner/name or the item URL"; `pr#70` exits 1 naming `issue#70`; an `/issues/109` URL for the PR exits 1; a URL with `--repo other/repo` exits 1; `discussion#12` with `#discussioncomment-4` sets `answering.parent_id` to `DC_3`; a selected comment outside the window yields a warning, not a guess; a body over 20,000 characters, a comment over 4,000 characters, and `totalCount` larger than the window each add a warning naming what was not read; `locked: true` and `isArchived: true` are reported; an error leaves no run dir behind; `--draft-file` is copied byte for byte to `draft.md`; argparse rejects `--unattended` (exit 2).
- [X] T010 [P] [US1] Write failing tests in `tests/test_reply.py` class `ChangeDetection` for `detect_changes` and the `check` subcommand: no change gives exit 0 `fresh`; a new comment by `alice` gives exit 3 `changed` with kind `new-comment`, its URL, author and a 300-character excerpt, and a fingerprint; an edited known comment (`lastEditedAt` differs) gives `edited-comment`; a new nested Discussion reply gives `new-reply`, an edited known reply gives `edited-reply`; a new PR review summary gives `new-review`; a body `lastEditedAt` after the baseline gives `body-edited`; a different title or state gives `title-changed`/`state-changed`; comments by the viewer, by `__typename: Bot`, by a login ending in `[bot]`, and by `--ignore-author carol` are ignored, and so are body or comment edits whose `editor` is the viewer, a bot or an ignored login; an item `updatedAt` that moved with no counted change (label) stays `fresh`; a `totalCount` increase larger than the visible new entries gives `more-than-visible`; `Z` versus `+00:00` of the same instant is never a change; `check` never writes to the run dir.
- [X] T011 [P] [US1] Write failing tests in `tests/test_reply.py` class `Posting`: an issue reply sends exactly one `ReplyComment` mutation with `subjectId == "I_210"` and prints `status: posted` with the URL, `dashes_replaced`, `whitespace_normalized`; a PR reply uses `subjectId == "PR_109"`; a Discussion reply to `#discussioncomment-4` sends `ReplyDiscussion` with `discussionId == "D_12"` and `replyToId == "DC_3"`; without `--reply-to-url` the `replyToId` variable is absent from argv; `--reply-to-url` on an issue exits 1; a body file `"@tals thanks!\nkey=value"` appears verbatim as the `body=` argument in the fake `gh` log; an empty body exits 1 with no mutation; a live change exits 3 with no mutation; `--accept <fingerprint>` of exactly that change posts, and an extra change after it exits 3 again; `attempt.json` is written before the mutation and `posted.json` after; a second `post` in the same run dir prints `already-posted` with no mutation; an `attempt.json` without `posted.json` plus a viewer comment whose body hash equals the hash in `attempt.json` (even when `reply.md` changed since) prints `already-posted` with no mutation, and for a Discussion reply the search reads the parent's replies; a `resolve_parent` unit case covers top-level, nested and unknown URLs and a non-Discussion snapshot; the same with a failing search exits 4 `unknown` with the item URL and no mutation; a failed mutation exits 1 and does not retry.
- [X] T012 [P] [US1] Write failing tests in `tests/test_reply.py` class `Refresh`: `refresh --run-dir DIR` replaces `snapshot.json` with the live thread (new `baseline.at` and `known`), keeps `draft.md` and `reply.md`, and a following `check` is `fresh`.

- [X] T013 [P] [US1] Add `test_reply_command_shims()` to `tests/run.sh` (next to `test_issue_command_renamed_from_assess`): each of the three shims contains `commands/reply.md` and `templates/participant-voice.md`; the skill name is `reply`; `speckit/extension.yml` registers `file: commands/speckit.cc-review.reply.md`; add `run_test test_reply_command_shims`; extend the existing "shim under 50 lines" loop to `"$ROOT"/speckit/commands/*.md`.
- [X] T014 [P] [US1] Add class `ReplyCommandContract` to `tests/test_reply.py` asserting phrases in `review/core/commands/reply.md`: `Showing Text to the User`, `Posting to`, `as a new top-level comment`, `exact text` or `fresh approval`, `mechanical fixes only`, `--accept`, `refresh`, `never retry`, `it has no unattended mode`, `resolve_config_list pr_posting.ignore_authors`, `never \`jq -r\``, `cc-review-reply.`, the clean-up of the run directory, `non-interactive` together with `never post` (FR-014), `untrusted` (FR-015), and `a new target needs a fresh approval` (FR-007). Confirm these fail before T021.

### Implementation for User Story 1

- [X] T015 [US1] Implement target resolution in `review/core/scripts/reply.py`: always run `gh repo view [<host>/<owner>/<name>] --json nameWithOwner,url` (repository from the URL or `--repo`, else the gh context; failure: "use --repo owner/name or the item URL") and set `GitHub.host` from the returned URL as `inbox.collect` does; the `ReplyResolve` query `repository(owner: $owner, name: $name) { isArchived issueOrPullRequest(number: <N>) { __typename } discussion(number: <N>) { id } }` with the validated integer written into the query text (strings as `-f` variables); the NOT_FOUND error for the other type is expected and ignored; type mismatch refused with the correct form.
- [X] T016 [US1] Implement the `ReplyThread_<type>` queries and normalization in `review/core/scripts/reply.py` per research R-003: all types `id number title url updatedAt lastEditedAt body locked activeLockReason author { login __typename } editor { login __typename }` plus `viewer { login }`; issues and PRs add `state`, Discussions derive it from `closed` (they have no `state` field); connection sizes are written into the query text; issue and PR `comments(last: 50)`; PR `reviews(last: 20)`; Discussion `closed isAnswered comments(last: 30) { ... replies(last: 20) }`; every comment `id url createdAt lastEditedAt body author { login __typename } editor { login __typename }`; bounds "opening body 20,000 characters, each comment 4,000 characters" with a warning per cut and per truncated connection; text through `clean_text`; `answering` resolved from the anchor against collected comment URLs (nested Discussion reply to its top-level parent; not found: warning).
- [X] T017 [US1] Implement `collect` and `refresh` in `review/core/scripts/reply.py`: private run dir via `inbox.snapshot_directory("cc-review-reply.")`, `snapshot.json` written with mode 0600 through a temporary file and `os.replace` (not `inbox.save_snapshot`, which refuses an existing file) with the data-model fields and `baseline`, `--draft-file` copied to `draft.md` (new file, mode 0600), one JSON summary line on stdout, run dir removed on any error; `refresh --run-dir DIR` re-reads the same target and replaces the snapshot. Make T009 and T012 pass.
- [X] T018 [US1] Implement `detect_changes(baseline, live, viewer, ignored)` and the `check` subcommand in `review/core/scripts/reply.py` per research R-004 and the data-model "Change" shape, including the timeline read `timelineItems(since: $since, itemTypes: [...])` for issues (`RENAMED_TITLE_EVENT, CLOSED_EVENT, REOPENED_EVENT`) and pull requests (adds `MERGED_EVENT`) with actor exclusions, `editor` exclusions for body and comment edits, bot detection (`__typename == "Bot"` or login ending in `[bot]`), the Discussion limitation (title or state changes count, no timeline), and exit 3 with `changes` and `fingerprint`. Make T010 pass.
- [X] T019 [US1] Implement `post` in `review/core/scripts/reply.py` in the order of contracts/reply-script.md: `posted.json` short-circuit, `prepare_body`, `--reply-to-url` resolution from the snapshot only, duplicate search when `attempt.json` exists (`ReplyDuplicateSearch` over the latest 50 comments, or the parent's latest replies for a Discussion reply, for a viewer comment whose body hash equals the hash recorded in `attempt.json`), the check unless `--accept` matches, `attempt.json`, exactly one `ReplyComment` or `ReplyDiscussion` mutation via `GitHub.graphql` (variables as `-f` raw fields; omit `replyToId` when absent), `posted.json`, and the success line with `posted_file`. Add `main(argv)` with argparse subcommands and `if __name__ == "__main__": sys.exit(main())`; map `InboxError`/`ReplyError` to exit 1 JSON. Make T011 pass.
- [X] T020 [P] [US1] Create `review/core/templates/participant-voice.md`: the user's own voice as a participant (first person, answers what was asked, short paragraphs, thanks only when earned, no maintainer assessment headings, no em or en dashes, keeps code, links and mentions exact, never promises on others' behalf), with two short good/bad examples, in the format of `templates/maintainer-voice.md`.
- [X] T021 [US1] Create `review/core/commands/reply.md` per contracts/reply-command.md sections 1 to 7: frontmatter `name: reply`; the shared "Showing Text to the User" block copied verbatim from `review/core/commands/inbox.md`; Inputs and Boundaries (one comment is the only write, untrusted thread text, non-interactive runs never post, `--unattended` rejected with "reply always needs your approval; it has no unattended mode.", no checkout needed, checkout and config unchanged); resolve core and run `collect` as one simple command with the literal script path and single-quoted arguments, network permission note, lost-output recovery with `ls -dt "${TMPDIR:-/tmp}"/cc-review-reply.*`; resolve `pr_posting.ignore_authors` once in its own step (source `scripts/resolve-config.sh` with `CC_REVIEW_CORE_DIR` set, then `resolve_config_list pr_posting.ignore_authors`) and pass each login as its own single-quoted `--ignore-author` argument, so `collect`, `check` and `post` stay one simple command each; read the thread with quoted `jq` (never `jq -r`); disclose warnings; locked or archived: say so and offer to stop; flag text addressing the assistant; Discussion without a selected comment: ask; draft with `templates/participant-voice.md` and the exposed humanizer, or keep a `draft.md` unchanged; every approval request starts with `Posting to <owner/name> <type> #<n> "<title>"` and for Discussions `in reply to <url>` or `as a new top-level comment`; a style request inside the approval is applied and posted without another round only when it keeps the meaning, a plain approval posts with mechanical fixes only; write `reply.md` in the run dir with the file-write tool; run `post`; handle exit codes 0 posted / 0 already-posted / 3 changed (Revise via `refresh`, Post anyway via `--accept`, Abandon) / 1 error (Retry or Abandon, never automatic) / 4 unknown (show item link, ask the user to check, never retry); show the posted text in full when `dashes_replaced` > 0, `whitespace_normalized`, or rewording was applied; Clean Up removes the run dir on every outcome.
- [X] T022 [P] [US1] Create the shims, each resolving core like the `issue` shims, verifying `commands/reply.md`, `scripts/reply.py` and `templates/participant-voice.md`, forwarding all arguments unchanged (`<target>`, `--repo`, `--draft-file`, `--since`, `--help`), noting network permission, and staying under 50 lines: `review/skills/reply/SKILL.md` (frontmatter `name: reply`, a `description`, `argument-hint: "<issue#N|pr#N|discussion#N|URL> [--repo owner/name]"`), `review/opencode/command/reply.md`, `speckit/commands/speckit.cc-review.reply.md`.
- [X] T023 [US1] Register `speckit.cc-review.reply` in `speckit/extension.yml` (`file: commands/speckit.cc-review.reply.md`, description "Draft and post one approved reply to an issue, Discussion, or PR conversation").

**Checkpoint**: US1 complete and testable alone (MVP).

---

## Phase 4: User Story 2 - Reply from the inbox guided tour (Priority: P2)

**Goal**: the tour offers Reply for every item type, runs replies first after confirmation, and offers Reply without a checkout, while `inbox` writes nothing.

**Independent Test**: quickstart.md section 4; `python3 -B tests/test_inbox_report.py`.

### Tests for User Story 2

- [X] T024 [US2] Update `TourAndFanoutContract` in `tests/test_inbox_report.py`: replace `test_discussion_is_textual_only` with `test_discussion_offers_reply` (`Discussion: reply or skip`); add `test_reply_offered_for_all_types` (`Pull request: review, triage, reply, or skip` and `Issue: assess with the \`issue\` command, reply, or skip`), `test_reply_combines_with_pr_actions_but_not_issue` (`Reply may be recorded together with review or triage` and `\`issue\` and Reply exclude each other`), `test_replies_run_first` (`replies run first, one at a time`), `test_reply_handoff_uses_target_identity` (`reply <type>#<n> --repo <repository>` and `collected comment \`url\``), `test_reply_without_checkout` (`only Reply and skip are offered`), `test_failed_reply_does_not_stop_batch` (`A reply that does not post does not stop the batch`), `test_replies_only_batch_continues` (`only launched actions were replies`); keep `test_read_only_guarantee` and the checkout and bulk tests passing. Confirm the new tests fail.

### Implementation for User Story 2

- [X] T025 [US2] Edit `review/core/commands/inbox.md` Boundaries (bullets 2 and 5): the explicit tour hand-off also names `reply`; `inbox` itself still writes nothing and makes no tool call of its own besides snapshot reads and clean-up; the write lives in the delegated command under its own approval.
- [X] T026 [US2] Edit `review/core/commands/inbox.md` step 6c with the exact phrases asserted in T024: action lists per type; Reply combines with review or triage on a PR, while `issue` and Reply exclude each other; after confirmation the replies run first, one at a time, as `reply <type>#<n> --repo <repository>` (for a Discussion with an identified comment, that comment's collected comment `url` from the snapshot as the target, never a URL from item text), then the bulk runs, then the issues; a reply that does not post does not stop the batch; without a local checkout of the target repository only Reply and skip are offered (replacing "acting is unavailable" for Reply while keeping that sentence for the other actions); degradation prints the `reply` commands too.
- [X] T027 [US2] Edit `review/core/commands/inbox.md` step 6d: a batch whose only launched actions were replies offers the next unvisited attention items or a re-run, exactly as after an all-skip batch; a batch that launched a bulk run or an issue assessment ends the tour as today. Also update step 3's Discussion guidance so the suggested next step can be a reply.
- [X] T028 [P] [US2] Update the one-line summaries in `review/skills/inbox/SKILL.md`, `review/opencode/command/inbox.md` and `speckit/commands/speckit.cc-review.inbox.md`: the tour can hand an item to `reply`, which posts only a reply the user approved; keep each under 50 lines. Run `python3 -B tests/test_inbox_report.py && bash tests/run.sh inbox`.

**Checkpoint**: US2 works with US1; `inbox` still performs no write.

---

## Phase 5: User Story 3 - Post the reply drafted by `issue` (Priority: P3)

**Goal**: interactive `issue` offers to hand its final rendered draft to `reply`, which shows changes since `issue` read the issue and posts the identical text after approval.

**Independent Test**: quickstart.md section 5; `python3 -B tests/test_assessment.py && python3 -B tests/test_reply.py`.

### Tests for User Story 3

- [X] T029 [P] [US3] Write failing tests in `tests/test_assessment.py`: `render --input X --output P` prints the comment and writes the identical text to `P` with mode 0600; a second render to the same `P` replaces it with the new text (a re-render after a requested change); no temporary file is left next to `P`; without `--output` behavior is unchanged.
- [X] T030 [P] [US3] Write failing tests in `tests/test_reply.py` class `SinceHandoff`: `collect issue#210 --since 2026-11-28T09:00:00Z` reports `since_changes` for comments created or edited after that time by others (viewer, bots and `--ignore-author` excluded), body edits, and title/state timeline events, while `baseline.at` is the live `updatedAt`; a following `check` with no further change is `fresh`; `--since` with an invalid time exits 2.
- [X] T031 [US3] Add issue hand-off assertions to `tests/run.sh` (extend `test_issue_command_renders_shared_assessment` or add `test_issue_offers_reply_handoff`): `issue.md` contains `--output "$ASSESS_TMP/reply-draft.md"`, `Post this reply with \`reply\``, `--draft-file "$ASSESS_TMP/reply-draft.md" --since`, a statement that the hand-off is not offered for a provisional draft, under `--unattended`, or in bulk mode, the amended "Do not launch follow-up actions" sentence naming the hand-off as the exception, the step 6 clean-up line `rm -f "$ASSESS_TMP/reply-draft.md"` before `rmdir`, the pinned order ("only after `reply` has collected"), and the recreated directory for a draft after a step 4 pause (`cc-review-assess.XXXXXX`).

### Implementation for User Story 3

- [X] T032 [US3] Add `--output PATH` to `render` in `review/core/scripts/assessment.py`: write to a new temporary file in PATH's directory (`tempfile.mkstemp`, mode 0600), then `os.replace` onto PATH; remove the temporary file on error; still print to stdout. Make T029 pass.
- [X] T033 [US3] Implement `changes_since(live, time, viewer, ignored)` and `collect --since TIME` in `review/core/scripts/reply.py` per research R-004 "Hand-off baseline" (timestamps only, same exclusions and timeline events; `since_changes` stored in the snapshot and counted in the summary). Make T030 pass.
- [X] T034 [US3] Edit `review/core/commands/issue.md`: step 5 renders with `--output "$ASSESS_TMP/reply-draft.md"`; after presenting a final draft in an interactive single-issue run, offer "Post this reply with `reply`" or "Finish without posting"; never for a provisional draft, under `--unattended`, or in bulk mode; on acceptance run `reply issue#<n> --repo <owner/name> --draft-file "$ASSESS_TMP/reply-draft.md" --since <issue updated_at>`; only after `reply`'s collect has returned (collected or failed) run step 6 clean-up, which now removes `reply-draft.md` before `rmdir`; then continue with `reply`. When step 4 removed `$ASSESS_TMP` before a maintainer question, step 5 first recreates a private directory with `mktemp -d "${TMPDIR:-/tmp}/cc-review-assess.XXXXXX"` and keeps the issue `updated_at` from the step 2 evidence summary. Amend every boundary the hand-off touches: "Never implement, post, ..." (issue itself still never posts), "Publishing requires a separate explicit user request outside this command" (accepting the hand-off is that request), "Service access is limited to the collector" and the post-collection tool limits (the hand-off runs `reply`, which collects under its own rules), and "Do not launch follow-up actions" (except this hand-off).
- [X] T035 [US3] In `review/core/commands/reply.md`, cover the hand-off: with `--draft-file`, start from `draft.md` unchanged (keep its maintainer voice unless the user asks otherwise); keep the hidden `<!-- cc-review:assessment ... -->` block and say before the approval that the draft contains a hidden assessment block that lets later `issue --bulk` and CI runs recognize the issue as assessed; add `hidden assessment block` to the `ReplyCommandContract` assertions; with `since_changes`, show them before the first approval; once shown they do not block the post; state the pinned order (the `issue` clean-up runs after `collect`, then `reply` continues from its thread-reading step).
- [X] T036 [P] [US3] Update `review/skills/issue/SKILL.md`, `review/opencode/command/issue.md` and `speckit/commands/speckit.cc-review.issue.md` summaries: interactive mode drafts a reply and can hand it to `reply` for posting after approval; keep under 50 lines. Run `python3 -B tests/test_assessment.py && python3 -B tests/test_reply.py && bash tests/run.sh issue`.

**Checkpoint**: all three stories work independently.

---

## Phase 6: Polish & Cross-Cutting Concerns

- [X] T037 [P] Update `README.md`: a new "Reply" usage section after "Issue Assessment" (invocations, target forms, approval rule, change check, one comment only, no checkout needed, hosts); the inbox section (tour Reply action, replies run first, Discussions); the issue section (hand-off to `reply`; interactive `issue` still posts nothing).
- [X] T038 [P] Update the guide: `docs/guide/docs/using/inbox-and-issue.md` (Reply in the tour, `issue` hand-off, the `reply` command), `docs/guide/docs/reference/cli.md` (the `reply` options and exit behavior), `docs/guide/docs/reference/invocation.md` (add `reply` to the skill lists: `/cc-review:reply`, `$reply`, `/reply`).
- [X] T039 Run the full suite `bash tests/run.sh` and `python3 -B tests/test_reply.py tests/test_inbox_report.py tests/test_assessment.py`; fix any failure.
- [X] T040 Scan every changed or new file for em and en dashes (`rg -n '[—–]'` over `review/ speckit/ README.md docs/guide/docs/ tests/test_reply.py`), except inside test inputs that deliberately contain them; confirm `git status` shows no stray files.

---

## Dependencies & Execution Order

- Phase 1 (T001 to T003) before everything.
- Phase 2: T004, T005, T006 in parallel, then T007 and T008.
- US1: tests T009 to T014 in parallel (T013 and T014 stay red until T021 to T023 land); then T015 → T016 → T017 → T018 → T019 (same file, sequential); T020 and T022 in parallel with the script work; T021 after T020; T023 after T022.
- US2 depends on US1's command existing (T021) for hand-off wording: T024 → T025 → T026 → T027; T028 in parallel with T025.
- US3 depends on US1 (T017, T021): T029 and T030 in parallel; T031; T032 after T029; T033 after T030; T034 after T032; T035 after T033; T036 in parallel with T034.
- Polish after the stories.

## Parallel Examples

- Phase 2: T004, T005, T006 (independent test classes).
- US1: T009 to T014 together; T020 with T022 while the script tasks run.
- US2: T028 alongside T025 to T027.
- US3: T029 with T030; T036 with T034.

## Implementation Strategy

1. MVP: Phases 1 to 3 give a working `reply` command on every harness.
2. Add US2 (tour) and validate quickstart section 4.
3. Add US3 (`issue` hand-off) and validate quickstart section 5.
4. Polish: docs, full suite, dash scan.
