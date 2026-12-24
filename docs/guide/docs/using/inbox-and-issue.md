# Inbox and issue assessment

<!-- Sources:
cc-review:README.md:78-116
cc-review:README.md:117-135
cc-review:README.md:270-280
cc-review:review/core/commands/inbox.md:27-71
cc-review:review/core/commands/inbox.md:100-135
cc-review:review/core/commands/inbox.md:141-195
cc-review:review/core/commands/inbox.md:196-250
cc-review:review/core/commands/inbox.md:362-461
cc-review:review/core/commands/issue.md:8-20
cc-review:review/core/commands/issue.md:30-42
cc-review:review/core/commands/issue.md:84-95
cc-review:review/core/commands/issue.md:104-125
cc-review:review/core/commands/reply.md:1-60
cc-review:review/core/commands/reply.md:78-115
cc-review:review/core/commands/reply.md:185-215
cc-review:review/core/templates/issue-assessment.md:1-5
cc-review:review/core/commands/unattended.md:1-35
cc-review:docs/CI.md:135-177
-->

A repository collects pull requests, issues, and Discussions from many people, and not every one of them is yours to act on. Two commands help you decide where your attention goes before you start reviewing or writing code. `/cc-review:inbox` surveys one repository and groups the open items by who needs to act next. `/cc-review:issue` assesses a single issue, separates its concrete need, its fit with the project, and whether the work is justified, and drafts a reply. A third command, `/cc-review:reply`, answers someone: it drafts a reply to an issue, a Discussion, or a pull request conversation with you and posts exactly one comment after you approve it.

The inbox report and the guided tour are read-only, and interactive assessment never posts a comment. Acting on what you find is a separate, explicit step: you hand chosen items to other commands yourself. `reply` posts only a comment you approved. The explicit unattended modes are the exception: an unattended run publishes on its own, under a fixed policy and with a visible disclosure line on every comment it posts.

All three commands need Python 3.9 or newer, `jq`, and an authenticated `gh` for the repository you work with.

Check: the tools these commands rely on are available.

```bash
gh --version && jq --version && python3 --version
```
<!-- expect: exit 0 -->

## See what needs your attention

One repository gathers pull requests, issues, and Discussions from everyone who works on it, and the inbox explains which of them need you. It covers your own items, your assignments, review requests (including requests to your teams), mentions in pull requests and issues, and conversations you commented on or reviewed. The report groups every item by the action it is waiting on, so you read it top to bottom instead of opening each thread to find out.

1. From a checkout of the repository, run the command with no arguments:

   ```
   /cc-review:inbox
   ```

2. Read the report. It sorts every item into **Needs your attention**, **Waiting on others**, and **No current action**. Each entry says why it appears, links to the activity that supports it, and suggests a next step. A pull request can suggest both a review and a triage pass, because one does not clear the other.

The report has a fixed shape:

- A compact header names the repository, the authenticated user, the collection time, the selected types, the active state and history scope, and the per-type limit.
- **Needs your attention** leads as a table with five fixed columns: Item, What, Why you, Certainty, and Next step. Explicit requests come before uncertain ones, then the most recently updated. Each row links the item, gives the reason it concerns you in a few words, labels the judgment **Explicit**, **Inferred**, or **Uncertain**, and suggests an action such as answering a comment or replying and then triaging.
- Below the table, one detail block per attention item restates the situation, keeps a separately labeled **My take** apart from it, and links at least one piece of evidence. My take is the assistant's own judgment. It is an opinion, never an obligation, and it may say that no response is worthwhile.
- **Waiting on others** and **No current action** stay brief as two-column lists: the item, and what you are waiting on or the current state.
- A compressed coverage account closes the report. It gives the selected counts per type, selection omissions, capped searches, failed or unavailable sources, missing or truncated context, and the activity and text bounds, and it identifies items whose context was not read before the shared collection deadline.

The inbox keeps relevance apart from responsibility. It does not decide that you owe a reply because you authored an item, took part in it once, or someone posted after you. For each item it works out why the item appears, the current state, any outstanding request and who that request falls to, and the step you would take next. When the evidence does not settle who acts next, the item is marked uncertain and asks you to check the context, which is not a claim that you owe an answer.

Long texts are shortened, except the ones that decide who acts next. Your own comments and reviews stay complete, and so does what people wrote after your latest comment and in the unresolved review threads you took part in. If you never commented on an item, its description and all collected comments by people stay complete. Bot comments are always shortened. When a part of these texts could not be collected, for example because your latest comment is older than the 20 collected ones, the item is marked **Uncertain**, the report names what is missing and links the item, and My take recommends nothing. An `--auto` plan skips such an item, and an `--unattended` run posts nothing for it and lists it as needing attention.

Producing the report writes nothing: no comment is posted, no thread is resolved, no branch is pushed, no review or triage agent is launched, and the working tree does not change. Acting on an item is always a separate, explicit step.

## Narrow the inbox

By default the inbox reports all three item types: open pull requests and issues (including drafts) with no date cutoff, and Discussions updated in the last 90 days. Four flags narrow that scope.

- `--repo owner/name` picks a repository explicitly, even when you are not inside a checkout of it. Without the flag the inbox follows the repository that `gh` is pointed at.
- `--type pr,issue,discussion` selects one or more item types. Repeat the flag to combine selections; the default is all three.
- `--limit N` keeps the most recently updated items per type, from 1 to 100. The default is 10 per type.
- `--since YYYY-MM-DD` filters every selected type by its last update, and replaces the 90-day Discussion window.

For example, this reports only pull requests, up to 20 of them, updated since the start of October:

```
/cc-review:inbox --type pr --limit 20 --since 2026-10-01
```

## Take the guided tour

After the report, the inbox can offer a guided tour of the attention items. Acting on an item is never automatic, so the tour is an opt-in step you ask for.

The command offers the tour only when the **Needs your attention** group is non-empty and the run is interactive. When the group is empty or nobody can answer a prompt, it ends with the complete read-only report, and declining the offer changes nothing.

1. Choose a batch. A batch holds at most five attention items. The default is the top five in report order, explicit requests first and then the most recently updated; you can accept it or name items from the table. A selection with more than five items, or with an item outside the attention group, is rejected and you are asked again. When fewer than five attention items exist, the batch is all of them.

2. Read each briefing. The tour walks the batch one item at a time and draws context only from the item's slice of the snapshot it already collected. It never re-collects repository state. When your agent supports subagents, a fresh per-item subagent reads only that item's entry and returns a short briefing; otherwise the same briefings appear inline, one at a time.

3. Choose an action per item, then confirm. Nothing runs per item. For a pull request the choice is review, triage, reply, or skip: review and triage appear where they apply (both when both apply), and reply can be recorded together with either. For an issue it is assessment with the `issue` command, reply, or skip; `issue` and reply exclude each other, because `issue` ends by offering its own hand-off to `reply`. For a Discussion it is reply or skip. You can add a one-line note in your own words to any choice through the free-text answer (Other in Claude Code), for example `skip, open the README PR after the run`, or say during the briefing what you want to reply. The tour never drafts a reply itself; it records your words as the item's note. After the last item, the tour shows the recorded choices, with every note next to its item and action, and asks you to confirm them. Changing a choice can also edit or drop a note.

4. Hand off the batch. The replies run first, one at a time, each through `reply` with the item's collected URL, so you answer while you are still at the keyboard. A reply with a note runs as `reply <item url> --intent '<note>'`, so `reply` drafts from your words and you do not repeat them. A note on any other choice reaches no command. A reply you abandon, or one that fails, does not stop the batch. Then confirmed pull requests go to bulk mode, as always. Every PR chosen for review goes to `review --bulk --prs <list>`, and every PR chosen for triage goes to `triage --bulk --prs <list>`, as one explicit list per command even when a list holds a single PR. The tour never starts `review --pr N` or `triage --pr N`, because a single-PR run executes in the current context and the invoking checkout, while bulk mode analyzes each PR in its own worker and detached worktree. Issues are assessed one at a time with the `issue` command after the replies and the bulk runs.

Review, triage, bulk, and `issue` are offered only when the inbox runs inside a local checkout of the target repository. `reply` needs no checkout. With `--repo owner/name` and no checkout, or with a checkout of a different repository, the tour says that the other actions are unavailable, offers only reply and skip, and still delivers the full read-only report and the briefings.

When your agent cannot launch and chain a command in this session, the tour does not fail. It prints the exact commands for you to run as a text handoff, replies first, for example `reply https://github.com/owner/name/discussions/12`, `review --bulk --prs 109`, or `triage --bulk --prs 109,44`. A reply with a note is printed the same way, on its own line in a code block so that every character of the note survives the copy, for example `reply https://github.com/owner/name/issues/5125 --intent 'still relevant, ask @octocat to accept it'`.

When a batch launched a bulk run or an issue assessment, the tour ends with that batch, because the snapshot no longer reflects the actions just taken and the context now carries the hand-offs. Continue from a fresh session: clear the conversation (for example `/clear` in Claude Code or `/new` in Codex), run `inbox` again, and work from the new report. When the batch launched only replies, or nothing at all, and unvisited attention items remain, the tour offers the next five or a re-run: a reply changes only an item you already visited.

When notes are left over, the run's final message closes with a **Follow-ups** checklist: each note on a choice other than reply, each reply note whose reply did not post (abandoned, refused, failed, or in a batch you cancelled) or whose outcome is unknown, and each reply note whose command was only printed for you to run, with the item link. Notes of a batch you cancelled at the confirmation are listed too. It comes right before the advice to clear the conversation, so copy it first. Notes live only in the conversation and are never written to a file.

## Run the automatic modes

Two flags replace the per-item tour with an automatically decided plan. The report is the same in every mode; only what happens after it changes.

`/cc-review:inbox --auto` builds the plan from the report's own assessments: a current review request becomes review, unresolved feedback on your own pull request becomes triage, a next step of answering someone becomes a reply, a stale item becomes skip with the decision as its reason, a needs-triage or not-accepted issue becomes an assessment, and anything uncertain, manual-only, or without an applicable action becomes skip with its reason. One line per attention item, in report order, then exactly one confirmation: run the plan, change a choice, or cancel. Changing a choice re-opens the per-item question only for the items you name, with full note support. On confirmation the hand-offs run like the tour's, all attention items at once: replies first, one at a time and each with its own approval, then the bulk review and triage runs, then the issues. The run ends with the **Follow-ups** checklist covering every skip and unposted reply. When nobody can answer the confirmation, the plan is printed, nothing runs, and the run points you at `--unattended`.

`/cc-review:inbox --unattended` runs the whole sweep with no human: the same plan executes through the unattended variants of the delegated commands, in the same order. Only items whose certainty is explicit get a posted reply, drafted from the thread alone in your voice; inferred and uncertain items stay needs attention, and nothing is guessed. The run ends with an outcomes report listing every attention item exactly once as posted, needs attention, or skipped, with a one-line reason each, so a scheduled run's log tells you in the morning what happened and what still needs you.

Every comment an unattended run posts under your login carries the fixed final line `_Source: cc-review unattended run_`, separated from the body by a blank line. It tells the reader that no human approved the text. The line is never configurable, is present in both posting modes, and nothing reads it back. Reviews need no extra line because they already carry their attribution sentence.

Every unattended entry point checks a per-repository kill-switch at startup, before any collection: `automation.repositories.<owner/name>.unattended: never` in `~/.cc-review/config.yml` stops the run for that repository with a one-line error, nothing read and nothing posted. The entry is user-level (a checkout must never influence what is posted under your name) and only ever disables; the `--unattended` flag is the consent, the kill-switch is the exception. It covers the inbox, a directly invoked `reply --unattended`, and the unattended modes of review, triage, and issue.

Giving both flags behaves as `--unattended`.

## Assess a single issue

Before you commit time to an issue, you want to know whether it describes a real need, whether that need fits the project, and whether building it is justified. `/cc-review:issue` reads the issue conversation and any matching project guidance, makes those three judgments separately, and renders a reply draft and maintainer reasoning.

Assessment works on GitHub.com issues only, the target must be an issue (pull requests are rejected), and you name it explicitly.

1. Run the command with the issue number:

   ```
   /cc-review:issue 42
   ```

   You can also pass a full issue URL, or add `--repo owner/name` to assess an issue in a repository you are not checked out in.

2. Read the rendered comment. In the default marker-free mode it is exactly the friendly reply to the reporter. With `--markers` it also carries a collapsed maintainer block whose title holds the verdict, the kind, and the impact, holding a short summary and the recommendation with its label, plus one hidden line (`<!-- cc-review:assessment -->`) that lets later `issue --bulk` runs skip the issue. The recommendation is one of **Pursue**, **Need more evidence**, **Clarify project direction**, or **Do not pursue**.

3. Read the private part. The rendered reply is your draft, and `issue` itself never posts it. For you, the result also covers the coverage of the assessment (collected history and text limits, warnings, uninspected evidence, unavailable project context or an uncertain local revision, and the scope that was assessed), material uncertainties, and any pending maintainer question.

4. Post the reply, if you want to. After a final draft, the command offers **Post this reply with `reply`** or **Finish without posting**. Accepting hands the identical draft to `reply`. It shows the draft again and says that it carries the hidden assessment block, which later `issue --bulk` and CI runs use to recognize the issue as assessed. It also shows anything that changed on the issue since the assessment read it, and it posts only after you approve. There is no hand-off for a provisional draft (while a question to you is pending), with `--unattended`, or in bulk mode, and the draft is not saved for a later session.

Interactive assessment never posts comments, edits code, assigns, labels, or closes the issue, and it never launches a review. Posting the drafted reply is a separate step: the hand-off to `reply`, which you accept explicitly.

Explicit `issue N --unattended` is the exception. An unattended run asks no questions and posts the rendered reply and the configured triage labels under the unattended policy; the posted reply carries the `_Source: cc-review unattended run_` disclosure line as its final line, and the run checks the repository's kill-switch before anything is read. That policy also governs unattended review and triage, including the CI workflows; read [Automate cc-review in GitHub Actions](ci.md) for how it is configured and what it publishes.

## Reply to a conversation

Sometimes the next step is simply to answer someone. `/cc-review:reply` reads the current thread, drafts the answer with you in your own voice, and posts exactly one comment once you approve it.

1. Run the command with the item:

   ```
   /cc-review:reply issue#210
   ```

   The target is `issue#N`, `pr#N`, or `discussion#N` in the repository `gh` points at (or the one you name with `--repo owner/name`), or the item's URL. A Discussion comment URL (`...#discussioncomment-N`) answers that comment, and a nested reply threads under its top-level comment. `reply` needs no checkout, so it works from any directory, against GitHub.com or the GitHub Enterprise host your `gh` is logged in to.

   To tell `reply` what the answer should say, add `--intent` as the last argument, for example `/cc-review:reply issue#5125 --intent 'still relevant, ask @octocat to accept it'`. `reply` shows your words as "Your instructions" before the first draft and drafts from them. `--intent` cannot be combined with `--draft-file`.

2. Read the draft and revise it. Before the first draft, `reply` tells you what it could not read (older comments, shortened text) and warns you about a locked conversation or an archived repository. Ask for changes until the draft is right; every revision is shown in full.

3. Approve it. The approval request starts with the target, for example `Posting to owner/name issue #210 "Crash when the config file is empty"`, and for a Discussion it names the comment the reply answers, or says that it starts a new top-level comment. A plain approval posts the text as approved, with mechanical fixes only: em and en dashes outside code and links become plain punctuation, and surrounding whitespace is trimmed. An approval with a style request, such as "yes, but a bit shorter", is applied and posted without another round when it keeps the meaning. Anything that changes the content needs a fresh approval.

4. Read the result. `reply` shows the link to the new comment, and the posted text in full when it differs from what you approved.

Right before posting, `reply` checks whether anyone else commented, edited a comment, or changed the title, body, or state since it read the thread. Your own activity, bots, the accounts in `pr_posting.ignore_authors`, and label changes don't count. One exception: on a Discussion, a title or state change counts even when you made it, because GitHub doesn't record who made it. On a thread too long to read in full, any update since the read is reported as "the item was updated", because `reply` can't see what changed. If something changed, nothing is posted: you see what is new and choose to revise the draft (which needs a fresh approval), post anyway, or abandon. When posting fails, `reply` tells you why and never retries on its own. When you retry, it first checks whether the failed attempt created the comment after all, so one approval never produces two comments.

`reply` writes nothing besides that one comment: no labels, no state changes, no reactions, no edits, and no marker or signature inside the comment. Inline review comments on a pull request belong to `/cc-review:triage`, and `reply` refuses them. In an interactive run where nobody can approve, nothing is posted.

`reply <target> --unattended` is the one exception: an unattended run drafts from the thread alone in your voice, posts exactly one comment with the `_Source: cc-review unattended run_` disclosure line as its final line, and fails closed with a needs-attention outcome instead of guessing whenever the interactive flow would have asked you something (a locked or archived target, a question already answered elsewhere, an answer the thread does not contain, a Discussion with no selected comment). It refuses `--intent` and `--draft-file`, checks the repository's kill-switch before reading anything, and reports posted, needs attention, or failed. The unattended inbox hands its replies to exactly this mode.

> [!IMPORTANT]
> The inbox report, the guided tour itself, and interactive assessment are read-only. The tour's fan-out, the `issue` hand-off, and `issue N --unattended` hand work to commands that act under their own confirmation and publication policy. `reply` posts exactly one comment, and only after you approve it, except in the unattended mode, which posts under its fixed policy with the disclosure line. The inbox adds no write authority of its own.

> [!NOTE]
> This page covers the commands you run. For how the inbox weighs responsibility and how assessment judges need and fit, read [How it works](../how-it-works/index.md). For the full flag list, see the [Reference](../reference/index.md).

> [!NOTE]
> These commands were verified against cc-review <!-- guide:attr cc-review-version -->1.9.2<!-- /guide:attr -->.
