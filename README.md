<h1><img src="docs/assets/logo/cc-review.svg" alt="cc-review logo" width="80" align="left">cc-review<br><sub><sup>Multi-agent review and triage for PRs and issues</sup></sub></h1>

cc-review is a plugin for Claude Code, Codex, and OpenCode. It dispatches a set of specialized reviewers against your code changes, merges and deduplicates findings across reviewers and external tools, then runs an autonomous fix loop to resolve Critical and Important issues before you see the report. The same reviews can run unattended in GitHub Actions.

## Documentation

The full guide is at **[docs/GUIDE.md](docs/GUIDE.md)**. The [docs/](docs/) directory also holds the talk deck and standalone guides; see [docs/README.md](docs/README.md) for a map.

## Features

- **6 built-in review agents**: Correctness, Architecture & Idioms, Security, Production Readiness, Test Quality, Goal Alignment
- **GitHub Actions automation**: reviews PRs, triages bot review comments, and assesses new issues unattended in your repository, either automatically or on request with `/cc-review` comments. Runs on your own model account; set it up with `cc-review:ci setup`. See [docs/CI.md](docs/CI.md)
- **Pluggable reviewers**: add your own reviewer by dropping one markdown file into `.cc-review/reviewers/`; no core changes needed. See [docs/extras/reviewer-plugins.md](docs/extras/reviewer-plugins.md)
- **Autonomous fix loop**: automatically applies fixes for Critical/Important findings, re-reviews, and repeats (up to 3 rounds by default)
- **External tool integration**: CodeRabbit, GitHub Copilot CLI, Codex CLI, and Greptile CLI run as command reviewers; their findings are merged and deduplicated with agent findings
- **Gator reviewer (opt-in)**: a pragmatic principal-engineer review persona ported from NVIDIA OpenShell, with an evidence contract for every blocking finding
- **PR comment triage**: classify and handle bot review comments (CodeRabbit, Copilot, Devin) and human reviewer feedback
- **Repository inbox**: see relevant PRs, issues, and Discussions grouped by who acts next, with evidence and suggested actions
- **Issue assessment**: evaluate concrete need, project fit, and whether to implement; draft a welcoming maintainer reply
- **Reply**: draft an answer to an issue, Discussion, or pull request conversation with the assistant, then post exactly one comment after you approve it
- **Need and fit in PR review**: the Goal Alignment reviewer checks the PR description and its linked issues against the same criteria as issue assessment
- **Spec-aware review**: pass a specification file to cross-check implementation against functional requirements
- **Multi-harness support**: thin adapter layer for Claude Code, spec-kit, and AGENTS.md-based tools (Codex, OpenCode)

## Installation

cc-review ships as a single plugin directory (`review/`) with native manifests for Claude Code, Codex, and OpenCode. Each harness reads its own manifest and ignores the others.

### Claude Code

Install via the Claude Code plugin system:

```bash
# From a local clone
claude plugin marketplace add /path/to/cc-review
claude plugin install cc-review@cc-review-plugin-development

# Or use the Makefile shortcut
make install
```

This registers the local marketplace and installs the plugin. The `/review`, `/triage`, `/inbox`, `/issue`, and `/reply` commands become available immediately.

### Codex

Install via the Codex plugin system:

```bash
# From a local clone (register as local marketplace)
codex plugin marketplace add /path/to/cc-review
codex plugin install cc-review@cc-review-plugin-development
```

The `review`, `triage`, `inbox`, `issue`, and `reply` skills are discovered from `review/skills/`.

### OpenCode

Install the OpenCode commands into your project:

```bash
# From a local clone
/path/to/cc-review/review/opencode/install.sh --project-dir .
```

This copies cc-review commands to `.opencode/plugins/cc-review/` in your project.

### spec-kit (optional)

Install as a spec-kit extension for projects using cc-spex:

```bash
specify extension add /path/to/cc-review/speckit
```

The spec-kit adapter automatically passes spec paths, constitution hints, and output locations during the ship pipeline.

## Usage

### Repository Inbox

Run the `inbox` command or skill through your coding agent:

```text
inbox
inbox --type pr
inbox --type issue,discussion --limit 20
inbox --repo owner/repo --since 2026-10-01
```

The inbox explains what needs your attention in one repository. It includes your own items, assignments, review requests (including team requests), mentions in PRs and issues (GitHub cannot search Discussion mentions), and conversations you commented on or reviewed, including participation outside cc-review.

Results appear under **Needs your attention**, **Waiting on others**, and **No current action**. Each entry explains why it appears, links to supporting activity, and suggests a next step. Inferred or uncertain responsibility is labeled. A PR can suggest review for a first or substantial review, triage for continuing owned feedback, or both; one action does not clear the other. Issues and Discussions get a suggested next step with a conversation link. Items show a short triage state read from their labels (needs triage, accepted, or stale with its close date). Your own items get a concrete next step when a stale bot has announced a close date, or when the project has an acceptance step that your PR's linked issue, or an issue you plan to implement, still needs and you cannot accept it yourself. The report is read-only, and follow-up actions remain suggestions.

After the report, the inbox can offer an opt-in guided tour of the attention items. For each item you record an action or skip it:

- pull request: review, triage, or reply (reply can go along with review or triage)
- issue: assessment with `issue`, or reply
- Discussion: reply

Once you confirm the batch, the replies run first, one at a time, through the `reply` command while you are still at the keyboard. The bulk review and triage runs and the issue assessments follow. Review, triage, and issue assessment need a local checkout of the repository; reply does not, so with `--repo` outside a checkout, reply is the only action the tour offers. The inbox itself never posts. Every reply comes from `reply` after your approval, and the other commands act under their own confirmation.

You can add a one-line note in your own words to any item choice, through the free-text answer (Other in Claude Code), for example `skip, open the README PR after the run`. The tour never drafts a reply itself. A note on Reply becomes your instructions for `reply`: the tour hands it off as `reply <item url> --intent '<note>'`, and `reply` drafts from your words. A note on any other choice is a follow-up that no command receives. The confirmation shows every note, and the run's final message closes with a **Follow-ups** checklist (the item link and the note, plus any reply with a note that did not post, whose outcome is unknown, or that was only printed for you to run) right before the advice to clear the conversation, so copy it first. Notes live only in the conversation and are never written to a file.

Two flags replace the per-item tour with an automatically decided plan:

- `inbox --auto` builds the plan from the report's own assessments: a current review request becomes review, unresolved feedback on your own PR becomes triage, a next step of answering someone becomes a reply, a stale item becomes skip with the decision as its reason, a needs-triage or not-accepted issue becomes an assessment, and anything uncertain, manual-only, or without an applicable action becomes skip with its reason. Exactly one confirmation follows: run the plan, change a choice, or cancel. On confirmation the hand-offs run exactly like the tour's, all attention items at once: replies first, one at a time and each with its own approval, then the bulk review and triage runs, then the issues. The run ends with the **Follow-ups** checklist covering every skip and unposted reply.
- `inbox --unattended` runs the whole sweep with no human: the same plan executes through the unattended variants of the delegated commands, in the same order. Only items whose certainty is explicit get a posted reply, drafted from the thread alone; inferred and uncertain items stay needs attention. Every comment an unattended run posts under your login carries the fixed final line `_Source: cc-review unattended run_` so readers can see it was automated; the line is never configurable and is present in both posting modes. The run ends with an outcomes report listing every attention item exactly once as posted, needs attention, or skipped, with a one-line reason each.

Giving both flags behaves as `--unattended`. Every unattended entry point (the inbox, a directly invoked `reply --unattended`, and the unattended modes of review, triage, and issue) checks a per-repository kill-switch at startup, before any collection: `automation.repositories.<owner/name>.unattended: never` in `~/.cc-review/config.yml` stops the run for that repository with a one-line error. The entry is user-level, only ever disables, and exists for repositories whose rules forbid AI disclosure.

| Option | Behavior |
|--------|----------|
| `--repo owner/name` | Select a repository explicitly, including outside a checkout. Default follows the invoking `gh` repository context. |
| `--type pr,issue,discussion` | Select any combination; repeat to combine selections. Default: all three types. |
| `--limit N` | Select the most recently updated items per type, from 1 to 100. Default: 10 per type. |
| `--since YYYY-MM-DD` | Filter every selected type by its last update. |
| `--auto` | Let cc-review record the action per attention item and ask exactly one confirmation for the whole plan. |
| `--unattended` | Execute the plan with no human through the unattended variants of the delegated commands; ends with the outcomes report. Both flags together behave as `--unattended`. |
| `--help` | Show collector options without contacting GitHub. |

By default, PRs and issues are open, including draft PRs, with no recency cutoff. Discussions cover the last 90 days of activity, including answered and closed conversations. An explicit `--since` replaces that window and applies to all selected types.

The report states its scope and coverage. Discovery is bounded to 100 matches per relevance reason, and long bodies and conversations are shortened. The texts that decide who acts next stay complete: your own comments and reviews, what people answered after your latest comment, and unresolved review threads you took part in. When a part of them could not be collected, the item is marked uncertain, names what is missing, and gets no recommendation. Reached limits, missing context, failed sources, and disabled or inaccessible Discussions are shown explicitly. Participation or a recent update alone does not mean you owe a response.

The inbox requires Python 3.9+, `jq`, and `gh` authenticated for the selected repository. It uses the existing plugin installation and works independently of a spec-kit ship pipeline.

Reviewer follow-up activity is stored per GitHub account under `$XDG_STATE_HOME/cc-review/reviewer-activity/`, or `~/.local/state/cc-review/reviewer-activity/` when `XDG_STATE_HOME` is unset. The inbox reads this cache without creating or changing it. Missing or incomplete thread evidence stays visible as uncertain.

### Issue Assessment

Use the `issue` command or skill to decide whether an initial issue warrants work in the project:

```text
issue 42
issue 42 --repo owner/project
issue https://github.com/owner/project/issues/42
issue --help
```

Assessment reads the issue conversation and available matching project guidance, then separates the concrete need, project fit, and whether implementation is justified. Missing use-case evidence leads to a request for one real example before discussing a solution. Material uncertainty about project direction prompts a question to you. A supported offer to contribute usually receives a small, bounded outline; a real need outside project scope can receive a respectful recommendation against implementation.

You receive maintainer reasoning and a separate friendly reply draft. The prose humanizer shapes wording when available; otherwise the bundled maintainer voice supplies the fallback. Interactive assessment never posts comments, edits code, or changes the issue itself. After a final draft it offers to hand the draft to [`reply`](#reply). `reply` shows the same text, tells you what changed on the issue since, and posts it only after you approve; in marker mode it also names the hidden assessment line the draft carries, in marker-free mode the assessment stays on your machine. Explicit `--unattended` posts the reply and configured triage labels under the [unattended policy](docs/CI.md).

Requires Python 3.9+, jq, and authenticated gh. GitHub.com only; explicit issue target required; PRs are rejected. The opening body and latest 50 comments are bounded to 20,000 and 4,000 characters respectively, with omissions disclosed. A missing or unrelated checkout is reported as unavailable project context.

#### Bulk issue assessment

```
issue --bulk
issue --bulk --search 'label:bug crash' --limit 5 --scan 200
issue --resume
```

Works through incoming issues that nobody has answered yet, including issues from people who never interacted with you. Selection takes open issues newest first (optionally narrowed by a GitHub search) and skips issues with a cc-review assessment, a maintainer reply, or a maintainer pull request, paging through older issues until the batch (default 10) is full or the scan ceiling (default 100) is reached. Each issue is assessed in its own fresh context, then you see each full reply and post, edit or skip it; an approved reply is posted right away with its recommendation label. For a small, confirmed issue you can also choose "fix it": after all approvals, each fix runs in its own worktree and opens a draft pull request with `Fixes #N`. Fixes never run tests, builds or git hooks on your machine; the pull request's checks do. An open pull request from a newcomer can be handed to `review --bulk --prs`. The report lists every outcome and every skipped issue with its reason. Run state and fix worktrees live in a per-user state directory (`~/.local/state/cc-review/issue-bulk/<owner>__<name>/<run-id>/`), never in your checkout, and `--resume` continues an interrupted run without posting twice or opening a second pull request; one session at a time works on a run. Bulk mode is interactive only.

PR review applies the same need and fit criteria (`core/templates/need-and-fit.md`). The Goal Alignment reviewer reads the PR description and every linked issue (closing keywords and issues linked in the PR sidebar), with their comments, and reports a missing use case or a conflict with documented project scope as an Important finding.

### Reply

Use the `reply` command or skill to answer someone in an issue, a Discussion, or a pull request conversation:

```text
reply issue#210
reply pr#109 --repo owner/project
reply discussion#12 --repo owner/project
reply https://github.com/owner/project/discussions/12#discussioncomment-4
reply issue#5125 --intent 'still relevant, ask @octocat to accept it'
```

`reply` reads the current thread, drafts an answer in your own voice, and shows you the full draft. You ask for changes until it reads right and then approve it; `reply` posts exactly one comment and shows you its link. Every approval request names where the comment goes: the repository and the item's type, number, and title. For a Discussion it also names the comment the reply answers, or says that it starts a new top-level comment.

With `--intent` you tell `reply` what the answer should say: it shows your words as "Your instructions" before the first draft, drafts from them, and never posts them as such. `--intent` must be the last argument, because everything after it is your text (quote the whole text or none of it), and it cannot be combined with `--draft-file`. On OpenCode, do not write `` !`...` `` in the text: OpenCode runs it as a local shell command before `reply` sees the arguments.

The target is `issue#N`, `pr#N`, `discussion#N`, or the item URL. Typed references use `--repo`, or the invoking `gh` repository context when you leave it out; a URL selects its own repository. A URL can carry a comment anchor: `#discussioncomment-N` answers that Discussion comment (a nested reply threads under its top-level comment), and `#issuecomment-N` or `#pullrequestreview-N` marks the comment you are answering in an issue or pull request conversation. A bare number is refused, and so is a number of another type, for example `pr#70` when #70 is an issue. Inline review comments belong to `triage`.

Nothing is posted until you approve. A plain approval posts the text as approved, with mechanical fixes only: em and en dashes outside code and links become plain punctuation, and surrounding whitespace is trimmed. If you approve with a style request ("yes, but a bit shorter"), `reply` applies it and posts without asking again, as long as the meaning stays the same. A change to content needs a fresh approval. When the posted text differs from what you approved, `reply` shows it in full.

Right before posting, `reply` checks whether anyone else commented, edited a comment, or changed the title, body, or state since it read the thread. Your own activity, bots, the accounts in `pr_posting.ignore_authors`, and label changes don't count. One exception: on a Discussion, a title or state change counts even when you made it, because GitHub doesn't record who made it. On a thread too long to read in full, any update since the read is reported as "the item was updated", because `reply` can't see what changed and a visible comment can't rule out a hidden edit. If something changed, nothing is posted until you've seen it and decided to revise the draft, post anyway, or abandon.

The comment is the only thing `reply` writes. It never closes, labels, reacts, resolves, or edits anything, and it adds no marker or signature to the comment. When you retry after a failed attempt, `reply` first checks whether that attempt created the comment after all (it waits about a minute and a half after the attempt, because GitHub can still be creating it), so one approval never produces two comments. `reply` works from any directory and leaves your checkout alone; its temporary files live in a private directory under `$TMPDIR` and are removed when it ends.

`reply` works with GitHub.com and with any GitHub Enterprise host your `gh` is authenticated for. It requires Python 3.9+, `jq`, and an authenticated `gh`. It has no unattended mode: when nobody can approve, nothing is posted.

### Code Review

```
/review
```

Reviews all changed files on the current branch against main. Dispatches every enabled reviewer, merges findings, and runs the fix loop.

```
/review --pr 42
```

Reviews the diff of a specific PR.

PR follow-ups automatically review changes since your latest trustworthy completed cc-review run, including code changed to fix earlier findings. Earlier concerns are verified explicitly and retained in their original threads until addressed; their absence from a new review never proves a fix. In incremental mode, new findings on unchanged code require a critical problem with concrete evidence.

Follow-ups also remember your earlier manual and cc-review discussions, including summary comments and author replies. They assess explanations against code, continue existing concerns without duplicate comments, and explain any reversal of earlier advice. New findings focus on material problems; optional polish does not create another round. Once verification is complete and no substantive concerns remain, the report can conclude **no outstanding material concerns**. Missing history or unanswered substantive questions remain visible. Full scope retains this conversation history, and a clean conclusion never automatically approves or merges a PR.

Use `review --pr 42 --full` or `review --bulk --full` to request full scope. First reviews, earlier reviews without a recorded range (no local record on this machine and no marker on GitHub), changed reviewer coverage/settings and unreliable history comparisons also use full review with an explanation. Proven rebase-only changes avoid another code review; a renewed request receives verification and an acknowledgment under existing posting approval.

Nothing is posted to a PR before you have seen it. cc-review first writes the review as a local draft and shows you a preview: the summary, every inline comment with its file and line, and any replies to earlier threads. You can approve it, ask for changes (reword a comment, drop one, or turn a request for changes into a plain comment), or skip it. What you approved is posted unchanged, and only if the PR head has not moved, the review is not already there, and nobody else has commented in the meantime. If the head moved or the review is already on the PR, nothing is posted and cc-review says so. If somebody commented, it shows you the new comments and asks whether to post anyway, skip, or re-run the review later. The same check runs before every approved thread reply or resolution. Bots do not count as somebody else; CI accounts that are regular GitHub users (for example `k8s-ci-robot`) can be added to `pr_posting.ignore_authors` in the config.

Every comment keeps the same structure (severity, why it matters, suggested fix, source), and a script checks each draft for it before the preview. The summary states plainly how the findings came about: whether you went through them one by one, which test commands the run executed, and that failure scenarios come from reading the code. It never claims a check that did not happen.

```
/review --spec specs/feature/spec.md
```

Cross-checks implementation against a specification file. The goal alignment agent verifies each functional requirement (FR-NNN) is implemented.

```
/review --no-fix --no-external
```

Skip the autonomous fix loop and external tool integration. Produces a report only.

```
/review --only security,gator
```

Dispatch only the named reviewers. Any discovered reviewer name works here and in `--no-<name>`.

**All review flags:**

| Flag | Description |
|------|-------------|
| `--pr <number>` | Review a specific PR's diff |
| `--full` | Force full PR scope, including already-reviewed bulk candidates; retains draft/filter exclusions |
| `--spec <path>` | Specification file for compliance checking |
| `--hints <path>` | Review hints file (default: `.cc-review/review-hints.md`) |
| `--output <path>` | Output report path (default: `./review-findings.md`) |
| `--config <path>` | Explicit config file |
| `--profile <name>` | Profile preset (`quick`, `thorough`, `ci`) |
| `--no-fix` | Skip autonomous fix loop |
| `--max-rounds <n>` | Maximum fix loop rounds (default: 3) |
| `--no-external` / `--external` | Disable or enable all command (external tool) reviewers |
| `--no-<reviewer>` | Skip one reviewer by name (for example `--no-codex`, `--no-test-quality`) |
| `--only <reviewer,...>` | Dispatch only the listed reviewers (overrides config, not preconditions) |
| `--no-meta-review` | Skip the skeptic/calibrator meta-review pass |
| `--sequential` | Run reviewers one at a time (default: parallel) |
| `--parallel` | Run reviewers in parallel (the default; accepted for compatibility) |
| `--bulk` | Review several PRs in one run (see Bulk Mode below) |
| `--all-open` | Bulk: select every open PR |
| `--search <query>` | Bulk: select the open PRs matching a GitHub search |
| `--limit <n>` | Bulk: at most this many PRs (default: 10) |
| `--unattended` | Bulk: no questions, apply the fixed policy |
| `--resume [<run-id>]` | Bulk: continue an unfinished run |

With `--pr` on a branch other than the PR's own, the PR is checked out into a separate worktree under `.cc-review/pr-worktrees/` and reviewed there, so your working tree stays as it is.

### PR Comment Triage

```
/triage
```

Fetches PR review threads, classifies them as bot or human, and handles each according to its triage profile. Triage can continue owned reviewer feedback on another author's PR as well as comments on your own PR. Reviewer triage verifies the current code and exact feedback thread, drafts a response for approval when needed, and never commits or pushes a code fix. Author triage retains its existing fix workflow.

```
/triage --pr 42
```

Triage comments on a specific PR.

Triage includes draft PRs. Ordinary bulk review skips drafts unless explicitly included. A PR may qualify for both actions, including in the inbox and bulk selection.

```
/triage --spec specs/feature/spec.md
```

Triage with spec context for assessing whether suggestions align with requirements.

**All triage flags:**

| Flag | Description |
|------|-------------|
| `--pr <number>` | Target PR number |
| `--spec <path>` | Specification file for context |
| `--no-coverage-fix` | Skip automatic coverage remediation |
| `--idea-inbox <path>` | File for capturing out-of-scope ideas |
| `--bulk`, `--search`, `--limit`, `--unattended`, `--resume` | Triage several of your PRs in one run (see Bulk Mode below) |

### Bulk Mode

```
/review --bulk
```

Reviews the open PRs that request your review, plus PRs you reviewed with cc-review that got new commits since. Each PR is analyzed in its own worktree, and at the end you get one table to decide per PR: post the review, apply the suggested fixes (your own PRs only), post a short "no findings" note, or skip. Reviews you chose to post are drafted first; you then see the previews one after another and approve, edit or skip each before anything is posted. You can stop during the previews and continue later with `--resume`.

```
/review --bulk --search 'label:needs-review' --limit 5
/review --bulk --all-open
```

Pick the PRs with a GitHub search, or take every open PR. Drafts and PRs already reviewed at their current head are skipped.

```
/triage --bulk
```

Triages open PRs with eligible author or reviewer-owned feedback. Author PRs keep the prepared-fix workflow. Reviewer triage prepares exact-thread replies and verified outcomes without branch changes; answers still requiring judgment remain pending. Before anything is pushed or posted, you see each PR's commit and every reply in full and approve, edit or skip it. Review and triage selections are independent.

```
/review --bulk --resume --unattended
```

Continues an unfinished run, or starts a new one, without asking anything. This is the form for scheduled jobs. Unattended reviews are posted as plain comments, no code is changed, and human comments in triage are left for you. Unattended reviews go through the same draft and check; a draft that still fails the check, or a PR whose conversation changed since analysis, is not posted and shows up as `withheld` under "Needs attention" for the next run.

Run state and reports live in `.cc-review/bulk/<run-id>/` (git-ignored); `state.md` shows the progress. See the [standalone guide](docs/extras/standalone-guide.md#bulk-review-and-triage) for the details.

Review and triage share exact verification evidence and avoid duplicate thread actions. Triage never advances the code-review baseline. Reports disclose scope, personal baseline, actual tool coverage, fallback reasons and incomplete work. A completed no-findings review can establish a baseline when approved and posted with completion evidence; incomplete or unposted work cannot. Command reviewers without delta support may still examine the full PR, with their findings subject to the same scope policy. See the [standalone guide](docs/extras/standalone-guide.md#follow-up-reviews) for details.

## Unattended CI

Run `cc-review:ci setup` in a target repository to install a pinned GitHub Actions
caller with your model credentials and bot identity. Automatic PR review, bot
comment triage, issue assessment, maintainer comment commands and bounded sweeps
share guarded publication policy and one item status surface. Use `status`,
`doctor`, `update` and `disable` to manage it. See [CI setup and policy](docs/CI.md).

Single-item `review --pr N --unattended`, `triage --pr N --unattended` and
`issue N --unattended` also apply the fixed unattended policy without questions.

## Configuration

Copy the template to your project or home directory:

```bash
# Project-level (takes precedence)
mkdir -p .cc-review
cp review/config/config-template.yml .cc-review/config.yml

# User-level (fallback)
mkdir -p ~/.cc-review
cp review/config/config-template.yml ~/.cc-review/config.yml
```

Resolution order: CLI flags > `--config` > `--profile` > project config (`.cc-review/config.yml`) > user config (`~/.cc-review/config.yml`) > built-in defaults > the reviewer's own `enabled` default.

### Posting mode

Every command that posts to GitHub runs in one of two posting modes. In **marker-free** mode (the default for local runs) the posted text carries no hidden markers; cc-review remembers its own work in a local record on your machine instead. In **markers** mode it adds one-line hidden markers where a later run reads them, so its state survives without local files. CI always uses markers.

Set the mode in `~/.cc-review/config.yml`, the user config only (a `posting` key in a project config or `--config` file is ignored with a warning: a checkout must not decide what is posted under your name):

```yaml
posting:
  mode: marker-free            # or: markers; default when unset: marker-free
  repositories:                # optional per target repository overrides, matched case-insensitively
    owner/name: markers
```

Override it for one run with `--markers` or `--no-markers` on any posting command (`review`, `triage`, `--bulk` variants, `issue`, `issue --bulk`, `issue --unattended`, `reply`). The precedence is flag, then repository override, then global setting, then the default; every posting run states its active mode and where it came from in its first line of output. Commands whose marker conversion is not delivered yet name the markers they still post on that line. `cc-review:init` asks which mode to use. See [docs/markers.md](docs/markers.md) for every marker and its reader.

The costs of marker-free mode: cc-review cannot recognize its own earlier work on another machine or after the local record is gone, so follow-up reviews cover the whole pull request again and say why; duplicate protection relies on the local record and on matching your own comments created since an attempt started, which leaves a small risk of a second post when a run on another machine meets an earlier post whose text was edited. When an interrupted attempt may have gone through and no matching post is found, an interactive run asks you and an unattended run skips the post and reports it. In marker mode the state survives on GitHub instead: a review ends with one hidden line that names its run and the reviewed range.

Local records live in `~/.local/state/cc-review/records/<host>/<owner>/<name>/<login>.json` (one file per repository and GitHub login, shared by every clone and worktree on the machine). cc-review never deletes or prunes them. Deleting a record yourself costs the recognition of earlier posts, assessments and reviews on that machine: runs fall back to markers and authorship, follow-up reviews cover everything, and duplicate protection for interrupted attempts is gone.

### Configuration options

```yaml
reviewers:                # one key per discovered reviewer; omit a key to use the reviewer's default
  correctness: true
  architecture: true
  security: true
  production: true
  test-quality: true
  goal-alignment: true
  coderabbit: true        # command reviewer (CodeRabbit CLI)
  copilot: false          # command reviewer (Copilot CLI)
  codex: true             # command reviewer (Codex CLI)
  greptile: false         # command reviewer (Greptile CLI, spends credits)
  gator: false            # opt-in principal-engineer reviewer

test:
  command: ""             # Auto-detected from Makefile/go.mod/package.json/pyproject.toml
  timeout_seconds: 300

triage:
  bot_profiles:
    - login: "coderabbitai[bot]"
      self_resolves: true
      auto_resolve: false
    - login: "copilot[bot]"
      self_resolves: false
      auto_resolve: true
  codecov:
    patch_threshold: 80
    auto_remediate: true

max_fix_rounds: 3
output:
  dir: "."
```

The legacy keys `agents.<name>` and `external_tools.<name>` are deprecated. They keep working for the migrated reviewers (`agents.test_quality` maps to `reviewers.test-quality`) and print a one-line warning pointing to the new key.

### Adding a reviewer

Create `.cc-review/reviewers/<name>.md` with a short frontmatter and a prompt body:

```markdown
---
name: accessibility
display_name: "Accessibility"
kind: prompt
category: accessibility
---
You are the ACCESSIBILITY REVIEW AGENT. ...
```

The reviewer is discovered on the next run, dispatched alongside the built-ins with the common preamble prepended, and shown in the console summary. Reviewers in `~/.cc-review/reviewers/` follow you across projects; a project reviewer with the same name as a bundled one replaces it. External tools are `kind: command` reviewers with `detect`, `invoke`, and an output format declaration. The full format is documented in [docs/extras/reviewer-plugins.md](docs/extras/reviewer-plugins.md).

### Review Hints

Create `.cc-review/review-hints.md` in your project root to provide project-specific patterns and context to all review agents. Use this for framework-specific behaviors, known edge cases, or architectural decisions that are not apparent from the code alone.

## Architecture

cc-review separates portable review logic from harness-specific wiring. The `review/` directory is a single distributable plugin that contains native manifests for all three major AI coding agent harnesses:

```
review/                  Plugin directory (distributable)
  .claude-plugin/        Claude Code plugin manifest
  .codex-plugin/         Codex plugin manifest
  skills/                Command shims (Claude Code and Codex)
  opencode/              OpenCode commands + install script
  core/                  Harness-agnostic review engine
    reviewers/           Bundled reviewer plugins (6 prompt, 4 command, gator)
    agents/              Shared preamble + meta-review critics (skeptic, calibrator)
    commands/            Command definitions (review.md, init.md, triage.md)
    scripts/             Shell utilities (reviewer discovery, config resolution, platform detection)
    schemas/             Finding and reviewer frontmatter schemas (JSON Schema)
  config/                Default configuration template and profiles

speckit/                 Optional spec-kit extension (separate distribution)
```

Each harness reads its own manifest and command directory. Command shims resolve the core directory at runtime and delegate to the core command files. Shims add no review logic; they translate between the harness's discovery mechanism and the core's interface.

### Reviewer Discovery

The review command holds no list of reviewers. `core/scripts/discover-reviewers.sh` scans three layers on every run and emits the reviewers to dispatch; `core/scripts/reviewer-runtime.sh` holds the helpers that apply enablement, CLI selection and tool detection to that list:

| Layer | Path | Precedence |
|-------|------|------------|
| project | `.cc-review/reviewers/` | highest |
| user | `~/.cc-review/reviewers/` | middle |
| bundled | `core/reviewers/` | lowest |

A higher layer replaces a lower one by name, except that a project reviewer edited by the change under review is ignored for that run, and a project `kind: command` reviewer runs nothing until you trust it in `~/.cc-review/trusted-reviewers` (see `docs/extras/reviewer-plugins.md`). Each reviewer is `kind: prompt` (dispatched as a fresh-context subagent with the common preamble prepended) or `kind: command` (an external tool run with a timeout and parsed per its declared output format). Preconditions (`requires: [pr]`, `binary:<name>`), detection results, and config enablement decide which reviewers run; every discovered reviewer appears in the console summary as completed, disabled, skipped, or failed.

### Bundled Reviewers

| Reviewer | Kind | Default | Scope |
|----------|------|---------|-------|
| Correctness | prompt | on | Bugs, logic errors, null safety, resource cleanup, concurrency |
| Architecture & Idioms | prompt | on | Dead code, complexity, duplication, naming, YAGNI, conventions |
| Security | prompt | on | Injection, secrets, auth, path traversal, deserialization, rate limiting |
| Production Readiness | prompt | on | Resource leaks, unbounded growth, error amplification, graceful shutdown |
| Test Quality | prompt | on | Coverage gaps, weak assertions, edge cases, spec-anchored validation |
| Goal Alignment | prompt | on (needs PR) | Need and fit of the PR description and linked issues, goal delivery verification, undeclared change detection, scope assessment |
| CodeRabbit | command | on | CodeRabbit CLI findings |
| Copilot | command | off | GitHub Copilot CLI findings |
| Codex | command | on | Codex CLI findings |
| Greptile | command | off | Greptile CLI findings (needs the repository connected to Greptile; each run spends credits) |
| Gator | prompt | off | Principal-engineer review (pragmatism, user empathy, security) with an evidence contract; ported from NVIDIA OpenShell |

All prompt reviewers share a common preamble that enforces anti-sycophancy, confidence scoring (minimum 70, or 50 for Critical), structured output, and spec awareness.

### Finding Schema

Every finding follows a structured schema (`core/schemas/finding.schema.json`) with severity levels (Critical, Important, Minor, Notable), confidence scores, file locations, and resolution tracking. Findings are deduplicated across reviewers before reporting; a reviewer's `severity_map` translates its native severities into this scheme.

### Gate Logic

- Critical + Important = 0: **GATE PASS**
- Critical + Important > 0: enter fix loop (or fail if `--no-fix`)
- Notable findings are informational and excluded from the gate check

## License

[MIT](LICENSE)
