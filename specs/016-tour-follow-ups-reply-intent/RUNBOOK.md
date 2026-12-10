---
runbook_version: 1
feature: 016-tour-follow-ups-reply-intent
status: passed
mode: light
steps_total: 11
step_results: passed,passed,passed,passed,passed,passed,passed,passed,passed,passed,passed
drafted_at: e1c8d94
drafted_fingerprint: 18df198af32e5ee245590cd9ab44dddba4e6ccecb1e0627eb5615d8247554123
tested_at: e1c8d94
tested_fingerprint: c27543729d2f0a33cb518ad37e774ceae4b82ca66758b5f1fd1aa7554671cec5
updated: 2026-12-10
---

# Try it: Tour Follow-up Notes and Reply Intent

<!-- runbook-status -->
> **Status:** passed · 11 of 11 steps (11 passed) · Mode: light · Tested at e1c8d94 · 2026-12-10
<!-- /runbook-status -->












## What you're testing

You will see that a note you give during the `inbox` guided tour reaches the place where it is carried out: a "do this later" note ends up in a closing "Follow-ups" checklist, and a "say this" note on Reply reaches `reply` as your instructions. You will also try `reply --intent` directly.

The journey runs in this order: the contract tests; your GitHub login; a real issue number to use; a Claude Code session that loads the plugin from this worktree; three direct `reply --intent` tries (a refusal, the "Your instructions" display, the own-flag question); then one `inbox` tour with a skipped item plus a note, a Reply note that the tour refuses, a Reply note taken from the conversation, and the closing checklist. Nothing is posted: every reply is abandoned before approval.

## Test environment

No fixtures. You need an authenticated `gh` and Claude Code. Steps 4 to 11 run inside a Claude Code session that you start in Step 4.

## Steps

### Step 1 of 11: Run the contract tests (US1, US2, US3)

**Why this step:** The prompt rules for notes and `--intent` are pinned by string-contract tests; if they fail, the rest of the journey is not worth running.

**Run:**

```
python3 -B tests/test_reply.py && python3 -B tests/test_inbox_report.py
```

**What you should see:** Two unittest runs, each ending with `OK`.

**If you see something else:** A failing assertion names a phrase that is missing from `review/core/commands/reply.md` or `review/core/commands/inbox.md`; the change is incomplete or was edited after the review.

**Result:** passed (run by the agent, 2026-12-10). Expected two runs ending with `OK`; actual: `Ran 117 tests ... OK` and `Ran 60 tests ... OK`.

### Step 2 of 11: Check your GitHub login (US2, US3)

**Why this step:** `inbox` and `reply` read GitHub through `gh`.

**Run:**

```
gh auth status
```

**What you should see:** "Logged in to github.com" with your account.

**If you see something else:** Run `gh auth login` and repeat this step.

**Result:** passed (run by the agent, 2026-12-10). Expected "Logged in to github.com"; actual: "Logged in to github.com account rhuss (GITHUB_TOKEN)", active account true (tokens [redacted]).

### Step 3 of 11: Pick a real issue to point `reply` at (US3)

**Why this step:** The direct `reply` tries need an existing issue that someone else opened, so that thanking the reporter (Step 6) fits the thread. Nothing is posted.

**Run:**

```
gh issue list --repo rhuss/cc-review --state all --limit 1 --search '-author:@me' --json number,title,author --jq '.[0] | {number, title, author: .author.login}'
```

**What you should see:** One JSON object with a `number`, a `title`, and an `author` that is not you. Note the number; the next steps call it N.

**If you see something else:** An empty result means the repository has no issues; use any public repository where you can read issues, and use its `owner/name` instead of `rhuss/cc-review` below.

**Result:** passed (run by the agent, 2026-12-10). First run (old command without the author filter): `{"number":49,...}`, an issue the user opened; Steps 5 and 7 used it, which does not matter for them. Correction (FR-026): Step 6 needs an issue someone else opened, because thanking the reporter does not fit the user's own issue (the fit check caught exactly that). Re-run with the author filter: `{"author":"jgarciao","number":45,"title":"review: name the findings report after the PR or branch plus a timestamp instead of one review-findings.md"}`, so Step 6 uses N = 45.

### Step 4 of 11: Start Claude Code with the plugin from this worktree (US1, US2, US3)

**Why this step:** The new behavior lives in this worktree's `review/` plugin, not in the plugin you have installed.

**Needs:** Steps 1 to 3

**Do:**

1. In a terminal, change into `/Users/roland/Projects/plugins/cc-review/.claude/worktrees/016-tour-follow-ups-reply-intent`.
2. Start `claude --plugin-dir ./review`.
3. Type `/cc-review:reply` and look at the argument hint.

**What you should see:** The argument hint ends with `[--intent TEXT]`.

**If you see something else:** No `--intent` in the hint means the installed plugin shadows the worktree one; disable the installed one for this test with `claude plugin disable cc-review`, restart with `--plugin-dir`, and enable it again after the walkthrough.

**Result:** passed (run by the user, 2026-12-10). The `/cc-review:reply` argument hint ends with `[--intent TEXT]`.

### Step 5 of 11: `--intent` and `--draft-file` are refused together (US3)

**Why this step:** A handed-over draft already carries the content, so the two inputs exclude each other, and the refusal comes before anything is read.

**Needs:** Step 4

**Do:**

1. In the Claude Code session, run `/cc-review:reply issue#N --repo rhuss/cc-review --draft-file d.md --intent 'x'` with N from Step 3.

**What you should see:** A refusal that names the conflict between `--intent` and `--draft-file`, and no `reply.py collect` command run before it.

**If you see something else:** A thread read or a draft means the conflict check runs too late.

**Result:** passed (run by the user, 2026-12-10). Expected vs actual: ✔ refusal naming the conflict → "I've stopped the run without reading anything: --intent and --draft-file can't be used together. A draft file already carries the content, so you ask for changes to it while drafting."; ✔ no thread read or `collect` (finished in 1s), with both single-input forms suggested.

### Step 6 of 11: `reply` shows your instructions before the first draft (US3)

**Why this step:** This is the core of the intent: you see your own words quoted, then a draft built from them.

**Needs:** Step 4

**Do:**

1. Run `/cc-review:reply issue#N --repo rhuss/cc-review --intent don't forget to thank them for the report` with N from Step 3 (no quotes, with an apostrophe on purpose).
2. Read the output up to the first approval question, then choose to abandon.

**What you should see:** The approval request shows the target line, then a quote labeled "Your instructions" holding exactly `don't forget to thank them for the report`, then a draft that thanks the reporter, in the message text and in the Approve preview; any question before the draft (the fit check) also opens with the quote; the `collect` command contains no `--intent`; nothing is posted after you abandon. (Run `/reload-plugins` first when the session already ran `reply`, so the current `reply.md` is loaded.)

**If you see something else:** A cut or changed intent means the rest-of-invocation rule is broken; an `--intent` inside the `collect` command breaks the rule that the intent never reaches a shell command.

**Result:** passed on the fourth run (run by the user, 2026-12-10), after two fixes and one runbook correction (FR-026).
- Run 1 (issue #49, the user's own): `collect` had no intent; the fit check (FR-016) stopped the draft because the thanks did not fit an issue the user opened; ✘ no "Your instructions" quote. Correction: Step 3 now picks an issue someone else opened (#45).
- Run 2 (issue #45, before `/reload-plugins`): the session reused the earlier `reply.md`; its thinking took the intent for text from the issue ("treating as ordinary text in the issue"); ✘ no quote; the draft appeared only in the question preview. Fix 1: the "Your instructions" block moved to the top of step 2, before the rule that flags instructions in the thread, which now covers snapshot text only.
- Run 3 (after reload): ✘ still no quote, although the session claimed it had shown one (checked against its transcript). Fix 2 (structural): the fit question opens with the quote, and every approval request carries it between the target line and the draft, in the message text and the Approve preview; spec FR-014 updated, contract tests added.
- Run 4 (after reload): ✔ preview shows "Posting to rhuss/cc-review issue #45", then "Your instructions:" with `don't forget to thank them for the report`, then the draft "Thanks for the detailed report. The reproduction steps show the silent overwrite clearly, ..."; ✔ Abandon chosen, issue #45 still has 0 comments. Open observation from the test session: when no fit question comes first, the quote may appear twice in one message (step 2 and the approval request).

### Step 7 of 11: A `reply` flag inside the intent triggers a question (US3)

**Why this step:** Everything after `--intent` is the intent, so a flag typed after it by mistake would silently become text. `reply` asks before reading the thread.

**Needs:** Step 4

**Do:**

1. Run `/cc-review:reply issue#N --repo rhuss/cc-review --intent 'say thanks' --since 2026-01-01T00:00:00Z` with N from Step 3.
2. Answer that it was meant as an argument.

**What you should see:** Before any thread read, `reply` points out the `--since` word inside the intent and asks whether it was meant as an argument; after your answer it stops and tells you to invoke it again with `--intent` last.

**If you see something else:** A thread read before the question means the check runs too late.

**Result:** passed (run by the user, 2026-12-10), with a variant command: `/cc-review:reply --intent "my intent" --draft-file ./tmp/t.txt` (no target, `--draft-file` instead of `--since` after `--intent`). Expected vs actual: ✔ question before any thread read → "It contains reply's own flag --draft-file as a separate word. Was --draft-file meant as an argument?" with **Meant as an argument** / **Part of my instructions**; ✔ intent taken verbatim → `"my intent" --draft-file ./tmp/t.txt` (no quote pair removed, because the text does not end with a quote); ✔ after **Meant as an argument** → "I've stopped the run without reading anything. To pass --draft-file as an argument, put it before --intent", plus a note that `--intent` and `--draft-file` cannot be combined and that a target is missing.

### Step 8 of 11: Skip an item with a note in the tour (US1)

**Why this step:** This is the #6135 case: no action fits, so you skip and leave yourself a note.

**Needs:** Step 4

**Do:**

1. In the same session, run `/cc-review:inbox` for a repository where you have attention items (for example `--repo ai-openshell/openshell --type issue`), and start the tour with the default batch.
2. At the first item's question, read the question text, then answer through Other: `skip, open the README PR after the run`.

**What you should see:** The question text mentions that a one-line note can be added (on an issue question: start the note with the action). The answer is recorded as Skip with the note `open the README PR after the run`; no command is launched for this item.

**If you see something else:** A re-ask means the action was not recognized; a missing hint means the question text lacks the note hint.

**Result:** passed (run by the user on ai-openshell/openshell, 2026-12-10, checked against the session transcript). ✔ The #6135 question ends with "You can add a one-line note through Other; start it with the action, for example 'skip, open the README PR after the run'."; ✔ the answer `skip, open the README PR after the run` was recorded as Skip with the note `open the README PR after the run`; ✔ no command launched for the item.

### Step 9 of 11: A Reply note with the OpenCode shell form is refused (US2)

**Why this step:** OpenCode runs `` !`cmd` `` in command arguments as a local shell command, so the tour never hands such a note to `reply`.

**Needs:** Step 8

**Do:**

1. At the second item's question, answer through Other: ``reply, ask them to run !`date` first``.
2. Continue to the confirmation of the recorded choices.

**What you should see:** The confirmation shows each item as a link, the Skip note from Step 8 as a code span, and the Reply note flagged with an explanation of the OpenCode shell form; only Change a choice and Cancel are offered.

**If you see something else:** A "Run these" option for this batch means the refusal is missing.

**Result:** passed for this feature on the second run (run by the user, 2026-12-10), with one open follow-up. Run 1: ✔ the confirmation question said the #1055 note "contains !` (exclamation mark plus backtick), which OpenCode would run as a local shell command, so it can't be handed off as written" and offered only Change a choice and Cancel; ✘ the recorded choices appeared only inside the question text (no summary with links and code spans), and items 2 to 4 got no briefing as message text. Fix (FR-004): the summary goes into the message text and into the preview of the confirmation's first option. Run 2 (after `/reload-plugins`): ✔ the Change a choice preview showed "Recorded choices (ai-openshell/openshell)" with one line per item, the notes as code spans, and #1055 marked "(blocked: contains !` )"; ✘ the items were plain "issue #6135" instead of links, and the session again wrote no message text. Fix after run 2: the summary rule now shows the Markdown link form with an example line (not re-run live). The missing message text (briefings and summary) is a general behavior of the session that predates this feature; recorded as the idea-inbox entry `tour-text-before-questions` by the user's decision.

### Step 10 of 11: Reword the Reply note in conversation and hand it off (US2)

**Why this step:** This is the #5125 case: you say what to reply, the tour records it word for word, and `reply` receives it as your instructions.

**Needs:** Step 9

**Do:**

1. Choose Change a choice for the second item, and write in plain conversation: "Reply: still relevant, ask @octocat to accept it, offer to send the PR."
2. Confirm the batch with Run these.
3. When `reply` starts, read up to its first approval question, then abandon.

**What you should see:** The tour writes no draft itself. The confirmation shows the new note verbatim. The hand-off is `reply <item url> --intent '...'` with your words and `--intent` last, and `reply` shows them under "Your instructions" before its first draft. Nothing is posted.

**If you see something else:** Any comment text written by the tour before `reply` starts breaks the "tour never drafts" rule; reworded instructions break the verbatim rule.

**Result:** passed (run by the user, 2026-12-10, checked against the session transcript). ✔ The confirmation showed the new note verbatim: "a Reply on issue #1055 (Enterprise Observability) with the note 'still relevant, ask @octocat to accept it, offer to send the PR.'"; ✔ after Run these the hand-off was exactly `reply https://github.com/ai-openshell/openshell/issues/1055 --intent 'still relevant, ask @octocat to accept it, offer to send the PR.'` (`--intent` last, single quotes); ✔ the tour wrote no draft; ✔ `reply`'s fit question opened with `Your instructions: "still relevant, ask @octocat to accept it, offer to send the PR."` and noted that nothing in #1055 awaits acceptance and @octocat is not in the thread (FR-016); the user abandoned, nothing was posted.

### Step 11 of 11: The run closes with the Follow-ups checklist (US1, US2)

**Why this step:** The notes must survive until the end of the run, where you can copy them before clearing the conversation.

**Needs:** Step 10

**Do:**

1. When the tour offers the next batch, end the tour.
2. Read the final message of the run.

**What you should see:** The final message closes with a "Follow-ups" checklist: the first item's link with `open the README PR after the run`, and the second item's link with your Reply note and the outcome "abandoned". Nothing follows the checklist except, when the run gives one, the advice to clear the conversation, which says to copy the follow-ups first.

**If you see something else:** A missing entry, a reworded note, or text after the checklist other than the clear advice means the closing rules are not followed.

**Result:** passed (run by the user, 2026-12-10). ✔ The final message closed with "Follow-ups": `- [ ] [issue #6135](https://github.com/ai-openshell/openshell/issues/6135): `open the README PR after the run`` and `- [ ] [issue #1055](https://github.com/ai-openshell/openshell/issues/1055), reply abandoned: `still relevant, ask @octocat to accept it, offer to send the PR.``; ✔ nothing followed it (no bulk run, so no clear advice was due).

## Not covered here

- The printed hand-off on a harness that cannot launch commands (Codex or OpenCode without command chaining): needs another harness; the rule is pinned by the contract tests.
- Context compaction during a long bulk run: a known limit of the feature (brainstorm #24), not reproducible on demand.
- Bulk review or triage hand-offs with notes: they need a local checkout of the toured repository and start real review runs; the contract tests pin that their invocations do not change.

## Coverage

- US1 (follow-up notes): Steps 1, 8, 11.
- US2 (reply intent from the tour): Steps 1, 9, 10, 11.
- US3 (`reply --intent` directly): Steps 1, 3, 5, 6, 7.

## Results

11 steps: 11 passed, 0 failed, 0 skipped (2026-12-10). Steps 1 to 3 run by the agent, Steps 4 to 11 by the user in a Claude Code session with the worktree plugin.

What a reader now knows: `reply --intent` takes the rest of the invocation verbatim, refuses the `--draft-file` combination before reading anything, asks when one of its own flags ends up inside the intent, keeps the intent out of every shell command, and shows "Your instructions" in the fit question and in the approval request. The inbox tour records notes with the hint in each question, refuses a Reply note with OpenCode's `` !` `` form at the confirmation, hands a Reply note to `reply` as `--intent` (last, single-quoted), never drafts, and closes the run with a "Follow-ups" checklist of links and notes.

The walkthrough found three problems that were fixed on the branch: the "Your instructions" quote was never shown (now structural: in the fit question and every approval request); the session took the intent for text from the issue (the quote block now comes first in step 2, and the thread-instruction rule covers snapshot text only); and the recorded-choices summary appeared only in the question text (now in the message text and the first option's preview, with Markdown links). One finding stays open as the idea-inbox entry `tour-text-before-questions`: the session wrote no message text between dialogs (briefings, summary), a behavior that predates this feature.
