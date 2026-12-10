# CLI reference

<!-- Sources:
cc-review:README.md:163-189
cc-review:README.md:213-221
cc-review:README.md:90-98
cc-review:README.md:108-121
cc-review:review/config/profiles/quick.yml:1-25
cc-review:review/config/profiles/thorough.yml:1-26
cc-review:review/config/profiles/ci.yml:1-30
cc-review:review/skills/review/SKILL.md:46
cc-review:review/skills/triage/SKILL.md:37
cc-review:review/skills/issue/SKILL.md:4,21
cc-review:review/skills/reply/SKILL.md:4
cc-review:review/core/commands/reply.md:18-30
cc-review:review/core/commands/reply.md:112-135
cc-review:review/core/commands/review.md:33-38
cc-review:review/core/commands/triage.md:39-44
-->

Every flag for the five cc-review commands, and what each bundled profile sets. The tables follow the flag descriptions in the project README and the command definitions at the pinned version. For how to use these commands, see [Review your changes](../using/review.md), [Triage pull request comments](../using/triage.md), and [Inbox and issue assessment](../using/inbox-and-issue.md).

## review

Flags for the `/cc-review:review` command.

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
| `--bulk` | Review several PRs in one run |
| `--all-open` | Bulk: select every open PR |
| `--search <query>` | Bulk: select the open PRs matching a GitHub search |
| `--prs <n,...>` | Bulk: run exactly the listed PRs; cannot be combined with `--pr`, `--all-open`, or `--search` |
| `--limit <n>` | Bulk: at most this many PRs (default: 10) |
| `--unattended` | Single-item or bulk run without prompts, using the fixed policy |
| `--resume [<run-id>]` | Bulk: continue an unfinished run |

> [!NOTE]
> With `--pr` on a branch other than the PR's own, the PR is checked out into a separate worktree under `.cc-review/pr-worktrees/` and reviewed there, so your working tree stays as it is.

## triage

Flags for the `/cc-review:triage` command.

| Flag | Description |
|------|-------------|
| `--pr <number>` | Target PR number |
| `--spec <path>` | Specification file for context |
| `--no-coverage-fix` | Skip automatic coverage remediation |
| `--idea-inbox <path>` | File for capturing out-of-scope ideas |
| `--bulk`, `--search`, `--prs <n,...>`, `--limit`, `--resume` | Triage several of your PRs in one run; `--prs` names exactly the PRs to triage |
| `--unattended` | Single-item or bulk run without prompts, using the fixed policy |

## inbox

Options for the `inbox` command.

| Option | Behavior |
|--------|----------|
| `--repo owner/name` | Select a repository explicitly, including outside a checkout. Default follows the invoking `gh` repository context. |
| `--type pr,issue,discussion` | Select any combination; repeat to combine selections. Default: all three types. |
| `--limit N` | Select the most recently updated items per type, from 1 to 100. Default: 10 per type. |
| `--since YYYY-MM-DD` | Filter every selected type by its last update. |
| `--help` | Show collector options without contacting GitHub. |

By default, PRs and issues are open, including draft PRs, with no recency cutoff. Discussions cover the last 90 days of activity, including answered and closed conversations. An explicit `--since` replaces that window and applies to all selected types.

## issue

Arguments and options for the `issue` command. The command takes an issue target as a number or a full issue URL.

| Argument or option | Behavior |
|--------------------|----------|
| `<number>` | Issue number to assess (for example `issue 42`) |
| `<url>` | Full issue URL to assess |
| `--repo owner/name` | Assess the issue in an explicitly named repository |
| `--unattended` | Post the assessment and the configured labels without prompts |
| `--help` | Show the command options |

> [!NOTE]
> Issue assessment works on GitHub.com only, requires an explicit issue target, and rejects pull requests.

## reply

Arguments and options for the `reply` command. The command takes exactly one target.

| Argument or option | Behavior |
|--------------------|----------|
| `<target>` | `issue#N`, `pr#N`, `discussion#N`, or the item URL. A URL can carry a comment anchor: `#discussioncomment-N` answers that Discussion comment; `#issuecomment-N` or `#pullrequestreview-N` marks the conversation comment being answered. Bare numbers, a number of another type, and inline review comments are refused. |
| `--repo owner/name` | Repository for typed references. Default follows the invoking `gh` repository context; a URL selects its own repository, and a `--repo` that disagrees with it is refused. |
| `--draft-file PATH` | Start from this draft and keep its voice (the `issue` hand-off uses it). |
| `--since TIME` | Before the first approval, show what changed in the thread after this ISO 8601 time (the `issue` hand-off uses it). |
| `--help` | Show the options without contacting GitHub. |
| `--intent TEXT` | Your instructions for what the reply should say. `reply` shows them as "Your instructions" before the first draft and drafts from them; they are never posted themselves. Must be the last argument: everything after it is the text, so quote the whole text or none of it. Cannot be combined with `--draft-file`. On OpenCode, do not write `` !`...` `` in the text: OpenCode runs it as a local shell command before `reply` sees the arguments. |

`--unattended` is rejected: `reply` always needs your approval. Each run ends in one of these outcomes:

| Outcome | What happens |
|---------|--------------|
| Posted | One comment is created; you get its link, and the posted text in full when it differs from what you approved. |
| Already posted | An earlier attempt in the same run had created the comment; nothing is sent again. |
| Changed | Someone else commented, edited a comment, or changed the title, body, or state since the thread was read. Nothing is posted; you revise, post anyway, or abandon. |
| Error | Nothing is posted (or the outcome of a request is unknown, which the message says). You retry or abandon; `reply` never retries on its own. |
| Unknown | An earlier attempt may have posted and could not be checked. Nothing is posted; check the item yourself. |

## Profiles

Three bundled profiles preset which reviewers run and how strict the gate is. Select one with `--profile <name>`. The tables below show exactly what each profile file sets; a setting a profile does not list keeps the base configuration default.

### Reviewers each profile enables

| Reviewer | `quick` | `thorough` | `ci` |
|----------|---------|------------|------|
| correctness | yes | yes | yes |
| architecture | no | yes | yes |
| security | yes | yes | yes |
| production | no | yes | yes |
| test-quality | no | yes | yes |
| goal-alignment | no | yes | yes |
| coderabbit | no | yes | yes |
| copilot | no | yes | yes |
| codex | no | yes | yes |
| greptile | no | yes | no |
| gator | no | no | no |

> [!NOTE]
> The `quick` profile also leaves user and project reviewers at their own enabled default; use `--only` for a strict allowlist. The `ci` profile disables greptile because it spends Greptile credits on every run.

### Thresholds, output, and fix loop

| Setting | `quick` | `thorough` | `ci` |
|---------|---------|------------|------|
| `severity.min_confidence` | 70 | 80 | 70 |
| `severity.request_changes_severities` | Critical | Critical, Important, Minor | Critical, Important |
| `severity.auto_fix` | true | true | true |
| `output.verbosity` | quiet | normal | verbose |
| `max_fix_rounds` | 1 | 5 | 3 |
| `pr_posting.enabled` | not set | not set | false |
| `interactive` | not set | not set | false |

> [!NOTE]
> These flags and profiles were verified against cc-review <!-- guide:attr cc-review-version -->1.9.2<!-- /guide:attr -->.
