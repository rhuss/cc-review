---
description: "Task list for posted marker modes"
---

# Tasks: Posted Marker Modes

**Input**: Design documents from `specs/018-posted-marker-modes/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/posting-mode.md, contracts/local-record.md, contracts/posted-text.md, quickstart.md

**Tests**: Included. The project ships `unittest` suites and `tests/run.sh` contract tests with every change, and the plan's Testing Strategy lists them. Write each test task before its implementation task and see it fail first.

**Organization**: The resolver and the local record are foundational. Stories follow the spec, with US2 before US1 because US1 depends on the mode (spec, US2 "Why this priority"). US3 is split: its issue part ships in delivery phase 1, its CI trims in delivery phase 3. See "Delivery Phases" at the end for the three pull requests.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story from spec.md (US1 to US6)
- Paths are relative to the repository root; `core/` means `review/core/`

## Global Constraints

Every task inherits these values (from spec.md, research.md and the contracts):

- Python 3.9+, standard library only; `yq`, `jq` and `gh` are the only external tools; no new dependency.
- Mode values are exactly `marker-free` and `markers`; flags are exactly `--markers` and `--no-markers`; settings are read only from `~/.cc-review/config.yml` (`posting.mode`, `posting.repositories`).
- Precedence: flag, then per-repository, then global, then default `marker-free`; CI (`GITHUB_ACTIONS=true`) is always `markers`.
- Local record: `${XDG_STATE_HOME:-~/.local/state}/cc-review/records/<host>/<owner>/<name>/<login>.json`, file 0600, directories 0700, never pruned.
- Duplicate check: attempt written before posting; text match only against the user's comments with `createdAt >= started_at - 120 s`; unsettled means ask (interactive) or skip and report (unattended).
- Busy lease: 30 minutes. Assessment marker only for `viewerPermission` TRIAGE, WRITE, MAINTAIN or ADMIN (null or READ: none).
- Header strings, error messages and posted layouts: verbatim from contracts/posting-mode.md and contracts/posted-text.md.
- Harness shims stay under 50 lines and add no logic; posted text is the approved text byte for byte after `reply.py prepare_body`.

## Interfaces

Names that several tasks share. A task that defines one must use exactly this signature; a task that uses one must not rename it.

| Name | Defined in | Used by |
|---|---|---|
| `posting_mode.resolve(repository, command, flag=None, config=None) -> dict` with keys `mode`, `source`, `repository`, `command`, `still_posts`, `warnings`, `header`; `flag` is `"markers"`, `"marker-free"` or `None` | T003 | T014 to T019, T034, T045 |
| `posting_mode.recorded(mode, repository, command) -> dict` (same keys, `source: "recorded"`) | T003 | T015, T019 |
| `posting_mode.PostingModeError` (attribute `exit_code`: 1 or 2); `posting_mode.STILL_POSTS` | T003 | T064, T077 |
| CLI `posting_mode.py resolve --repo --command [--markers\|--no-markers] [--config PATH]` and `recorded --mode --repo --command` | T003 | command files |
| `local_record.open_record(host, repository, user) -> Record`; `Record.warning` | T005 | T031, T032, T034, T058, T061, T069 to T075 |
| `local_record.normalize(body) -> str`; `local_record.CLOCK_ALLOWANCE = 120` (seconds) | T006 | T031, T032, T034 |
| `Record.begin(item, surface, body, *, target=None, command, run_id, mode) -> Attempt`; `finish(attempt, *, post_id, url, posted_at=None) -> Post`; `open_attempts(item=None, surface=None)`; `settle(attempt, comments) -> Post \| None`; `settle_by_user(attempt, *, post_id=None, url=None) -> Post`; `retry(attempt) -> Attempt`; `posted(item, surface, body) -> Post \| None` | T006 | T031, T032, T034, T061, T072 |
| `Record.put_assessment(number, assessment, *, label, fingerprint, comment_url, command, run_id, mode)`; `Record.assessment(number)` | T007 | T031, T032, T034 |
| `Record.put_review(pr, review)`, `Record.latest_review(pr)` | T056 | T058 to T063 |
| `Record.thread_state(pr)`, `put_thread(pr, root_id, *, handled_at, action, reply_ids, resolved)`, `summary(pr)`, `put_summary(pr, *, summary_key, comment_id, posted_at)` | T069 | T070 to T075 |
| `assessment.render(body, assessment, labels, mode, assessment_marker=False) -> str`; CLI `render --input F --mode marker-free\|markers [--assessment-marker yes\|no] [--config CI_YML] [--output P]` | T028, T041 | T029, T032, T034, T043 to T045 |
| `issue_bulk.py validate` output key `posting_flag`; `issue_bulk.py start --posting-mode marker-free\|markers`; run option `posting_mode`; run state `viewer_permission` | T012, T032, T044 | T015, T033 |
| `issue_bulk.py post ... [--earlier-attempt posted\|retry]` and status `unsettled` | T032 | T033 |
| `reply.py collect --assessment-file PATH`; `reply.py post ... [--earlier-attempt posted\|retry]` and status `unsettled` | T031 | T029, T030 |
| `ci.py prepare\|finish --mode marker-free\|markers` | T034 | T035, T045 |
| `assess_issue.py` snapshot field `viewer_permission` (string or `null`) | T042 | T043 |
| Surfaces: `issue-comment`, `pr-comment`, `discussion-comment`, `review`, `thread-reply` | T006 | all record callers |

## Phase 1: Setup

- [X] T001 Run `bash tests/run.sh` and record the baseline result (all suites pass, or the list of already failing tests) before any change; no file change

---

## Phase 2: Foundational (resolver and local record)

**Purpose**: The mode resolver and the local record store that every posting path uses (FR-002 to FR-005, FR-008, FR-009, FR-009a, FR-010, FR-010a). No command uses them yet.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T002 [P] Write `tests/test_posting_mode.py` (`unittest`, temp `HOME`, `GITHUB_ACTIONS` removed from the environment unless a test sets it) against contracts/posting-mode.md: default `marker-free` with source `default`; `posting.mode` global; `posting.repositories` override matched case-insensitively (`RHUSS/CC-Review` matches `rhuss/cc-review`); flag beats repository beats global; `--markers` with `--no-markers` is an error; unknown value in `posting.mode`, in a repository entry and a repository key that is not `owner/name` each exit 2 with the exact contract messages and print nothing on standard output; YAML `off`, `yes` and `true` are unknown values; a `posting` key in `<cwd git toplevel>/.cc-review/config.yml` is ignored and produces the warning `Warning: posting settings in <path> are ignored; set them in ~/.cc-review/config.yml.`; a `posting` key in the file given with `--config PATH` produces the same warning for that path and is ignored; `GITHUB_ACTIONS=true` gives `mode: markers`, `source: ci` regardless of settings and flags; every `header` string of the contract table, including the `still_posts` continuation for `--command review` and the `recorded` subcommand; the CLI prints exactly one JSON line with keys `mode`, `source`, `repository`, `command`, `still_posts`, `warnings`, `header`; robustness: an empty `~/.cc-review/config.yml`, `posting:` with no value and `repositories:` with no value resolve as unset; a repository key with dots (`socketio/socket.io`) matches; invalid YAML in the user config exits 1 with `Error: cannot read ~/.cc-review/config.yml: ...`; with the user config present and `yq` missing from `PATH` it exits 1 with the same prefix; with no user config it succeeds with `yq` missing from `PATH`; with a `gh` stub on `PATH` that fails and records its calls, the resolver never calls it (no network); `resolve()` raises `PostingModeError` with `exit_code` 1 or 2 matching the CLI
- [X] T003 Create `core/scripts/posting_mode.py` (Python 3.9+, stdlib only, `yq -o=json` via `subprocess` like `ci.py load_config`, called only when a file to read exists) with `PostingModeError` (attribute `exit_code`), `resolve(repository, command, flag=None, config=None)` where `flag` is `"markers"`, `"marker-free"` or `None`, `recorded(mode, repository, command)`, the `STILL_POSTS` table for phase 1 from contracts/posting-mode.md ("`still_posts` by phase", column "After phase 1"), and a CLI with subcommands `resolve --repo --command [--markers|--no-markers] [--config PATH]` and `recorded --mode --repo --command`; valid values are exactly `marker-free` and `markers`; valid commands are `review`, `triage`, `bulk`, `issue`, `issue-bulk`, `unattended-issue`, `reply`; read settings only from `~/.cc-review/config.yml`; report a `posting` key in the project config of the current git toplevel or in the `--config` file in `warnings`; treat empty and null values as unset; exit codes 0, 1 (unreadable user config) and 2 (usage or unknown value); make T002 pass
- [X] T004 [P] Write `tests/test_local_record.py` (`unittest`, `XDG_STATE_HOME` and `CC_REVIEW_RECORD_FILE` in a temp directory) against contracts/local-record.md and data-model.md: path `records/<host>/<owner>/<name>/<login>.json` with lowercased owner and name, directories 0700 and file 0600; a missing file opens empty with no warning; invalid JSON, wrong `schema_version` and an identity mismatch ("Identity (`host`, `repository`, `user`) must equal the running identity") each open empty with `warning == "Local record for <owner>/<name> is unreadable; continuing without it."`, and the next write moves the old file to `<file>.damaged-<UTC timestamp>`; unknown top-level keys survive a rewrite; two logins write separate files; `begin` writes an attempt with `body_sha256` of the normalized body (CRLF to LF, leading blank lines and trailing whitespace stripped) and `started_at` before returning; `finish` turns it into a post with `settled_by: response`; `settle` matches only comments with `author == user`, `createdAt >= started_at - 120 s` and the same normalized hash (a matching comment 60 seconds before `started_at` settles, one 121 seconds before does not; an edited body does not settle; another author's identical comment does not settle), records `settled_by: text-match`, and returns `None` when nothing matches; `settle_by_user` records `settled_by: user`; `retry` keeps the `attempt_id` and sets a new `started_at`; concurrency: two processes (`multiprocessing`) that each write 50 different attempts to the same record end with all 100 attempts present and a file that parses; `posted(item, surface, body)` finds a recorded post with the same hash; `begin` reports busy when another run opened an attempt for the same item, surface and body hash less than 30 minutes ago; `put_assessment` and `assessment(number)` round-trip all fields of data-model "Assessment"; `show` CLI prints the record as one JSON line
- [X] T005 Create `core/scripts/local_record.py` with `open_record(host, repository, user)`, the `Record` class and its file handling: path from `${XDG_STATE_HOME:-~/.local/state}` or `CC_REVIEW_RECORD_FILE`, `fcntl.flock` on `<file>.lock` held only for one read-modify-write, mkstemp in the same directory, fsync, `os.replace`, fsync of the directory (same pattern as `core/scripts/run_state.py` `atomic_write`), schema `{schema_version: 1, host, repository, user, attempts, posts, assessments}` preserving unknown keys, damaged-file handling as in T004
- [X] T006 In `core/scripts/local_record.py`, add `normalize(body)`, `CLOCK_ALLOWANCE = 120`, `Record.begin`, `Record.finish`, `Record.open_attempts`, `Record.settle(attempt, comments)` (comments `[{id, url, author, createdAt, body}]`, no network, match window `createdAt >= started_at - CLOCK_ALLOWANCE`), `Record.settle_by_user`, `Record.retry`, `Record.posted` and the 30-minute busy rule, with the Attempt and Post fields of data-model.md (`attempt_id` = `<command>:<run id>:<item>:<surface>[:<target>]`; `surface` one of `issue-comment`, `pr-comment`, `discussion-comment`, `review`, `thread-reply`; `settled_by` one of `response`, `text-match`, `user`)
- [X] T007 In `core/scripts/local_record.py`, add `Record.put_assessment(number, assessment, *, label, fingerprint, comment_url, command, run_id, mode)` and `Record.assessment(number)`, and the CLI subcommand `show --repo --user [--host]` (one JSON line; exit codes 0, 1, 2, 4 as in the contract); make T004 pass
- [X] T008 Wire `tests/test_posting_mode.py` and `tests/test_local_record.py` into `tests/run.sh` as `test_posting_mode` and `test_local_record` (same pattern as `test_reply`) and register both in `main()`

**Checkpoint**: `python3 -B tests/test_posting_mode.py` and `python3 -B tests/test_local_record.py` pass; nothing posts differently yet.

---

## Phase 3: User Story 2 - See and choose the posting mode (Priority: P1)

**Goal**: One setting, a per-repository override and a per-run flag decide the mode; every posting command prints it on its first line; `init` asks for it (FR-004 to FR-007, FR-025).

**Independent Test**: With no configuration, run a posting command and read its first line; set the global value, a repository override and a flag in turn; run `init` and see the question (quickstart.md sections 2 and 7).

### Tests for User Story 2

- [X] T009 [P] [US2] In `tests/run.sh`, add `test_command_files_posting_header`: for each of `core/commands/review.md`, `triage.md`, `bulk.md`, `issue.md`, `issue-bulk.md`, `reply.md` and `unattended.md`, assert the file runs `posting_mode.py` (`resolve` or `recorded`) and contains the rule that its `header` is printed verbatim as the first line of output, before any other text, warning or question, and that a non-zero resolver exit stops the run before anything is posted; assert that no file under `review/config/profiles/` contains a `posting` key; add `test_shims_pass_marker_flags`: every shim for issue, reply, review and triage in `review/skills/*/SKILL.md`, `review/opencode/command/*.md` and `speckit/commands/speckit.cc-review.*.md` names `` `--markers` `` and `` `--no-markers` `` and stays under 50 lines; add `test_init_asks_posting_mode`: `core/commands/init.md` contains the question "How should cc-review post on GitHub from your machine?", both option texts from contracts/posting-mode.md "Setup question", writes `posting.mode` to `~/.cc-review/config.yml`, and never writes `posting` into `.cc-review/config.yml`
- [X] T010 [P] [US2] In `tests/test_issue_bulk.py`, add validation tests: `--markers` and `--no-markers` parse as boolean flags; both together raise `UsageError("use either --markers or --no-markers, not both.")`; either one with `--resume` raises `UsageError("a resumed run keeps its recorded posting mode; remove --markers.")` (or `--no-markers`); the error for an unknown option lists `--markers` and `--no-markers` among the allowed flags
- [X] T011 [P] [US2] In `tests/test_reply.py` and `tests/test_issue_assessment.py`, add argument tests: `reply.py parse_args` and `assess_issue.py` accept `--markers` and `--no-markers` (ignored by the scripts; the command resolves the mode) and reject both together

### Implementation for User Story 2

- [X] T012 [P] [US2] In `core/scripts/issue_bulk.py` `parse_raw` and `validate`, accept `--markers`/`--no-markers` as boolean flags, apply the T010 errors, and return the flag as `posting_flag` (`"markers"`, `"marker-free"` or `None`) in the `validate` output so `issue-bulk.md` can pass it to the resolver; `mode` keeps its meaning (start or resume); `issue_bulk.py` itself never resolves the mode
- [X] T013 [P] [US2] In `core/scripts/reply.py` `parse_args` and `core/scripts/assess_issue.py` argparse, accept `--markers` and `--no-markers` as mutually exclusive flags that the scripts ignore; make T011 pass
- [X] T014 [US2] In `core/commands/issue.md`, add a "Posting mode" step right after the argument checks of the single-issue path: take the target repository from the issue URL, else from `--repo`, else from `gh repo view --json nameWithOwner -q .nameWithOwner` (read-only); run `python3 -B '<core>/scripts/posting_mode.py' resolve --repo <target owner/name> --command issue` with the user's `--markers`/`--no-markers`, print `header` verbatim as the first line of output, print each `warnings` entry next, and stop with the error on a non-zero exit before the collector runs; keep the dispatch to `issue-bulk.md` and `unattended.md` before this step so those files print their own header
- [X] T015 [P] [US2] In `core/commands/issue-bulk.md`, add the same step after `issue_bulk.py validate` and the repository lookup that precedes `start` (which takes `--repo` as a required argument), with `--command issue-bulk` and the `posting_flag` from the `validate` output as `--markers`/`--no-markers`; pass the resolved `mode` to `issue_bulk.py start --posting-mode <mode>` (T032); on resume, print the header from `posting_mode.py recorded --mode <options.posting_mode> --repo <repo> --command issue-bulk` instead
- [X] T016 [P] [US2] In `core/commands/reply.md`, add `--markers`/`--no-markers` to the argument table (`reply <target> ... [--markers|--no-markers]`) and the same step with `--command reply` after the argument checks and before `collect`
- [X] T017 [P] [US2] In `core/commands/unattended.md`, add the step with `--command unattended-issue` at the start of the single-issue path (around lines 27 to 54); the review and triage paths hand over to `bulk.md`, which prints its own header
- [X] T018 [P] [US2] In `core/commands/review.md` and `core/commands/triage.md`, add the step with `--command review` or `--command triage` after the argument checks (review.md lines 39 to 51, triage.md lines 45 to 51), using the PR's repository as the command already determines it (`--repo`, the PR URL, or the current checkout's GitHub repository) and passing the command's `--config` value as `--config PATH` when one was given; accept and pass `--markers`/`--no-markers`, and change nothing else; in marker-free mode the header names the markers the command still posts (FR-025)
- [X] T019 [P] [US2] In `core/commands/bulk.md`, add `--markers`/`--no-markers` rows to the argument table (lines 100 to 117) and to `RECORDED_OPTIONS`, run the step with `--command bulk` (and `--config PATH` when given) for a new run, and print the `recorded` header on resume
- [X] T020 [P] [US2] In the shims `review/skills/{issue,reply,review,triage}/SKILL.md`, `review/opencode/command/{issue,reply,review,triage}.md` and `speckit/commands/speckit.cc-review.{issue,reply,review,triage}.md`, add `--markers` and `--no-markers` to `argument-hint` and to the list of forwarded arguments; keep each under 50 lines
- [X] T021 [US2] In `core/commands/init.md`, add a "Posting mode" section after the existing sections and to `--interactive`: one single-select question with the text and options of contracts/posting-mode.md "Setup question" (the explanations in the option descriptions, the current value of `posting.mode` in `~/.cc-review/config.yml` preselected, default marker-free); write the answer with `yq -i '.posting.mode = "<value>"'` to `~/.cc-review/config.yml`, creating the file with mode 0600 and `~/.cc-review` with 0700 when missing and keeping all other keys; never write `posting` into the project file
- [X] T022 [P] [US2] In `review/config/config-template.yml`, add a commented `posting` block (mode, repositories example) with the note that these keys are read only from `~/.cc-review/config.yml`
- [X] T023 [US2] In `README.md` "Configuration", add a "Posting mode" subsection: the two modes in one sentence each, `posting.mode`, `posting.repositories`, `--markers`/`--no-markers`, the precedence flag > repository > global > default, CI always markers, the first line every run prints, and that posting keys are read only from `~/.cc-review/config.yml`; make T009 pass

**Checkpoint**: every posting command prints its mode first; posted content is unchanged so far.

---

## Phase 4: User Story 1 - Plain issue replies on projects I don't maintain (Priority: P1) 🎯 MVP

**Goal**: In marker-free mode, `issue` (through `reply`), `issue --bulk` and `issue --unattended` post only the approved reply; the assessment and every post go to the local record; later runs skip assessed issues and never post twice (FR-008 to FR-013, FR-016, FR-018a).

**Independent Test**: quickstart.md sections 3 and 5: the posted comment equals the approved reply, `issue --bulk` skips the issue from the local record, and a resumed run does not post again.

### Tests for User Story 1

- [X] T024 [P] [US1] In `tests/test_assessment.py`, add tests for `render(body, assessment, labels, mode="marker-free")`: the output is exactly `_safe(body.strip()) + "\n"`; it contains no `<details>` and no `<!--`; the CLI `render --input F --mode marker-free --output P` writes the same text with mode 0600; remove the `RUN_MARKER` tests (lines 72 to 81)
- [X] T025 [P] [US1] In `tests/test_issue_bulk.py`, extend the fixture comments and the `gh_comment` helper (around line 1113) with `createdAt` and `databaseId`; replace the run-marker tests (rendered text ends with `issue-bulk run=` at 879 to 880, crash recovery at 1342, `without_own_comment` at 1627 to 1654, resume at 2214) with local-record tests: no `issue-bulk run=` and no `<!-- cc-review:assessment` in a marker-free `rendered.md`; interruption before the POST posts once; interruption after the POST and before recording is settled by the text match (`settled_by: text-match`) with no second POST; interruption after recording returns the recorded result; a matching own comment created more than 120 seconds before `started_at` is not taken as the run's post; an open attempt with no matching comment makes `post` return status `unsettled` without a POST and without changing the item's phase, `post --earlier-attempt posted` records `settled_by: user` and marks the comment posted without a POST, and `post --earlier-attempt retry` posts once with a new `started_at`; the run's own comment (by recorded `databaseId`) does not stop a fix; `classify` skips an issue with a local assessment as `already_assessed` and `SKIP_DETAILS` says it was assessed on this machine; `start --posting-mode markers` stores `posting_mode` in `options` and resume reuses it; `start` without `--posting-mode` is a usage error; call count: posting one item makes the same GitHub calls as before the change (one recheck query, one comment POST, the label calls), no extra request
- [X] T026 [P] [US1] In `tests/test_reply.py`, add tests with `CC_REVIEW_RECORD_FILE`: a successful `post` writes an attempt before the mutation and a post after it; `collect --assessment-file F` copies the file into the run directory with mode 0600 and `post` stores it with `put_assessment` and the comment URL; a recorded post with the same body hash on the same item returns `already-posted` without a mutation; an open attempt in the record from an earlier run directory is settled by the text match since `started_at` (with the 120-second allowance); an open attempt with no match makes `post` return status `unsettled` (exit 4) without a mutation, `post --earlier-attempt posted` records `settled_by: user` and returns `already-posted`, and `post --earlier-attempt retry` posts once; the record surface is `issue-comment` for an issue, `pr-comment` for a pull request conversation and `discussion-comment` for a Discussion; an unreadable record adds its warning to the JSON line and posting continues; call count: a post makes no more GitHub requests than before (the duplicate search reuses the comments `find_duplicate` fetches); replace the reply.md phrase pin "hidden assessment block" (around line 1357) with the T030 wording
- [X] T027 [P] [US1] In `tests/test_ci.py`, add local-run tests (no `GITHUB_ACTIONS`): `prepare`/`finish` with `--mode marker-free` post the reply only plus the label; no comment starting `### cc-review CI` is created or patched; no `cc-review:ci-result` text is posted; the post and the assessment (with its fingerprint) are in the local record; a second `prepare` with the same fingerprint skips the item from the local record; an open attempt with no matching comment makes `finish` skip the post and report `skipped: an earlier attempt may already have posted; check the issue` (no prompt, FR-010); an unreadable record is reported in the output and the run continues; with `--mode markers`, the comment ends with `<!-- cc-review:assessment -->` only when `repository.viewerPermission` is TRIAGE, WRITE, MAINTAIN or ADMIN, and has no marker line for READ or `null`; still no status comment and no result line in marker mode

### Implementation for User Story 1

- [X] T028 [US1] In `core/scripts/assessment.py`, change `render(body, assessment, labels, run_id=None)` to `render(body, assessment, labels, mode, assessment_marker=False)` and add `--mode marker-free|markers` (required) to the `render` CLI; marker-free returns `_safe(body.strip()) + "\n"`; remove `RUN_MARKER`, `RUN_ID` and the `run_id` argument; correct the module docstring (no "### Assessment" section, no hidden JSON); `validate` and `repair` stay unchanged; make T024 pass
- [X] T029 [US1] In `core/commands/issue.md` step 5 (lines 123 to 159), render with `--mode <resolved mode>`; keep `assessment.json` for the hand-off; call `reply` with `--draft-file '<ASSESS_TMP>/reply-draft.md' --assessment-file '<ASSESS_TMP>/assessment.json' --since <updated_at>` plus `--markers` or `--no-markers` matching the resolved mode; replace the stale sentence at line 138 ("the reply, then an "### Assessment" section") with the layouts of contracts/posted-text.md; replace line 157's "says that it carries the hidden assessment block" with the per-mode wording of T030
- [X] T030 [US1] In `core/commands/reply.md`, add `--assessment-file PATH` to the argument table (only together with `--draft-file`); in "A handed-over draft" (line 111), say that a draft with the last line `<!-- cc-review:assessment -->` gets, before approval, the sentence "The draft ends with one hidden line (<!-- cc-review:assessment -->) that lets later issue --bulk runs skip this issue." and a draft without it gets no mention of hidden content; at line 135, post `draft.md` unchanged as before; show the record warning from the post summary when present; when `post` returns `unsettled`, ask one single-select question whose text names the item link and the time of the earlier attempt ("An earlier attempt to post this reply on <link> at <time> may have gone through, but no matching comment was found. What should happen?") with the options "It is already there, do not post" (`--earlier-attempt posted`) and "Post it now" (`--earlier-attempt retry`), then run `post` again with the chosen option (FR-010)
- [X] T031 [US1] In `core/scripts/reply.py`, add `--assessment-file` to `collect` (copy with `write_private(..., replace=False)` to `assessment.json` in the run directory); in `_post`, open the local record for the repository and the viewer login, map the target type to the surface (`issue` to `issue-comment`, pull request to `pr-comment`, Discussion to `discussion-comment`), return `already-posted` when `Record.posted` finds the body, settle open attempts for the item and surface with the comments `find_duplicate` already fetches (add `createdAt` where missing), return status `unsettled` (exit 4, with the attempt's `started_at`) when an open attempt stays unsettled, accept `--earlier-attempt posted|retry` to call `settle_by_user` or `retry`, call `Record.begin` before `send` and `Record.finish` after it, and call `Record.put_assessment` with the comment URL when the run directory holds `assessment.json`; keep `attempt.json`, `posted.json` and the 90-second pending rule; make T026 pass
- [X] T032 [US1] In `core/scripts/issue_bulk.py`: add `createdAt` and `databaseId` to the comment fields of `ISSUE_FIELDS` and the recheck query; `cmd_start` takes a required `--posting-mode marker-free|markers` (resolved by `issue-bulk.md`, T015) and stores `options["posting_mode"]`; the render call (around line 558) passes `mode=options["posting_mode"]` and no run id; `cmd_post` opens the local record, calls `begin` before the POST and `finish` after it, stores the comment `databaseId` in `post`, and calls `put_assessment` after a successful post; `recheck_verdict` returns `posted` for a recorded post of the item or for an open attempt that `settle` confirms with the recheck comments, instead of searching for `RUN_MARKER`, and `unsettled` for an open attempt `settle` cannot confirm; `cmd_post` returns status `unsettled` for it without a POST and without changing the phase, and accepts `--earlier-attempt posted|retry` (`settle_by_user` and mark posted, or `retry` and post); `without_own_comment` drops the comment whose `databaseId` the item recorded; `classify(node, repository, ignore=None, record=None)` also returns `already_assessed` when `record.assessment(number)` exists, with a `SKIP_DETAILS` text naming the local record; remove every use of `assessment.RUN_MARKER`; make T025 pass
- [X] T033 [US1] In `core/commands/issue-bulk.md`, replace the marker wording at line 224 ("re-checks for no other cc-review assessment") and line 312 ("A comment that carries this run's marker counts as posted") with the local-record wording: a comment found through the local record, or the user's own comment with the same text created since the attempt started, counts as posted, so a reply is never published twice; show the record warning after the header when the record is unreadable; when `post` returns `unsettled`, ask the T030 question for that issue and run `post` again with `--earlier-attempt posted` or `--earlier-attempt retry`
- [X] T034 [US1] In `core/scripts/ci.py`, add `--mode` to `prepare` and `finish`; when `GITHUB_ACTIONS` is not `true`: skip every status comment read and write (`Coordinator.status`, `read_status` in `prepare`), skip `result_marker` on the assessment comment and its check, open the record for the repository and the `gh api user` login and report its warning in the output when unreadable; use `Record.assessment(number)` with the assess fingerprint for "already done" in `prepare`; in marker mode read `repository.viewerPermission` (at most one GraphQL request per run, only for local runs in marker mode) and set `assessment_marker` only for TRIAGE, WRITE, MAINTAIN or ADMIN; render the comment with `assessment.render(..., mode=<mode>, assessment_marker=...)`; settle an open attempt with the issue comments already read, and skip the post with the outcome `skipped: an earlier attempt may already have posted; check the issue` when it stays unsettled (never prompt); call `begin`/`finish`/`put_assessment` around the POST; apply the label as before; make T027 pass
- [X] T035 [US1] In `core/commands/unattended.md` single-issue path (lines 37 to 53), pass `--mode <resolved mode>` to `ci.py prepare` and `ci.py finish`, replace any text that promises a status comment for local runs, and report the `skipped: an earlier attempt ...` outcome and an unreadable-record warning in the run's result without asking
- [X] T036 [US1] In `README.md` ("Issue Assessment", "Reply" and the new "Posting mode" subsection), state the costs of marker-free mode from FR-016 (no recognition of earlier cc-review work across machines or after the record is gone, full re-reviews without a record once review is converted, duplicate protection through the local record and text matching with a remaining risk of a second post when a run on another machine meets an edited earlier post), the record location `~/.local/state/cc-review/records/<host>/<owner>/<name>/<login>.json`, that cc-review never deletes it, and what deleting it costs (FR-009a)

**Checkpoint**: US1 is fully testable on its own (quickstart.md sections 3, 5 and 6).

---

## Phase 5: User Story 3 - Marker mode posts only markers that something reads: issues (Priority: P2)

**Goal**: In marker mode the issue comment keeps a trimmed collapsed block and at most one bare marker line, posted only when a later run would count it; CI always uses marker mode and says so (FR-003, FR-017 to FR-019).

**Independent Test**: quickstart.md section 4: on a repository you own the comment has the trimmed block and `<!-- cc-review:assessment -->`; on a repository where you have read access only it has the block and no marker line.

### Tests for User Story 3

- [X] T037 [P] [US3] In `tests/test_assessment.py`, replace the three-layer pins (lines 59 to 70 and the JSON round trip at 83 to 89) with the exact marker-mode layout of contracts/posted-text.md: reply, blank line, `<details>`, summary line `<b>Assessment:</b> <verdict> · <kind>[ · <severity> impact]`, blank line, flattened summary, blank line, the `**Recommendation:**` line, blank line, `</details>`, and the last line `<!-- cc-review:assessment -->` only with `assessment_marker=True`; assert there is no table, no "Other ways to solve it", no "Evidence and limits", no JSON; keep the `<b>Assessment:</b>` title tests (96, 106, 124, 189) and change the split points (128, 134, 142) to `</details>`
- [X] T038 [P] [US3] In `tests/test_issue_assessment.py`, allow the extended `AssessIssue` query in the fake `gh` (lines 35 to 44) and assert that the snapshot carries `viewer_permission` from `repository.viewerPermission`, and `null` when the field is missing or null in the response
- [X] T039 [P] [US3] In `tests/test_issue_bulk.py`, add: `classify` counts the new bare `<!-- cc-review:assessment -->` line and the old JSON form from OWNER, MEMBER, COLLABORATOR or bot authors, and ignores both from other authors; in marker mode the rendered text ends with the marker line when the run's `viewerPermission` is TRIAGE, WRITE, MAINTAIN or ADMIN and has no marker line for READ or a missing (`null`) permission
- [X] T040 [P] [US3] In `tests/test_ci.py`, add CI tests with `GITHUB_ACTIONS=true`: a `--mode marker-free` argument is ignored; the step summary contains `Posting mode: markers (CI always posts markers).`; with a `posting` key in `.cc-review/ci.yml` it also contains `posting settings are ignored in CI.`; the assessment comment uses the marker-mode layout with the marker line and the unchanged result line; status updates, result dedup and fixed-thread handling behave as before (SC-007); update the pin at line 734

### Implementation for User Story 3

- [X] T041 [US3] In `core/scripts/assessment.py` `render`, implement marker mode per contracts/posted-text.md (keep `_safe`, `_flat` and the summary title; drop the table, alternatives, evidence block and JSON payload; append `HIDDEN_PREFIX.rstrip() + " -->"`, that is `<!-- cc-review:assessment -->`, only when `assessment_marker` is true); add `--assessment-marker yes|no` (default `no`) to the `render` CLI, accepted only with `--mode markers`; keep `HIDDEN_PREFIX` as the reader prefix; make T037 pass
- [X] T042 [US3] In `core/scripts/assess_issue.py`, add `viewerPermission` to the `repository` selection of the `AssessIssue` query (lines 25 to 38) and `viewer_permission` to the snapshot fields (lines 186 to 193); make T038 pass
- [X] T043 [US3] In `core/commands/issue.md` step 5, pass `--assessment-marker yes` only when the mode is `markers` and the snapshot's `viewer_permission` is `TRIAGE`, `WRITE`, `MAINTAIN` or `ADMIN`; pass `no` for `READ`, `null` or any other value, and omit the option in marker-free mode (research R5)
- [X] T044 [US3] In `core/scripts/issue_bulk.py`, store the `viewerPermission` that `cmd_start` already reads (around lines 388 and 396) in the run state as `viewer_permission` and pass `assessment_marker=True` to `render` only in marker mode with TRIAGE, WRITE, MAINTAIN or ADMIN (never for READ or `null`); `classify` keeps matching the prefix `<!-- cc-review:assessment`; make T039 pass
- [X] T045 [US3] In `core/scripts/ci.py`, under `GITHUB_ACTIONS=true` ignore `--mode`, render with `mode="markers", assessment_marker=True`, write the CI header to `GITHUB_STEP_SUMMARY`, and add `posting settings are ignored in CI.` when the loaded `ci.yml` has a `posting` key; make T040 pass
- [X] T046 [P] [US3] In `core/templates/issue-assessment.md` (line 5), `docs/CI.md` (around line 149), `docs/guide/docs/using/ci.md` (around line 151) and `docs/guide/docs/using/inbox-and-issue.md` (around line 109), replace the description of the hidden JSON layer and the stale `### Assessment` section with the per-mode layouts of contracts/posted-text.md

**Checkpoint**: issue comments in both modes match contracts/posted-text.md; CI is unchanged apart from the trimmed assessment.

---

## Phase 6: User Story 4 - Every marker is documented and decided (Priority: P2)

**Goal**: The constitution separates markers from disclosure, and `docs/markers.md` lists every marker with its confirmed decision (FR-021 to FR-023, SC-004).

**Independent Test**: the completeness test finds no marker string in `review/core` without an entry in `docs/markers.md`, and every entry has all fields.

### Tests for User Story 4

- [X] T047 [P] [US4] In `tests/run.sh`, add `test_markers_doc_complete`: extract every `<!-- cc-review` literal and every `cc-review-[a-z-]+:v1` and `cc-review:[a-z-]+:v1` name from `review/core/scripts` and `review/core/commands`, and assert each has a heading in `docs/markers.md`; assert each entry has the fields format, surface, reader, purpose, effect of removal, marker-free behavior, decision, phase and decision date; assert the "Not markers" section names `_Source:` lines, the attribution sentence and the `cc-review:*` labels

### Implementation for User Story 4

- [X] T048 [US4] Run `/speckit-constitution` to amend Principle I to version 1.0.1 (PATCH): markers are hidden or machine-only text that exists for cc-review's state; `_Source:` lines and the attribution sentence are disclosure and not markers; get the maintainer's explicit approval of the wording before writing `.specify/memory/constitution.md`, and set "Last Amended" to the approval date (FR-023)
- [X] T049 [US4] Create `docs/markers.md` with one entry per row of research.md R10 (14 markers) using the fields of data-model.md "Marker document entry" (name, literal format, surface, reader script and function, purpose, effect of removal, marker-free behavior, decision, phase, decision date 2026-12-16), each entry stating what is posted today and what changes in its phase, plus a "Not markers" section; link it from `README.md` "Configuration"; make T047 pass
- [X] T050 [P] [US4] In `CLAUDE.md` and `AGENTS.md`, add one line: a change that adds, alters or removes a marker updates `docs/markers.md` in the same change (US4 scenario 2)

**Checkpoint**: delivery phase 1 is complete (see Delivery Phases).

---

## Phase 7: User Story 5 - Marker-free reviews (Priority: P3)

**Goal**: Reviews post no hidden line in marker-free mode and one line in marker mode; follow-up reviews find the last reviewed range in the local record or in old or new markers (FR-010a, FR-012, FR-015, FR-017; US3 for the review line).

**Independent Test**: quickstart-style: post a marker-free review on a sandbox PR, push a commit, run a follow-up on the same machine; the review has no hidden line and the follow-up covers only the new commit; without a record the follow-up reviews everything and says why.

### Tests for User Story 5

- [X] T051 [P] [US5] In `tests/test_local_record.py`, add tests for `put_review(pr, ReviewRecord)`, `latest_review(pr)` (fields `review_id`, `run_id`, `root_run_id`, `parent_run_id`, `base_oid`, `head_oid`, `coverage_key`, `complete`, `submitted_at`, `mode`) and the CLI subcommands `begin`, `finish`, `settle`, `open-attempts`, `put-review` and `latest-review` with their exit codes
- [X] T052 [P] [US5] In `tests/test_review_draft.py`, add: marker mode renders exactly one line `<!-- cc-review:run-id:<run-id> base=<base-oid> cov=<coverage-key> parent=<parent-run-id|->[ incomplete] -->` as the last line of Review Details; marker-free renders no `<!--` line; `_Source:` footers and the attribution sentence are present in both modes; the lint (around lines 759 to 761) requires the line only in marker mode
- [X] T053 [P] [US5] In `tests/test_review_scope.py`, add: the new line parses into base, coverage key, parent and incomplete flag; the old `cc-review-scope:v1` plus `cc-review-incomplete:v1` form still parses; `root_run_id` is found by following `parent` through the user's earlier reviews or the local record, and a broken chain makes the baseline untrusted; a local `ReviewRecord` newer than the newest marker wins and vice versa (FR-010a); with neither, the plan is a full review with a reason
- [X] T054 [P] [US5] In `tests/test_pr_actions.py` and the `bulk-select.sh` tests in `tests/run.sh`, add: the new line (with and without ` incomplete`) is recognized like the old markers for "reviewed at head", "older head" and "latest attempt incomplete"; a marker-free review recorded in the local record counts as the user's cc-review review
- [X] T055 [P] [US5] In `tests/run.sh`, add `post-review.sh` tests: a retry after a timeout finds the post through the local record (`posted` or `settle`) and does not post again; the old exact run-id line check still returns FOUND for an existing marked review; continuation replies (review.md "Continuation") carry no `cc-review-continuation:v1` line and their retry dedup uses the local record

### Implementation for User Story 5

- [X] T056 [US5] In `core/scripts/local_record.py`, add the `reviews` section (`put_review`, `latest_review`) and the CLI subcommands of contracts/local-record.md "CLI"; make T051 pass
- [X] T057 [US5] In `core/scripts/review_draft.py`, render the one-line marker in marker mode and none in marker-free mode (around line 381), and make the lint (around lines 759 to 761) mode-aware; make T052 pass
- [X] T058 [US5] In `core/scripts/review_scope.py`, make `publication_marker` (lines 405 to 418) return the new line, make `parse_completion` (lines 58 to 91) accept the new line and the old form, derive `identity`, `head_oid` and `run_id` from the review, follow `parent` for the root, merge `latest_review` from the local record into `select_baseline` (lines 94 to 128) with "most recent wins", and write the completion with `put_review` after publishing; make T053 pass
- [X] T059 [P] [US5] In `core/scripts/pr_actions.py` (`_marker`, `_incomplete`, lines 99 to 156) and `core/scripts/bulk-select.sh` (lines 34 and 338 to 343), recognize the new line and the old markers, and treat reviews recorded in the local record as the user's cc-review reviews; make T054 pass
- [X] T060 [P] [US5] In `core/scripts/reviewer_activity.py` `owned_root` (lines 206 to 214), accept the new line in the parent review and, without any line, a parent review whose id the local record holds
- [X] T061 [US5] In `core/scripts/post-review.sh` (lines 139 to 178, 215 to 221, 332, 353), deduplicate through `local_record.py begin`/`finish`/`settle`, keep the old exact-line FOUND check for marked reviews, and stop refusing a payload without the run-id line in marker-free mode; make T055 pass
- [X] T062 [US5] In `core/commands/review.md`, pass the mode to `review_draft.py` and `post-review.sh`; remove the `cc-review-continuation:v1` lines from continuation replies and PR comments (lines 1717 to 1750) and use the local record for their retry dedup; state the reason when a follow-up reviews the whole PR because neither a record nor a marker exists (FR-015)
- [X] T063 [US5] In `core/scripts/bulk-apply.sh` (lines 125 to 191) and `core/commands/bulk.md` review steps, post reviews per mode, record the review id and completion in the local record, and keep `.actions.review_id` in the run state
- [X] T064 [US5] In `core/scripts/posting_mode.py`, move `STILL_POSTS` to the "After phase 2" column of contracts/posting-mode.md and update `tests/test_posting_mode.py`; update the review entries of `docs/markers.md` (rows 3 to 6 of R10) to their new state and the README costs paragraph (full re-review without a record)

**Checkpoint**: delivery phase 2 is complete.

---

## Phase 8: User Story 6 - Marker-free triage and bulk runs (Priority: P3)

**Goal**: Thread replies, deferred replies, reviewer replies and triage summaries carry no hidden line in either mode; ownership, "replied" and summaries come from the local record, with authorship as fallback (FR-014, R10 rows 7 to 10).

**Independent Test**: run triage on a sandbox PR with open threads, interrupt after one reply and resume; posted replies have no hidden lines, no thread gets a second reply, and only replied threads are resolved.

### Tests for User Story 6

- [ ] T065 [P] [US6] In `tests/test_local_record.py`, add tests for `thread_state(pr)`, `put_thread(pr, root_id, handled_at, action, reply_ids, resolved)`, `summary(pr)` and `put_summary(pr, summary_key, comment_id, posted_at)`, and for the one-time import of `.cc-review/.triage-state.json` entries (`handledAt`, `action`, `ourReplyId`)
- [ ] T066 [P] [US6] In `tests/run.sh`, add `bulk-apply.sh` tests: no reply body gets `<!-- cc-review-triage`, `:deferred` or `cc-review-activity:v1`; `own_reply` finds the reply through the local record or the text match since the attempt started (no duplicate after a crash between reply and recording, SC-003); a thread without a recorded reply is never resolved; with no record, triage treats the user's own authored review comments as theirs
- [ ] T067 [P] [US6] In `tests/test_reviewer_summary.py`, add: the summary body gets no marker; the own summary is found by the recorded comment id or the text match; an existing comment with the old `cc-review-triage-summary:v1` marker is still recognized
- [ ] T068 [P] [US6] In `tests/test_triage_preview.py` and the suite that covers `reviewer_activity.fingerprint` (`tests/test_pr_actions.py`), add: legacy signatures are still stripped for display; the fingerprint drops the user's own replies whose ids the reviewer-activity cache records, and still drops replies with a legacy activity marker

### Implementation for User Story 6

- [ ] T069 [US6] In `core/scripts/local_record.py`, add the `threads` and `summaries` sections and the import from `.cc-review/.triage-state.json`; make T065 pass
- [ ] T070 [US6] In `core/scripts/triage-state.sh`, read and write handled threads through `local_record.py` (importing the checkout file once, then no longer writing it); update `core/commands/triage.md` handled detection (lines 474 to 476) accordingly
- [ ] T071 [US6] In `core/commands/triage.md`, remove the `<!-- cc-review-triage -->` and `<!-- cc-review-triage:deferred -->` appends (lines 698 to 935, 718); change the rule at line 741 to "never resolve a thread without a reply recorded by this triage"; keep author-role detection (lines 807 to 810) and add the new review line to it; state the authorship fallback when no record exists
- [ ] T072 [US6] In `core/scripts/bulk-apply.sh`, stop appending signatures and activity markers (lines 289, 494 to 503), replace `own_reply` (lines 300 to 316, used at 775) with the local record plus the text match, and route summaries (lines 398 to 416) through the local record; make T066 pass
- [ ] T073 [P] [US6] In `core/commands/bulk.md` (lines 1172 to 1193), remove the signature appends and mirror every post into the local record
- [ ] T074 [P] [US6] In `core/scripts/reviewer_activity.py`, stop writing the activity marker (lines 56 to 63), let `fingerprint` (lines 231 to 275) drop own replies by recorded `reply_id` and by legacy marker, and let `matching_activity_reply` (lines 77 to 94) use the recorded reply id; make T068 pass
- [ ] T075 [P] [US6] In `core/scripts/reviewer_summary.py`, stop appending the marker (lines 77 to 78) and find the own summary through the local record or the text match, still recognizing the old marker (lines 86 to 94); make T067 pass
- [ ] T076 [US6] In `core/commands/review.md` resolution and continuation replies (lines 1697 to 1728), remove the triage signature and the activity marker
- [ ] T077 [US6] In `core/scripts/posting_mode.py`, empty `STILL_POSTS` (no header continuation remains, FR-025) and update `tests/test_posting_mode.py`; update the triage entries of `docs/markers.md` (rows 7 to 10)

---

## Phase 9: User Story 3 (continued) - CI trims (Priority: P2)

**Goal**: CI markers carry no unread payload and no unnamed line (R10 rows 11 and 13; SC-005, SC-007).

**Independent Test**: `python3 -B tests/test_ci.py` passes with the trims, and existing CI comments with the old forms are still read.

- [X] T078 [P] [US3] In `tests/test_ci.py`, add: the status JSON has no per-operation `run_id`; triage replies carry one line `<!-- cc-review:ci-result:v1 <sha> thread=<sha(thread id)> -->` and no separate `<!-- <sha> -->` line; a reply with the old two-line form still counts as done; fix commit messages contain no result line; summary delimiters and `cc-review:fixed:v1` are unchanged
- [X] T079 [US3] In `core/scripts/ci.py`, drop `run_id` from the status entry (around line 535), write the folded result line in triage replies (lines 707 and 715) and read both forms (lines 711 to 712), and remove the result line from fix commit messages (line 763); make T078 pass
- [X] T080 [P] [US3] Update the CI entries of `docs/markers.md` (rows 11 and 13) and `docs/CI.md` to the trimmed forms

**Checkpoint**: delivery phase 3 is complete.

---

## Phase 10: Polish and Cross-Cutting Concerns

- [X] T081 [P] In `tests/run.sh`, add `test_marker_free_fixtures_have_no_markers`: render every marker-free fixture output of the converted commands (issue comment, reply, and after phase 2 and 3 the review and triage bodies) and assert none contains `<!-- cc-review` (SC-001); extend it in each delivery phase
- [X] T082 Run `bash tests/run.sh` at the end of each delivery phase and compare with the T001 baseline; no new failures
- [ ] T083 Run quickstart.md for the delivery phase (phase 1: sections 1 to 7; phase 2: the US5 independent test; phase 3: the US6 independent test) and record the outcome in the pull request description draft
- [X] T084 [P] Flag the changed guide pages for `/guide:evolve` (the guide under `docs/guide/` has its own source-verified update process); do not hand-edit generated guide output

---

## Dependencies and Execution Order

### Phase Dependencies

- **Setup (Phase 1)** before everything.
- **Foundational (Phase 2)** blocks every story.
- **US2 (Phase 3)** before US1: US1's commands call the resolver step that US2 adds.
- **US1 (Phase 4)** after US2. **US3 issues (Phase 5)** after US1 (both change `assessment.render` and `issue_bulk.py`). **US4 (Phase 6)** can run in parallel with Phases 3 to 5, but T049 lands in the same pull request as the first marker change (constitution: same change).
- **US5 (Phase 7)** after delivery phase 1 is merged.
- **US6 (Phase 8)** after US5 (triage reads the review records and the new review line). **US3 CI trims (Phase 9)** after delivery phase 1; independent of US5 and US6.
- **Polish (Phase 10)** at the end of each delivery phase.

### Within Each Story

- Test tasks first, and they fail before the implementation task they name.
- Scripts before the command files that call them.
- `docs/markers.md` changes in the same pull request as the marker change.

### Parallel Opportunities

- T002 and T004 (two new test files); then T003 and T005 to T007 on different files.
- In US2: T009 to T011 (tests), then T012, T013, T015 to T020 and T022 touch different files.
- In US1: T024 to T027 (four test files).
- In US3: T037 to T040 (four test files); T046 (docs) alongside the implementation.
- In US5: T051 to T055 (tests); T059 and T060 alongside T058.
- In US6: T065 to T068 (tests); T073 to T075 on different files.
- Phase 9 alongside Phase 7 or 8.

## Parallel Example: User Story 1

```text
Task: "T024 marker-free render tests in tests/test_assessment.py"
Task: "T025 local-record tests in tests/test_issue_bulk.py"
Task: "T026 local-record tests in tests/test_reply.py"
Task: "T027 local-run tests in tests/test_ci.py"
```

## Implementation Strategy

### MVP (delivery phase 1)

Phases 1 to 6: resolver, local record, the header and flags everywhere, marker-free and marker-mode issue comments for `issue`, `issue --bulk`, `issue --unattended` and `reply`, the constitution amendment and `docs/markers.md`. This closes rhuss/cc-review#48. Validate with quickstart.md, then stop for review.

### Delivery Phases (one pull request each)

| Pull request | Tasks | Content |
|---|---|---|
| 1 | T001 to T050, T081 to T084 | modes, configuration, local record, issue, bulk issue, unattended issue, reply, constitution 1.0.1, marker document |
| 2 | T051 to T064, T081 to T083 | review |
| 3 | T065 to T080, T081 to T084 | triage, bulk, CI trims |

Until a pull request lands, the commands it converts keep today's output and name their remaining markers in the first line (FR-025).

## Notes

- [P] tasks touch different files and depend on no incomplete task.
- Line numbers come from the research on 2026-12-16; re-read the surrounding code before editing.
- Run `/reload-plugins` before testing a changed command file in a live session.
- Commit after each task or logical group.
