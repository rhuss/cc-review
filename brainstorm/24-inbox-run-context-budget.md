# Brainstorm: Context Budget for a Single Inbox Run

**Date:** 2026-12-09
**Status:** idea
**Related:** #23 (tour-follow-ups-reply-intent), #14 (inbox-tour-orchestration, spec 012), #18 (bulk-runner-scripts), #21 (inbox-decisive-context), #17 (bulk-issue-assessment, spec 014)

## Problem Framing

One `inbox` run (report, tour, and every hand-off of a batch) happens in one conversation context. The tour caps a batch at five attention items (6a) and ends after any batch that launched a bulk run or an issue assessment (6d). That guards against growth from one batch to the next, but nothing bounds a single batch. Five items can each carry a reply plus an issue assessment or a bulk run, and those hand-offs run in the same context.

When the harness compacts the context partway through a batch, the run can lose what lives only in the conversation: the recorded choices, the follow-up notes from #23, and the order of the remaining hand-offs. This came up in the #23 session (2026-12-09), where the follow-up list at the end of a run depends on the context surviving the batch.

**Success:** a full batch finishes without compaction on a typical repository. When the context gets crowded anyway, the run shrinks the batch or stops early with a clear message instead of compacting silently.

**Anti-goals:**

- Moving decisions into subagents that cannot ask the user (drafting and approval stay interactive).
- A context gauge that works on one harness and silently does nothing on the others.
- Weakening the untrusted-data boundary to save tokens (for example, passing thread text around unquoted).

## Current Behavior

Where the context goes during one run (command file sizes in bytes; roughly four bytes per token):

- **Report (step 2):** the main context reads every selected item's detail from the snapshot, up to ten per type.
- **Briefings (6b):** per-item subagents already give each item a clean context.
- **Replies (6c):** run inline, one at a time. Each hand-off reads `reply.md` again (about 22 KB), reads the thread, loads the humanizer skill, and drafts with the user.
- **Issues (6c):** the single `issue` command runs inline, one at a time: `issue.md` (about 18 KB), the snapshot, read-only inspection of project code, and the draft. `issue --bulk` already assesses each issue in a fresh worker ("Context discipline" in `issue-bulk.md`), but it selects issues by its own search and has no explicit list.
- **Pull requests (6c):** `bulk` keeps one status line per PR, but its coordinator loads `bulk.md` (about 121 KB) into the inbox context, and a batch can start two bulk runs (review and triage).
- No command mentions a context budget or compaction.

## Ideas: Move Weight Out of the Main Context

1. **Issues through workers.** Hand the tour's issues to a worker-based path: `issue --bulk --issues <list>` (an explicit list, as spec 012 FR-017 added `bulk --prs`), or a per-issue assessment subagent that returns only the draft and a short evidence summary. Caveat: `issue --bulk` is the maintainer flow with labels and its own strict posting, while the tour's issue choice is the single `issue` today.
2. **Replies with a reader subagent.** A subagent reads the thread and returns a bounded factual summary plus the comment being answered. Drafting and approval stay in the main context, because subagents cannot ask the user. Trade-off: the draft rests on a summary that may lose nuance. The subagent prompt restates the untrusted-data boundary, as 6b does.
3. **Report assessments in subagents.** Per-item subagents return the section 3 assessment for each item, so the main context holds only the table and detail blocks. Overlaps #21 (what context is decisive) and #18.
4. **Smaller command files.** Every hand-off reads its full command file. #18 (moving inline blocks into runner scripts) shrinks them; this brainstorm only records that size is a cost per hand-off.

## Ideas: The Batch of Five as a Ceiling

5. **The model judges its own fill.** No harness gives the model a reliable reading of its context use, so this is guesswork and cannot be tested. Likely dropped.
6. **A harness signal where one exists.** Claude Code shows context use in its status line. Whether a hook or tool can pass that reading to the model needs recon. Elsewhere it falls back to idea 7.
7. **A deterministic budget.** Each action costs points (inline reply, inline issue assessment, bulk launch), and the batch is capped by points, not item count. The tour says when and why it cut a batch short. Portable and testable, but only a proxy.
8. **A session file for choices and notes.** Write recorded choices and notes into the private snapshot directory so they survive compaction. Conflicts with #23's decision (notes only in the conversation) and with `inbox` running no file-writing command of its own.

## Open Questions

- Which step dominates in practice? Measure a real tour (for example the ai-openshell/openshell run of 2026-12-09) before choosing.
- When the budget runs out, does the tour shrink the batch up front, or stop mid-batch and leave the rest to the next run?
- Should the tour's issue choice move to worker-based assessment, and is the `issue --bulk` maintainer flow acceptable from the tour?
- Can a reply be drafted well from a subagent's thread summary?
- Can Claude Code expose context use to the model (hook, status line), and what is the fallback on Codex and OpenCode?
- How does a shortened batch fit 6d's "end the tour, then recommend `/clear`"?

## Out of Scope

- Changing how `bulk` workers or `issue --bulk` workers manage their own contexts.
- Changing a harness's compaction behavior.
