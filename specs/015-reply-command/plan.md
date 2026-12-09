# Implementation Plan: Reply Command

**Branch**: `016-reply-command` | **Date**: 2026-12-07 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/015-reply-command/spec.md`

## Summary

Add a `reply` command that drafts a reply to an issue, a Discussion, or a pull request conversation with the user and posts exactly one comment after approval. A new stdlib script, `review/core/scripts/reply.py`, does every deterministic step (target resolution, bounded thread read, change detection against a server-time baseline, body preparation, one mutation with an at-most-once guard). The command prompt `review/core/commands/reply.md` drives drafting and approval. The `inbox` tour records Reply as a delegated action and runs replies first; the interactive `issue` command offers to hand its rendered draft to `reply`. `inbox` and interactive `issue` keep writing nothing themselves.

## Technical Context

**Language/Version**: Python 3.9+ (stdlib only, `python3 -B`), POSIX shell, Markdown command prompts

**Primary Dependencies**: GitHub CLI `gh` (GraphQL via `gh api graphql`), `jq`, `yq` (config list resolution through `scripts/resolve-config.sh`); reuses `inbox.py` (`GitHub`, `InboxError`, `clean_text`, `snapshot_directory`, `REPO_PATTERN`) and `assessment.py` (`DASH_RULES`); `refresh` replaces `snapshot.json` atomically (temp file plus `os.replace`) because `inbox.save_snapshot` refuses existing files

**Storage**: one private run directory per invocation under `$TMPDIR` (prefix `cc-review-reply.`, mode 0700), removed at the end; nothing persisted

**Testing**: `unittest` suites run directly and through `tests/run.sh` (wrapper functions like `test_inbox_report`); a fake `gh` on `PATH` (pattern from `tests/test_inbox.py`) logs argv and answers named queries; prompt contracts asserted by string tests

**Target Platform**: Claude Code, Codex, OpenCode, spec-kit extension; GitHub.com and GitHub Enterprise hosts the `gh` CLI is authenticated for

**Project Type**: agent plugin (prompt commands plus helper scripts)

**Performance Goals**: one read query for `collect`, one for `check`, one mutation for `post`; no pagination beyond the bounds

**Constraints**: no write besides the one comment; never post without approval; no local checkout needed; thread text never on stdout and never in a shell literal; no em or en dashes in prose; shims under 50 lines

**Scale/Scope**: one comment per invocation; bounds 20,000 body characters, 50 conversation comments, 20 review summaries, 30 Discussion comments with 20 replies each, 4,000 characters per comment

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

`.specify/memory/constitution.md` is the unfilled template, so there are no ratified principles. The project rules in `CLAUDE.md` serve as the gates:

| Gate | Status |
|---|---|
| Technologies: Bash (POSIX), Markdown, `jq`, `yq` (plus the Python 3.9+ stdlib already used by `inbox.py`, `assessment.py`) | Pass: no new dependency |
| Harness-agnostic core in `review/core/`; shims add no review logic | Pass: all behavior in `commands/reply.md` and `scripts/reply.py` |
| SKILL.md contract: resolve core, pass all arguments, under 50 lines | Pass: four shims follow the `inbox`/`issue` shape; covered by the existing "shim under 50 lines" test |
| `inbox` read-only boundary (spec 012 FR-014, FR-015) | Pass: `inbox` only hands off; the write lives in `reply` |

Post-design re-check: unchanged, all pass.

## Project Structure

### Documentation (this feature)

```text
specs/015-reply-command/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── reply-script.md
│   └── reply-command.md
├── checklists/requirements.md
└── tasks.md             (next stage)
```

### Source Code (repository root)

```text
review/
  core/
    commands/
      reply.md                 NEW   command behavior (drafting, approval, posting, clean-up)
      inbox.md                 EDIT  boundaries, 6c actions and order, 6d, degradation
      issue.md                 EDIT  step 5 render --output and hand-off offer; boundary sentences
    scripts/
      reply.py                 NEW   collect / refresh / check / post
      assessment.py            EDIT  render --output (atomic replace); CODE_SPANS unchanged
    templates/
      participant-voice.md     NEW   the user's own voice as a participant
  skills/reply/SKILL.md        NEW   Claude Code and Codex shim
  skills/inbox/SKILL.md        EDIT  summary line mentions Reply
  skills/issue/SKILL.md        EDIT  summary line mentions the hand-off
  opencode/command/reply.md    NEW   OpenCode shim
  opencode/command/inbox.md    EDIT
  opencode/command/issue.md    EDIT
speckit/
  commands/speckit.cc-review.reply.md   NEW
  commands/speckit.cc-review.inbox.md   EDIT
  commands/speckit.cc-review.issue.md   EDIT
  extension.yml                         EDIT  register speckit.cc-review.reply
tests/
  test_reply.py                NEW   unit + CLI tests with fake gh; reply.md contract
  fixtures/reply/              NEW   thread fixtures per type
  test_inbox_report.py         EDIT  TourAndFanoutContract for Reply
  test_assessment.py           EDIT  render --output
  run.sh                       EDIT  test_reply wrapper; reply shim and registration checks; shim-length loop also covers speckit/commands
README.md                      EDIT  Reply section; inbox and issue sections
docs/guide/docs/using/inbox-and-issue.md     EDIT
docs/guide/docs/reference/cli.md             EDIT
docs/guide/docs/reference/invocation.md      EDIT
```

**Structure Decision**: follow the existing command layout: one core command file plus one helper script, four thin shims, tests in `tests/` wired through `tests/run.sh`.

## Implementation phases

1. **Script foundations** (`reply.py`): `ReplyError`, `parse_target`, `prepare_body` (reply-specific code pattern, `assessment.DASH_RULES`), `same_instant`, `fingerprint`; unit tests first.
2. **Collect and check**: resolve query, thread query per type with bounds and warnings, snapshot writing, `detect_changes`, `changes_since`, `refresh`, `check`; fake-`gh` CLI tests.
3. **Post**: Discussion parent resolution, `attempt.json`/`posted.json`, duplicate search, the two mutations, exit codes; tests including verbatim `@`/`=` bodies and the unknown-outcome path.
4. **Command and voice**: `commands/reply.md`, `templates/participant-voice.md`, four shims, `extension.yml`; contract tests and shim checks in `run.sh`.
5. **`inbox` integration**: `inbox.md` edits; `TourAndFanoutContract` updates.
6. **`issue` integration**: `assessment.py render --output`, `issue.md` hand-off; tests.
7. **Documentation**: README and guide pages; shim summary lines.

## Review Focus

1. A body with a fenced code block (backticks and `~~~`) containing an em dash and `--flag`: code is posted unchanged.
2. `Z` versus `+00:00` timestamps of the same instant: never a change.
3. A nested Discussion reply URL: the reply threads under the top-level parent and the approval line says so.
4. `pr#70` when #70 is an issue, and `/issues/N` for a pull request: refused, not guessed.
5. A body starting with `@` or containing `=` and newlines reaches GitHub verbatim (fake `gh` log).
6. A retry after an unknown outcome never produces a second comment (also for Discussion replies, matched by the attempted body's hash); a failed duplicate search never mutates.
8. Integer GraphQL arguments are in the query text, never `-f` strings; the expected NOT_FOUND for the other item type is not an error.
9. A single final newline is not reported as a difference; the `issue` hand-off posts the rendered text unchanged.
7. Bot, self and ignored-author comments, and label changes, never stop a post; an edited comment by someone else does.

## Complexity Tracking

No gate violations.
