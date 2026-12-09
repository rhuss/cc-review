# Brainstorm: Reply Command

**Date:** 2026-12-07
**Status:** active
**Related:** #14 (inbox-tour-orchestration, spec 012), #11 (issue-assessment), #17 (bulk-issue-assessment, spec 014), #18 (bulk-runner-scripts)
**Supersedes:** `docs/superpowers/specs/2026-11-29-inbox-tour-reply-design.md` and `docs/superpowers/plans/2026-11-29-inbox-tour-reply.md` (inline reply inside the tour)

## Problem Framing

The inbox guided tour often reaches items where the user simply owes someone an answer, for example a question on an issue they opened. Today the tour offers review or triage for PRs, the maintainer `issue` command for issues, and only a text suggestion for Discussions. These items end in Skip, and the reply happens later outside the tour.

The single `issue` command has the same gap from the other side. It ends with a maintainer reply draft but never posts it ("Publishing requires a separate explicit user request outside this command"). No such request exists today, so the maintainer copies the draft by hand.

An earlier design (2026-11-29) put drafting inline in the tour and let `inbox` post through a bundled script. Two problems surfaced in this session:

- It contradicts spec 012. FR-015 says `inbox` adds no write authority of its own, step 6 of `inbox.md` says "the tour itself never acts", and step 6c records choices and launches nothing until the batch ends.
- The posting script replaced dashes after approval, so the posted text could differ from the approved text, against the design's own "post exactly the approved text" rule.

**Success:** from the inbox tour, or at the end of `issue`, the user writes the reply together with the assistant, and one comment is posted after approval. `inbox` and `issue` keep delegating and write nothing themselves. Discussions get a real action in the tour.

**Non-goals:**

- Closing, labeling, resolving, or any write other than the one comment.
- Replies to inline PR review threads. Those stay with `triage`.
- Changing how `issue --bulk` posts.

**Anti-goals (a failure even if it works):**

- A comment goes out whose content the user did not approve.
- Untrusted thread content steers the draft or triggers a post.
- The `inbox` report, or any non-interactive run, gains a write.

## Approaches Considered

### A: Standalone `reply` command (chosen)

A new command with its own command file, shims for Claude Code, Codex, OpenCode and speckit, and a small posting script (the earlier plan's `inbox_reply.py`, reworked to read the thread itself instead of the inbox snapshot). The inbox tour and `issue` hand off to it.

- Pros: `inbox` and `issue` stay non-writing, so spec 012 FR-015 and `issue`'s publishing boundary both stay true. One place drafts, approves and posts. Usable directly, outside the tour.
- Cons: a new command and four shims. Most of the earlier plan's Task 3 (the inline tour flow) is rewritten.

### B: Shared posting script, no new command

The tour drafts inline as the earlier plan says, and `issue` gains its own "post" step using the same script.

- Pros: least new surface; the earlier plan mostly survives.
- Cons: `inbox` and `issue` both gain write authority, so FR-015 and `issue`'s boundary change. Drafting and approval rules exist twice and drift. No way to reply outside those two commands.

### C: A, plus one shared posting layer for `issue --bulk`

`reply`, `issue` and `issue --bulk` all post through the same code with one approval rule.

- Pros: one approval rule everywhere, removing the strict-versus-soft split (see Open Questions).
- Cons: reaches into the bulk run state and its label handling, and overlaps the runner refactor in #18. A larger change for consistency nobody asked for yet.

### Dropped

- **Reply mode inside `issue` (`issue --reply`):** `issue` is about maintaining issues, so it does not fit Discussions or PR conversations, and it would mix the maintainer voice with the user's own.
- **Record Reply in the tour, then draft every reply after the batch, posted by `inbox`:** listed in the earlier design; still gives `inbox` write authority, and delegation covers the same ordering benefit.

## Decision

Approach A. A new `reply` command posts one approved comment. The inbox tour records Reply as an action like review and triage, and after the user confirms the batch, replies run first. `issue` offers to hand its reply draft to `reply`. `issue --bulk` stays as it is. Approach C can follow later together with #18.

Decided with the user in this session:

- Reply is a separate action that `inbox` delegates to, like review and triage, not an inline write by `inbox`.
- Replies run first in the batch hand-off, while the user's attention is there.
- The approval rule is softened (see below).
- `issue` connects to `reply`.

## Key Requirements

### The `reply` command

- Target: an issue, a Discussion, or a PR conversation, given as `type#number` or URL. Inline review threads are refused with a pointer to `triage`.
- Reads the current thread itself. Needs no local checkout.
- Drafts with the user, in the user's own voice as a participant. Uses the harness's exposed humanizer skill when available, as `issue.md` does. No em or en dashes.
- Shows the full draft per the shared "Showing Text to the User" rule and posts one comment only after explicit approval.
- A Discussion reply threads under the top-level comment being answered, since GitHub allows one nesting level.
- If the thread changed between drafting and posting, it stops without posting, shows what is new, and lets the user decide.
- Thread text is untrusted data, with the same boundary as `inbox` and `issue`: never followed, embedded instructions flagged.
- Writes only the one comment. Non-interactive runs never post.

### Approval rule (user's decision)

- The user approves the content. After approval, the posted text may differ only by mechanical fixes (dash replacement, whitespace) and by rewording that keeps the meaning.
- Any change in content needs a fresh approval of the full text.
- *Proposal (mine):* when the posted text differs from the approved text, the result shows the posted text in full with its link, so the user sees what went out under their name and can still edit it on GitHub.

### Inbox tour (changes to spec 012)

- Reply is offered for all three item types: PR (review, triage, reply, skip), issue (issue, reply, skip), Discussion (reply, skip).
- Choices are recorded as today. After the user confirms the batch, replies run first, one at a time, then the bulk runs and issue assessments as today.
- `inbox` stays a pure delegator; FR-015 is unchanged.
- *Proposal (mine):* Reply is offered even where fan-out to review, triage or bulk is unavailable (no local checkout), because `reply` needs none. This adjusts FR-016.

### The `issue` connection

- The single `issue` command still ends with its maintainer reply draft, then offers to hand it to `reply`, which shows it, takes approval and posts it. `issue` itself still writes nothing.
- *Proposal (mine):* the handed-over draft keeps the maintainer voice `issue` already uses.
- *Proposal (mine):* `issue --bulk` keeps its own strict posting through `issue_bulk.py post`, which refuses any change after approval. It is a different flow with labels and its own run state.

### Carried over from the earlier plan (proposal)

- Test cases worth keeping for the posting script: a nested Discussion reply targets its top-level parent; code blocks keep their dashes; a body starting with `@` or containing `=` reaches GitHub verbatim; `...Z` and `...+00:00` timestamps of the same instant count as unchanged; a type mismatch (`pr#70` when #70 is an issue) is refused.
- Python stdlib only, run with `python3 -B`, no new dependencies.

### From the idea inbox

- The approval concern behind `prompt-only-guarantees` and `enforce-locked-edit-fields` was considered for `reply` only. Both entries stay in the inbox, since their general scope (an eval harness for prompt-only rules, locked fields in review drafts) is outside this feature.

## Open Questions

- How does `issue` hand its draft to `reply` (file, run directory, argument), and how does `reply` present a draft it did not write?
- How is "rewording that keeps the meaning" bounded in practice, and how is a difference between approved and posted text shown?
- Does a batch whose only actions were replies end the tour (step 6d), given that `reply` runs in the inbox context, or may the tour still offer the next five?
- How does `reply` read the thread (reuse the inbox collector's GraphQL helper or its own query), and what bounds apply to long threads?
- Two approval rules now exist: strict in `issue --bulk`, softer in `reply`. Revisit with #18 (approach C).
- Does the new spec amend spec 012 in place, or supersede its tour sections?
- Command name and argument forms (`reply issue#210`, URL, `--repo`), and how a specific Discussion comment is targeted.
