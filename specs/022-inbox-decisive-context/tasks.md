# Tasks: Inbox Decisive Context

**Input**: Design documents from `/specs/022-inbox-decisive-context/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/

**Tests**: Included and written first; the maintainer asked for both example shapes.

## Phase 1: Setup

- [X] T001 Run the whole suite (`tests/run.sh`) on the unchanged commit 7a83e8c and record the failures (3 of 220)

## Phase 2: Foundational

**Interfaces**: `is_bot(actor) -> bool`; `decisive_window(node, kind, viewer, reasons, searched) -> (list, list)`; `normalize_detail(value, whole=()) -> (detail, warnings)`; `hydrate(..., searched=())`

- [X] T002 In `tests/test_inbox.py`, add `DecisiveContextTests` with one failing test per row of contracts/snapshot.md, using the fake `gh`
- [X] T003 In `review/core/scripts/inbox.py`, add `is_bot` and `decisive_window` per contracts/snapshot.md and research R2 to R6
- [X] T004 In `review/core/scripts/inbox.py`, let `normalize_detail` keep the given nodes whole and set `decisive`, and let `hydrate` and `discover` record data-model `Item.decisive_complete` and `Item.decisive_missing` on every path, failures included

## Phase 3: User Story 1 - The follow-up to my comment is complete (P1)

**Independent Test**: the #4268 shape in `tests/test_inbox.py`

- [X] T005 [US1] In `tests/test_inbox.py`, cover the #4268 shape, the short ping, bot text, comments before the window, never commented (mentioned, and author of the item), Discussion replies, and equal request counts (SC-001, SC-003, SC-004)
- [X] T006 [US1] In `tests/test_inbox.py`, change `test_bounded_text_and_safe_display` to a text outside the window, since its old case is now decisive

## Phase 4: User Story 2 - My review finding is complete (P1)

**Independent Test**: the #5858 shape in `tests/test_inbox.py`

- [X] T007 [US2] In `tests/test_inbox.py`, cover the #5858 shape, resolved threads, foreign threads, the user's review summary and its repeated copies

## Phase 5: User Story 3 - No recommendation on a fragment (P1)

**Independent Test**: the collector flags and the rules in `inbox.md`

- [X] T008 [US3] In `review/core/commands/inbox.md`, state the rules of contracts/command.md in sections 2, 3, 4, 6, 6b, 7a, 7f and 7g, and in `review/core/scripts/inbox.py` add `scope.detail_bounds.decisive_window`
- [X] T009 [US3] In `tests/test_inbox_report.py` and `tests/test_inbox_auto.py`, pin those rules; add an item with incomplete decisive text to `tests/fixtures/inbox-auto-snapshot.json` and the new fields to all snapshot fixtures
- [X] T010 [US3] In `tests/test_inbox.py`, run the collector with `--unattended` on an item whose latest comment by the user is unread, and check the flag, the reason and that only reads were sent (SC-002, SC-005)

## Phase 6: Polish

- [X] T011 Update `README.md` and `docs/guide/docs/using/inbox-and-issue.md`: what is kept whole and what an incomplete item looks like
- [ ] T012 Run the whole suite and compare with T001; run the deep review and fix its findings

## Dependencies

T001, T002, T003, T004, then the stories in order. T008 before T009.

## Coverage

| Requirement | Tasks |
|---|---|
| FR-001 to FR-004, FR-006, FR-007 | T003, T004, T005 |
| FR-005 | T003, T007 |
| FR-008, FR-010 | T002, T003, T010 |
| FR-009 | T004, T005 |
| FR-011 to FR-015 | T008, T009 |
| FR-016 | T005, T012 |
