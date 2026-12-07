# Inbox Tour Reply Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the inbox guided tour draft a reply to an issue, Discussion, or PR conversation together with the user and post it after the user approves the exact text.

**Architecture:** A new script `review/core/scripts/inbox_reply.py` resolves the target from the existing inbox snapshot, checks the thread has not changed since collection, and posts one comment through `gh api graphql`, reusing `inbox.GitHub`. The tour prompt in `review/core/commands/inbox.md` gains a Reply option that drafts inline, shows the full text, and calls the script only after explicit approval.

**Tech Stack:** Python 3.9+ (stdlib only), `gh` CLI GraphQL, Markdown command prompts, `unittest` suites wired into `tests/run.sh`.

**Spec:** `docs/superpowers/specs/2026-11-29-inbox-tour-reply-design.md`

## Global Constraints

- Replies only. No close, label, resolve, or any other write.
- PR review-thread (inline code) replies are out of scope; they stay with `triage`.
- The report (steps 1-4) stays read-only; writes happen only inside the opt-in interactive tour.
- Post exactly the text the user approved; any change needs a fresh approval of the full text. One approval covers one comment.
- Targets are resolved from the snapshot only; never post to an item that is not in the snapshot.
- No em or en dashes in posted text (reuse `assessment.repair_dashes`).
- Replies do not require a local checkout of the target repository.
- A posted reply does not count as a launched command for step 6d.
- Stale thread (item `updatedAt` newer than snapshot) refuses to post unless `--allow-stale` is given after the user has looked.
- Thread content beyond the snapshot bounds is not fetched; the assistant states what it could not see.
- Python: stdlib only, `python3 -B`, no new dependencies.

## Review Focus

1. A reply body with a code block containing an em dash or `--` flag: code must be posted unchanged (Task 1 test `test_prepare_body_keeps_code_dashes`).
2. GitHub returns `updatedAt` as `...Z` while the snapshot stores `...+00:00`; equal instants must count as fresh, not stale (Task 2 test `test_fresh_when_same_instant_different_format`).
3. Replying to a nested Discussion reply URL: must thread under its top-level parent, since GitHub allows one nesting level (Task 1 test `test_reply_to_nested_reply_targets_parent`).
4. Item ref with a number that exists but under another type (`pr#70` when #70 is an issue): must refuse, not guess (Task 1 test `test_type_mismatch_is_rejected`).
5. A body starting with `@` or containing `=`, or newlines: must reach GitHub verbatim (Task 2 test `test_body_with_at_sign_posts_verbatim` via the fake `gh` log).

---

### Task 1: Snapshot resolution and body preparation

**Files:**
- Create: `review/core/scripts/inbox_reply.py`
- Create: `tests/fixtures/inbox-reply-snapshot.json`
- Create: `tests/test_inbox_reply.py`
- Modify: `tests/run.sh` (add `test_inbox_reply` next to `test_inbox_report`, same shape)

**Interfaces:**
- Produces (all in `inbox_reply.py`):
  - `class ReplyError(Exception)`: user-safe message, no traceback.
  - `load_snapshot(path: str) -> dict`: raises `ReplyError` when the file is missing, unreadable, not JSON, or `schema_version != 1`.
  - `find_item(snapshot: dict, ref: str) -> dict`: `ref` matches `^(pr|issue|discussion)#[1-9][0-9]*$`; returns the `items[]` entry with that `type` and `number`; raises `ReplyError("<ref> is not in this inbox snapshot")` otherwise, and `ReplyError` for a malformed ref.
  - `resolve_reply_to(item: dict, comment_url: str) -> str`: only for `type == "discussion"`; searches `item["detail"]["comments"]["nodes"][*]` and each node's `replies.nodes[*]` by exact `url`; returns the **top-level** comment's `id` (the parent's id when the URL is a nested reply). Raises `ReplyError` when the item is not a Discussion, the URL is not found, or the matched top-level node has no string `id`.
  - `prepare_body(text: str) -> tuple[str, int]`: strips surrounding whitespace, applies `assessment.repair_dashes`, returns `(body, dashes_replaced)`; raises `ReplyError("reply body is empty")` when empty after stripping.

**Fixture** `tests/fixtures/inbox-reply-snapshot.json`: `schema_version: 1`, `host: "github.com"`, `repository: "acme/widget"`, items:
- `issue#210`, `id: "I_210"`, `updated_at: "2026-11-28T10:00:00+00:00"`, one comment.
- `pr#109`, `id: "PR_109"`, `updated_at: "2026-11-28T09:00:00+00:00"`.
- `discussion#12`, `id: "D_12"`, `updated_at: "2026-11-27T08:00:00+00:00"`, top-level comment `{id: "DC_3", url: ".../discussions/12#discussioncomment-3"}` with one reply `{id: "DC_4", url: ".../discussions/12#discussioncomment-4"}`.
- `issue#70` (so `pr#70` is a type mismatch).

- [ ] **Step 1: Write the failing tests** in `tests/test_inbox_reply.py` (`unittest`, import the module from `review/core/scripts` via `sys.path`, like `tests/test_inbox.py`):
  - `test_find_item_returns_entry`: `find_item(snap, "issue#210")["id"] == "I_210"`.
  - `test_item_not_in_snapshot_is_rejected`: `issue#999` raises `ReplyError` whose message contains `"not in this inbox snapshot"`.
  - `test_type_mismatch_is_rejected`: `pr#70` raises `ReplyError`.
  - `test_malformed_ref_is_rejected`: `"210"`, `"issue#0"`, `"commit#1"` each raise `ReplyError`.
  - `test_reply_to_top_level_comment`: `resolve_reply_to(d12, ".../discussioncomment-3") == "DC_3"`.
  - `test_reply_to_nested_reply_targets_parent`: `.../discussioncomment-4` returns `"DC_3"`.
  - `test_reply_to_unknown_url_is_rejected` and `test_reply_to_on_issue_is_rejected`: raise `ReplyError`.
  - `test_prepare_body_repairs_dashes`: `prepare_body("Yes — that works")` returns `("Yes, that works", 1)`.
  - `test_prepare_body_keeps_code_dashes`: a fenced block containing `a — b` and `--flag` is unchanged, count `0`.
  - `test_empty_body_is_rejected`: `"  \n "` raises `ReplyError`.
  - `test_load_snapshot_rejects_missing_and_wrong_schema`.

- [ ] **Step 2: Run to verify failure**

Run: `python3 -B tests/test_inbox_reply.py`
Expected: FAIL / ImportError (`inbox_reply` does not exist).

- [ ] **Step 3: Implement the five interfaces above in `review/core/scripts/inbox_reply.py`**, with a module docstring in the style of `inbox.py` (purpose, usage line, exit codes from Task 2). Import `repair_dashes` from `assessment` after `sys.path.insert(0, <script dir>)`.

- [ ] **Step 4: Run to verify pass**

Run: `python3 -B tests/test_inbox_reply.py && bash tests/run.sh inbox_reply`
Expected: all OK; runner reports the new test passing.

- [ ] **Step 5: Commit**

```bash
git add review/core/scripts/inbox_reply.py tests/test_inbox_reply.py tests/fixtures/inbox-reply-snapshot.json tests/run.sh
git commit -m "feat(inbox): resolve reply targets from the inbox snapshot"
```

---

### Task 2: Freshness check, posting, and CLI

**Files:**
- Modify: `review/core/scripts/inbox_reply.py`
- Modify: `tests/test_inbox_reply.py`

**Interfaces:**
- Consumes: Task 1 functions; `inbox.GitHub` (set `.host = snapshot["host"]`; `.graphql(query, variables)` returns the response dict) and `inbox.InboxError` (wrap as `ReplyError`).
- Produces:
  - `current_updated_at(github, item: dict) -> str`: query named `InboxReplyFreshness` on `node(id: $id)` with `... on Issue|PullRequest|Discussion { updatedAt }`.
  - `is_fresh(snapshot_ts: str, current_ts: str) -> bool`: parse both as aware datetimes (accept `Z` and `+00:00`); fresh when `current <= snapshot`.
  - `post_reply(github, item: dict, body: str, reply_to_id: str | None) -> str`: returns the new comment URL. Issue/PR: `mutation InboxReplyComment($subjectId: ID!, $body: String!) { addComment(input: {subjectId: $subjectId, body: $body}) { commentEdge { node { url } } } }`. Discussion: `mutation InboxReplyDiscussion($discussionId: ID!, $body: String!, $replyToId: ID)` with `addDiscussionComment(...) { comment { url } }`; omit the `replyToId` variable when `None`. Raise `ReplyError` when the URL is missing from the response.
  - `main(argv: list[str] | None = None) -> int`, CLI: `inbox_reply.py post --snapshot PATH --item TYPE#N --body-file PATH [--reply-to COMMENT_URL] [--allow-stale]`. Order: load snapshot, find item, resolve reply-to, read and prepare body, freshness check, post. Exactly one mutation per run.
  - Stdout is one JSON line. Exit codes: `0` `{"status":"posted","url":...,"dashes_replaced":n}`; `3` `{"status":"stale","snapshot_updated_at":...,"current_updated_at":...}` with no mutation sent; `1` `{"status":"error","message":...}`; `2` argparse usage error.

- [ ] **Step 1: Write the failing tests.** Unit tests use a small fake object with `graphql(query, variables)` that records calls and returns canned responses. One CLI test class puts a fake `gh` script on `PATH` (pattern from `FAKE_GH` in `tests/test_inbox.py`) that logs argv to a file and answers `InboxReplyFreshness`, `InboxReplyComment`, `InboxReplyDiscussion`.
  - `test_fresh_when_same_instant_different_format`: `is_fresh("2026-11-28T10:00:00+00:00", "2026-11-28T10:00:00Z") is True`.
  - `test_stale_when_newer`: one second later is `False`.
  - `test_issue_reply_uses_add_comment`: mutation name `InboxReplyComment`, `subjectId == "I_210"`, returns URL.
  - `test_pr_reply_uses_add_comment`: `subjectId == "PR_109"`.
  - `test_discussion_reply_threads_under_parent`: `InboxReplyDiscussion`, `discussionId == "D_12"`, `replyToId == "DC_3"`.
  - `test_discussion_reply_without_reply_to_omits_variable`.
  - `test_cli_posts_and_prints_url`: exit `0`, stdout JSON `status == "posted"`, log has exactly one mutation.
  - `test_cli_stale_refuses_without_mutation`: fake returns a newer `updatedAt`; exit `3`, log has no mutation.
  - `test_cli_allow_stale_posts`: same fake plus `--allow-stale`; exit `0`.
  - `test_cli_item_not_in_snapshot_exits_1_without_network`: log is empty.
  - `test_body_with_at_sign_posts_verbatim`: body file `"@tals thanks!\nkey=value"`; the logged `body=` argument equals that text.

- [ ] **Step 2: Run to verify failure**

Run: `python3 -B tests/test_inbox_reply.py`
Expected: FAIL (new functions missing).

- [ ] **Step 3: Implement the interfaces above** in `inbox_reply.py`, including `if __name__ == "__main__": sys.exit(main())`.

- [ ] **Step 4: Run to verify pass**

Run: `python3 -B tests/test_inbox_reply.py && bash tests/run.sh inbox`
Expected: all OK, existing inbox suites still pass.

- [ ] **Step 5: Commit**

```bash
git add review/core/scripts/inbox_reply.py tests/test_inbox_reply.py
git commit -m "feat(inbox): post an approved reply with a stale-thread guard"
```

---

### Task 3: Tour Reply flow in the inbox command

**Files:**
- Modify: `review/core/commands/inbox.md` (Boundaries, step 6c action list, new step 6c subsection "Reply", step 6d, Clean Up ordering)
- Modify: `tests/test_inbox_report.py` (`TourAndFanoutContract`)
- Modify: `review/skills/inbox/SKILL.md:21`, `review/opencode/command/inbox.md:11`, `speckit/commands/speckit.cc-review.inbox.md:16` (one-line summary of what the tour can do)

**Interfaces:**
- Consumes: Task 2 CLI and exit codes, invoked as `python3 -B '<core>/scripts/inbox_reply.py' post --snapshot "$INBOX_TMP/snapshot.json" --item <type>#<n> --body-file "$INBOX_TMP/reply.md" [--reply-to <url>]`.

- [ ] **Step 1: Update contract tests.** In `TourAndFanoutContract`:
  - Replace `test_discussion_is_textual_only` with `test_discussion_offers_reply`: `assertRegex(md, r"Discussion: reply or skip")`.
  - Add `test_reply_offered_for_all_types`: `md` contains `"Pull request: review, triage, reply, or skip"` and `"Issue: assess with the `issue` command, reply, or skip"`.
  - Add `test_reply_requires_exact_text_approval`: contains `"exact text"` and `"fresh approval"`.
  - Add `test_reply_posts_via_bundled_script`: contains `"scripts/inbox_reply.py"` and `"--body-file"`.
  - Add `test_reply_does_not_end_batch`: contains `"A posted reply does not count as a launched command"`.
  - Add `test_reply_stale_handling`: contains `"exit code 3"` and `"--allow-stale"`.
  - Add `test_reply_excludes_review_threads`: contains `"review-thread replies stay with `triage`"`.
  - Keep `test_read_only_guarantee` passing (report wording unchanged).

- [ ] **Step 2: Run to verify failure**

Run: `python3 -B tests/test_inbox_report.py`
Expected: FAIL on the new assertions.

- [ ] **Step 3: Edit `inbox.md`.** Exact phrases asserted above must appear verbatim. Content to add:
  - **Boundaries:** the report (steps 1-4) stays read-only. The one write `inbox` performs itself is posting a reply the user approved during the tour, via the bundled script. Extend the "only tool calls" rule with: writing `$INBOX_TMP/reply.md` with the file-write tool (never a shell literal, the text quotes untrusted content) and running `scripts/inbox_reply.py` after approval. Non-interactive runs never post.
  - **6c action list:** PR, Issue, Discussion lines with Reply as asserted. PR review-thread replies stay with `triage`.
  - **6c "Reply" subsection:** chosen Reply drafts immediately, before the next item. Context from that item's snapshot slice only; if the slice carries truncation warnings, say what was not seen before drafting. Write in the user's voice as a participant; use the harness's exposed humanizer skill when available (as `issue.md` step 5 does). Show the full draft per "Showing Text to the User"; post only on explicit approval of the exact text; any edit needs a fresh approval. For a Discussion, pass `--reply-to` with the URL of the comment being answered. On exit code 0 show the posted URL and mark the item replied; on exit code 3 show both timestamps, say the thread changed, and offer: skip, or post with `--allow-stale` after the user confirms; on exit code 1 show the message and offer to retry or skip. Replies do not need a local checkout, so offer Reply even where fan-out is unavailable. Remove `reply.md` after each attempt.
  - **6d:** "A posted reply does not count as a launched command"; a batch whose only actions were replies or skips may still offer the next five.
  - **Clean Up:** also remove a leftover `$INBOX_TMP/reply.md`.
  - Update the three one-line summaries (SKILL.md, OpenCode, speckit) to say the tour can also post a reply the user approved.
  - Keep `review/skills/inbox/SKILL.md` under 50 lines.

- [ ] **Step 4: Run to verify pass**

Run: `python3 -B tests/test_inbox_report.py && bash tests/run.sh`
Expected: all OK, full suite green.

- [ ] **Step 5: Commit**

```bash
git add review/core/commands/inbox.md tests/test_inbox_report.py review/skills/inbox/SKILL.md review/opencode/command/inbox.md speckit/commands/speckit.cc-review.inbox.md
git commit -m "feat(inbox): reply to issues, Discussions and PR conversations from the tour"
```
