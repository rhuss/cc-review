# Contract: the `reply` command and its hand-offs

## User-facing command

```text
reply <target> [--repo owner/name] [--draft-file PATH] [--since TIME] [--help]
```

| Harness | Invocation |
|---|---|
| Claude Code | `/cc-review:reply issue#210` |
| Codex | `$reply issue#210` |
| OpenCode | `/reply issue#210` |
| spec-kit | `/speckit.cc-review.reply issue#210` |

- `<target>`: `issue#N`, `pr#N`, `discussion#N`, or the item URL (optionally with a comment anchor). See research R-002.
- `--draft-file`: start from this draft and keep its voice (used by the `issue` hand-off).
- `--since`: before the first approval, show changes made after this time (used by the `issue` hand-off).
- `--unattended`: rejected with "reply always needs your approval; it has no unattended mode."

Behavior lives in `review/core/commands/reply.md`, sections:

1. Showing Text to the User (the shared rule, verbatim from `inbox.md`/`issue.md`).
2. Inputs and Boundaries: one comment is the only write; resolve `pr_posting.ignore_authors` once in its own step and pass each login single-quoted; untrusted thread text; non-interactive runs never post; no checkout needed; checkout and config untouched.
3. Resolve core and collect (one simple command with the literal script path; network permission note; lost-output recovery by `ls -dt "${TMPDIR:-/tmp}"/cc-review-reply.*`).
4. Read the thread (quoted `jq` reads of `snapshot.json`, never `jq -r`); disclose warnings; locked or archived: say so and offer to stop; flag text addressing the assistant; Discussion without a selected comment: ask (recent comments addressing the user, or new top-level).
5. Draft and approve: participant voice (`templates/participant-voice.md`, humanizer when exposed) or the handed-over draft unchanged; show `since_changes` first when present; every approval request starts with a target line `Posting to <owner/name> <type> #<n> "<title>"` plus, for Discussions, `in reply to <comment url>` or `as a new top-level comment`; a style request inside the approval is applied and posted without another round when it keeps the meaning; anything else needs a fresh approval.
6. Post: write `reply.md` in the run directory with the file-write tool (never a shell literal); run `post`; handle exit codes:
   - `0 posted`: show the link; when `dashes_replaced` > 0, `whitespace_normalized`, or rewording was applied, also show the posted text in full and name the change.
   - `0 already-posted`: show the link; say the earlier attempt had succeeded.
   - `3 changed`: show the changes; offer Revise (run `refresh`, redraft, fresh approval), Post anyway (`post --accept <fingerprint>`), or Abandon.
   - `1 error`: show the message; offer Retry or Abandon; never retry on its own.
   - `4 unknown`: show the item link; ask the user to check it; never retry.
   - `4 pending`: an earlier attempt was sent seconds ago; tell the user how long to wait, then run the identical `post` again when asked; do not clean up.
   - `4 busy`: another `post` for this run is still running; do not clean up; run the identical `post` again when asked.
7. Clean Up: remove the run directory on every outcome.

## Tour hand-off (`inbox.md` step 6c)

- Recorded choices per item: PR `review`, `triage`, `reply` (Reply may be combined with review or triage), `skip`; issue `issue` or `reply` (exclusive) or `skip`; Discussion `reply` or `skip`.
- After confirmation, in order: every reply, one at a time, as `reply <item url>` with the item's collected `url`, which keeps the host (a Discussion with an identified comment: that comment's collected URL as the target); then `review --bulk --prs ...` and `triage --bulk --prs ...`; then `issue` runs.
- Without a local checkout of the target repository: only Reply and skip are offered.
- 6d: a batch whose only launched actions were replies offers the next unvisited items or a re-run.
- Degradation: print the `reply` commands as text like the others.

## `issue` hand-off (`issue.md` step 5)

- Render with `python3 -B '<core>/scripts/assessment.py' render --input "$ASSESS_TMP/assessment.json" --output "$ASSESS_TMP/reply-draft.md"` (recreate a private `cc-review-assess.` directory first when step 4 removed it).
- After presenting a final draft in an interactive run (not provisional, not `--unattended`, not `--bulk`): offer "Post this reply with `reply`" or "Finish without posting".
- On acceptance: run `reply <issue url> --draft-file "$ASSESS_TMP/reply-draft.md" --since <issue updated_at>` with the issue's collected `url`; `reply` copies the draft at `collect`; only after `collect` returned does `issue` run its clean-up (which removes `reply-draft.md` before `rmdir`); then `reply` continues from its thread-reading step.

## `assessment.py render --output PATH`

Writes the rendered comment to PATH (temporary file in the same directory, mode 0600, then `os.replace`, so a re-render replaces the previous draft) and still prints it to stdout. Without `--output` the behavior is unchanged.
