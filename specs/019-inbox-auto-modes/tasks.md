---
description: "Task list for feature implementation"
---

# Tasks: Inbox Auto Modes

**Input**: Design documents from `/specs/019-inbox-auto-modes/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/

**Tests**: Included per user story; the spec's success criteria are measurable and quickstart.md runs the suites.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

Paths are repository-relative: command files under `review/core/commands/`, scripts under `review/core/scripts/`, tests under `tests/`.

## Global Constraints

Inherited by every task:

- Python 3.9+ in `review/core/scripts/` (no newer syntax), POSIX Bash for shell scripts, `jq` and `yq` for data handling.
- Untrusted repository text (titles, bodies, comments, label names and descriptions) never enters a shell command, a `jq` filter, or any executable code; compare values in reasoning only.
- Constitution Principle I: no new markers in posted content; the `Source:` line is disclosure under amendment 1.0.1 and gains its `docs/markers.md` entry in the same change that introduces it.
- No em-dashes or en-dashes in any text cc-review posts; write them as separate sentences or commas.
- Command files keep their section contracts; skill shims stay under 50 lines and pass arguments through only.
- Everything builds on spec 018 phase 1 having landed (`posting_mode.py`, local record, config layer, amendment 1.0.1, `docs/markers.md`); rebase onto main after that merge (research R-009).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Flag plumbing and the kill-switch resolver, shared by every user story.

- [X] T001 Add `--auto` and `--unattended` as store_true arguments to `review/core/scripts/inbox.py` and echo both in the one-line JSON summary as the boolean fields `"auto"` and `"unattended"` (research R-001; consumed by T004); unknown flags keep today's refusal; both flags together resolve to unattended.
- [X] T002 [P] Add the `unattended-gate --repo owner/name` subcommand to `review/core/scripts/posting_mode.py`: reads only `~/.cc-review/config.yml`, key `automation.repositories.<owner/name>.unattended` with `never` as the only accepted value, exit 0 allowed / 3 kill-switch with the one-line error from contracts/kill-switch.md / 2 usage or config error (research R-003).
- [X] T003 [P] Document the kill-switch in `review/config/config-template.yml`: an `automation.repositories` example with `unattended: never` and a comment that the entry is user-level only and only ever disables.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The mode resolution every story's flow hangs on.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T004 Add the mode resolution section to `review/core/commands/inbox.md`: read the effective mode from the boolean `"auto"` and `"unattended"` fields of the collector's summary line (produced by T001), state it in the run's first line (for example "Mode: auto (--auto for this run)"), keep steps 1 to 4 (collect, assess, present) identical in all three modes (FR-001), and define flag behavior per contracts/inbox-modes.md: `--unattended` implies the auto-decision, both flags behave as unattended (FR-016).
- [X] T005 [P] Wire the new suites into `tests/run.sh` (`tests/test_inbox_auto.py`, `tests/test_reply_unattended.py`) and add the inbox first-line mode contract check for all three invocations (no flags, `--auto`, `--unattended`).

**Checkpoint**: Foundation ready; user story implementation can begin.

---

## Phase 3: User Story 1 - One-question sweep (Priority: P1) 🎯 MVP

**Goal**: `--auto` builds the plan from the report's own assessments, asks exactly one confirmation, then hands off to the existing interactive commands.

**Independent Test**: Run `inbox --auto` on a repository with attention items of every type; exactly one question is asked; the hand-offs behave exactly like the tour's (quickstart.md step 2).

### Implementation for User Story 1

- [X] T006 [P] [US1] Add the mapping rules section to `review/core/commands/inbox.md` (FR-002, FR-003, contracts/inbox-modes.md Mapping): review request → Review; unresolved feedback on own PR → Triage; answer-the-comment → Reply; stale → "Skip, reason: the decision ("comment before <date> or let it close"); never a reply"; acceptance request (Inferred) → Reply in `--auto` and `needs_attention` in `--unattended`; uncertain, manual-only or no applicable action → Skip with the reason; multi-action items stay possible; without a local checkout only Reply and Skip; certainty is copied from the report, never recomputed; when the assessment identified the specific comment being answered, record that comment's collected `url` as the reply target (never a URL from item text). Until US4 lands, an issue in a needs-triage or not-accepted state maps to Skip with that reason.
- [X] T007 [P] [US1] Add the plan format and confirmation section to `review/core/commands/inbox.md` (FR-004, FR-005): one line per attention item in the recorded-choices format in report order, no briefings, no notes; exactly one question (Run these / Change a choice / Cancel) with the full plan in the message text and in the Run these option preview; Change a choice re-opens the per-item question only for the items the user names with full 6e note support; an empty attention group builds no plan and asks no question: the report ends as today in both modes.
- [X] T008 [US1] Add the `--auto` hand-off section to `review/core/commands/inbox.md` (FR-006, FR-007): all attention items at once (the tour keeps its batches), replies first one at a time and interactive, then bulk review and triage, then issues; a launched command that stops early ends only that command; the Follow-ups checklist covers Skips and unposted replies; print exact commands as text hand-off where the harness cannot chain (depends on T006, T007).
- [X] T009 [US1] Add the non-interactive `--auto` rule to `review/core/commands/inbox.md` (FR-018): when no person can answer the confirmation, print the plan and stop without handing anything off, pointing at `--unattended`.
- [X] T010 [P] [US1] Create `tests/test_inbox_auto.py`: flag parsing and summary echo (both flags, unknown flag refusal); mapping fixtures covering Explicit, Inferred and Uncertain certainty (add the missing `uncertain: true` fixture, see research R-007), a stale item with close date, an acceptance request, a multi-action item, and the no-checkout restriction; one plan line per attention item in report order.

**Checkpoint**: `--auto` is fully functional and testable on its own.

---

## Phase 4: User Story 2 - Nightly unattended sweep (Priority: P1)

**Goal**: `--unattended` executes the whole plan with no human: unattended replies for Explicit items, hand-offs to the existing unattended variants, and an outcomes report.

**Independent Test**: Run `inbox --repo <sandbox> --unattended` from any directory; no question is asked; every posted reply ends with the disclosure line; the outcomes report accounts for every attention item (quickstart.md step 4).

### Implementation for User Story 2

- [X] T011 [US2] Add the unattended mode to `review/core/scripts/reply.py` (contracts/unattended-reply.md): accept `--unattended`, refuse it together with `--intent` or `--draft-file` as an input error before any read, run the kill-switch gate (`posting_mode.py unattended-gate`) before collection, and in the post path append the fixed disclosure line `_Source: cc-review unattended run_` as the final line after `prepare_body`, only in unattended runs (research R-005).
- [X] T012 [US2] Add the unattended mode policy section to `review/core/commands/reply.md` (contracts/unattended-reply.md): draft from the thread alone in the participant voice, no intent and no fit question; the fail-closed list (locked or archived target, incomplete decisive context, anything the interactive flow would ask) produces a needs-attention outcome and no post; the outcome vocabulary posted / needs_attention / failed; directly invocable; replaces today's hard refusal ("reply always needs your approval; it has no unattended mode") and is the only exception to the never-post-non-interactively boundary (depends on T011).
- [X] T013 [US2] Add the `--unattended` flow to `review/core/commands/inbox.md` (FR-008, FR-009, FR-010): execute the plan with no confirmation in the fixed order (replies through the unattended reply mode, PRs to `review --bulk --prs ... --unattended`, issues to `issue N --unattended`); only Explicit items get auto-posted replies, Inferred and Uncertain become `needs_attention` with reasons; never post a reply whose only effect is resetting a stale timer; triage items stay `needs_attention` with the fixed reason "triage replies carry no visible disclosure yet" until the follow-up change (research R-008); without a local checkout review, triage and issue items are `needs_attention` while replies still run; a reply that fails, is refused or returns needs-attention is recorded with its outcome and the run continues.
- [X] T014 [US2] Add the outcomes report to `review/core/commands/inbox.md` (FR-011): every attention item exactly once, closed vocabulary `posted`, `needs_attention`, `skipped` (skipped only when a delegated command itself skipped a handed item), one-line reason each; every item not acted on is `needs_attention` (depends on T013).
- [X] T015 [P] [US2] Wire the kill-switch check into the remaining unattended entry points (FR-015): the startup step of `review/core/commands/unattended.md`, `review/core/commands/bulk.md` and `review/core/commands/issue.md` runs `posting_mode.py unattended-gate --repo <target>` before any collection and stops with the resolver's error line on exit 3.
- [X] T016 [P] [US2] Create `tests/test_reply_unattended.py`: argument exclusions (`--unattended` with `--intent`, with `--draft-file`), kill-switch refusal before any read, fail-closed conditions produce needs-attention and no post, the disclosure line is the final line of every unattended post, exactly one comment.

**Checkpoint**: The full unattended sweep runs end to end.

---

## Phase 5: User Story 3 - Honest automation disclosure (Priority: P1)

**Goal**: Every local unattended post carries the `Source:` line in both posting modes, CI output stays byte-for-byte unchanged, and a kill-switched repository receives zero unattended posts.

**Independent Test**: Repeat the sweep with both posting modes; inspect every posted comment; set the kill-switch and watch every entry point refuse (quickstart.md steps 5 and 6).

### Implementation for User Story 3

- [X] T017 [P] [US3] Add the run-kind gate to `review/core/scripts/ci.py` and pass it from the local issue path in `review/core/commands/unattended.md` (research R-006, contracts/disclosure-line.md): the local `issue N --unattended` invocation of `ci.py finish` carries `--run-kind local-unattended`, and only that kind appends `_Source: cc-review unattended run_`; CI dispatch requests never carry the flag and their output is unchanged (FR-013).
- [X] T018 [P] [US3] Add the disclosure line entry to `docs/markers.md`: text, placement (final line, blank-line separated), what it is (disclosure, not a marker, under amendment 1.0.1), which paths post it, and that nothing reads it back (depends on the document existing from 018 phase 1).
- [X] T019 [US3] Extend `tests/test_reply_unattended.py` and `tests/run.sh` with the cross-mode and exclusion tests (SC-003): the disclosure line is present in marker-free and in markers mode, absent from interactive posts (approved text equals posted text) and from CI posts (depends on T011, T017).
- [X] T020 [US3] Add the kill-switch end-to-end tests (SC-004) to `tests/test_inbox_auto.py` and `tests/test_reply_unattended.py`: all four entry points (inbox unattended, direct reply unattended, bulk unattended, issue unattended) stop with the resolver's error before any read when `automation.repositories.<owner/name>.unattended: never` is set; an invalid repository key or a value other than `never` is a config error (resolver exit 2), tested on the resolver directly (depends on T002, T015).

**Checkpoint**: Disclosure is complete, tested across modes, and CI is untouched.

---

## Phase 6: User Story 4 - Needs-triage issues reach Assess (Priority: P2)

**Goal**: In `--auto`, an issue in a needs-triage or not-accepted state maps to Assess, with every assessment still human-approved; `--unattended` never runs Assess.

**Independent Test**: Run `--auto` on a repository with a needs-triage issue; the plan says Assess; the issue command still asks its own approvals; run `--unattended` and the same item is needs_attention (quickstart step 7's sibling scenario).

### Implementation for User Story 4

- [X] T021 [US4] Change the needs-triage mapping in `review/core/commands/inbox.md` (FR-002, FR-017): an issue whose triage state is needs-triage or not accepted maps to Assess in `--auto` only (the user confirms the plan and the issue command still asks its own approvals); in `--unattended` Assess never runs and the item is `needs_attention` with its reason (replaces the provisional Skip rule from T006).
- [X] T022 [US4] Extend `tests/test_inbox_auto.py`: the Assess trigger fixture (needs-triage and not-accepted states) and the unattended exclusion (needs_attention with reason).

**Checkpoint**: The mapping is complete per FR-002.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Documentation and end-to-end validation across all stories.

- [X] T023 [P] Document the two modes in `README.md` and the user guide: what `--auto` and `--unattended` do, the one confirmation, the outcomes report, the disclosure line, and the kill-switch.
- [X] T024 Run the quickstart.md validation end to end (SC-001 to SC-005): one question in `--auto`, zero interactions in `--unattended`, 100% disclosure coverage across both posting modes, zero posts on a kill-switched repository.
- [X] T025 [P] Confirm the no-flag tour regression (SC-005): the existing tour suites pass unchanged, including the batches and the Follow-ups checklist.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies; T002 and T003 run in parallel with T001.
- **Foundational (Phase 2)**: Depends on Phase 1 (T004 reads the summary flags from T001).
- **User Stories (Phases 3 to 6)**: Depend on Phase 2. Recommended order US1 → US2 → US3 → US4.
- **Polish (Phase 7)**: After all stories.

### User Story Dependencies

- **US1 (P1)**: After Phase 2 only; MVP together with Phases 1 and 2.
- **US2 (P1)**: After Phase 2; consumes T006's mapping rules; needs T002 (kill-switch) from Phase 1.
- **US3 (P1)**: After US2 (its reply-path tests exercise T011's posting path); the ci.py and docs tasks (T017, T018) are parallelizable earlier.
- **US4 (P2)**: After US1 (changes T006's provisional rule); independent of US2 and US3.

### Within Each User Story

- Scripts before command-file sections that reference them (T011 before T012).
- Command-file sections in execution order (mapping, confirmation, hand-offs, outcomes).
- Tests after the tasks they cover, or first where the harness supports it.

### Parallel Opportunities

- Phase 1: T001, T002, T003 all touch different files.
- Phase 2: T005 parallels nothing else in the phase but is independent of T004's content.
- Within US1: T006 and T007 are separate sections of the same file (coordinate when merging; serialize if one pair of hands).
- Within US2: T015 and T016 parallel T011 to T014 (different files).
- US3: T017 and T018 parallel each other; US4 parallels US3.

---

## Parallel Example: User Story 2

```bash
# Launch together (different files, no dependencies):
Task: "T015 Wire the kill-switch into unattended.md, bulk.md, issue.md"
Task: "T016 Create tests/test_reply_unattended.py"

# Then serialize (same file, ordered):
Task: "T011 reply.py unattended plumbing"
Task: "T012 reply.md unattended policy"
Task: "T013 inbox.md unattended flow"
Task: "T014 inbox.md outcomes report"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 (Setup) and Phase 2 (Foundational).
2. Complete Phase 3 (US1): `--auto` works with exactly one confirmation.
3. **STOP and VALIDATE**: quickstart.md steps 2 and 3.

### Incremental Delivery

1. Setup + Foundational → foundation ready.
2. US1 → validate → the one-question sweep (MVP).
3. US2 → validate → the unattended sweep with disclosure on replies.
4. US3 → validate → disclosure across all local unattended paths, CI untouched.
5. US4 → validate → the Assess mapping completes FR-002.
6. Polish → full quickstart validation and docs.

---

## Notes

- [P] tasks = different files, no dependencies.
- The triage gate (T013) is deliberately removed by a named follow-up change after spec 018 phase 3 lands, together with the disclosure line on unattended triage replies (research R-008); no automatic unlock.
- Everything builds on spec 018 phase 1 having landed (`posting_mode.py`, local record, config layer, amendment 1.0.1, `docs/markers.md`); this branch rebases onto main after that merge (research R-009).
- Commit after each task or logical group.
