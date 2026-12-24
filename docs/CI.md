# Unattended GitHub Actions

Use `cc-review:ci setup` in the repository you want to automate. It generates a
small caller workflow and `.cc-review/ci.yml`, helps configure provider secrets,
labels and identity, then dispatches a smoke test once the workflow is available
on GitHub. `status`, `doctor`, `update` and `disable` manage the installation.

The integration runs in your repository with your model account. There is no
hosted cc-review service or shared API key. The reusable entry point is
`rhuss/cc-review/.github/workflows/cc-review-reusable.yml@<commit>`; setup pins both that
reference and its `integration_ref` input to the same immutable commit. Choose a
commit containing the new CI files. The prepare/finalize helper is `ci/action.yml`.

## Events and commands

Default events are PR opened/synchronized, a submitted bot review, issue
opened, new item comments, a six-hour sweep and manual dispatch. Follow-up PR
pushes select bot triage and review. When a bot reviewer (CodeRabbit, Greptile
and similar) submits a review on a same-repository PR, triage starts right away
instead of waiting for the next push or sweep (`triggers.bot_reviews`).
Automatic triage without open bot threads ends without a model run. `triggers` decides when automatic runs can start; `enabled: false` stops
everything. A manual dispatch with no number runs a bounded sweep; a number plus
operation targets one item. Fix is comment-only.

`operations` decides what runs, per operation:

| Mode | Automatic (new issue or PR, push, sweep) | `/cc-review <op>` comment or manual dispatch |
|---|---|---|
| `auto` | yes | yes |
| `on-demand` | no | yes |
| `off` | no | no; the request gets a "disabled" status |

```json
"operations": {"assess": "on-demand", "review": "on-demand", "triage": "auto", "fix": "on-demand", "help": "on-demand"}
```

`on-demand` suits issue assessments when automatic replies might put off new
reporters, and any operation whose token cost should be spent deliberately:
only users allowed by `command_permissions` (writers by default) can request it.
When `review` is `on-demand`, opening a PR adds a status row saying a review
is available with `/cc-review review`. This shows the integration is active
without spending a model run. `off` posts nothing.
`fix` and `help` are always on-demand. The default is `auto` for review, triage
and assess. Older configurations with boolean `commands` still load: `true`
keeps the default mode and `false` means `off`.

Supported whole-comment commands:

| Command | Target | Effect |
|---|---|---|
| `/cc-review review` | PR | One COMMENT review at the observed head with the assessment, inline findings, and fallback findings |
| `/cc-review triage` | PR | Reply to bot threads and resolve verified addressed concerns |
| `/cc-review assess` | Issue | Assessment reply and mapped triage labels |
| `/cc-review fix` | Same-repository PR | Propose file changes and push a child commit after policy checks. Replied inside a review thread, it fixes only that thread's concern |
| `/cc-review help` | Either | Show command help in the sticky status |

Current repository write, maintain or admin permission is required by default.
`command_permissions` may additionally allow read or triage permission for other
commands; fix always requires a writer. The runtime rechecks permission and the
original comment before publication. Shell suffixes, quoted examples and
multi-command comments do not run.

Commands work as top-level PR comments and as replies inside a review thread.
A thread reply needs the `pull_request_review_comment` trigger in the caller;
`cc-review:ci update` adds it to older callers. Thread replies on fork PRs are
ignored, because GitHub gives those runs no secrets. Only `fix` is scoped to
its thread; the other commands act on the whole PR wherever they are posted.

The bot reacts on the command comment:

| Reaction | Meaning |
|---|---|
| 👀 | Command picked up |
| 🚀 | Completed |
| 👍 | Already current or skipped; nothing to do |
| 😕 | Needs attention; the status comment has the reason |

## Unattended policy

Reviews use COMMENT, never approval or request changes. Reviews publish
regardless of other checks and state their status at review time. Fixes are
refused, before any model run, while checks are failed or pending. cc-review's
own jobs never count as checks. A reply or resolve that GitHub refuses on one
thread does not stop the others; the status names the failed threads, and the
run log has GitHub's message. Automatic triage touches third-party bot reviewer
threads only and leaves threads opened by the configured CI identity untouched;
a writer-requested `/cc-review triage` also covers the configured identity's
open threads. Human threads always appear under needs attention. Assessment
never closes or assigns issues.

The model proposes each actionable finding separately. The publisher validates
new-side diff anchors and puts up to 50 eligible findings inline in one review,
ordered by severity. Findings without a valid anchor, findings beyond that
limit, and findings with a fallback reason stay in the review body. A verified
open thread from an earlier cc-review review can be linked only when the thread
identity is unchanged, still open, authored by the configured identity, and
supported by literal current diff evidence; otherwise the finding remains
visible as a new inline or summary finding.

Fixes require a writer's explicit comment, an unchanged same-repository head and
successful existing checks. Changes are committed through the GitHub data API,
without executing project code; a non-force ref update rejects competing pushes.
Fix proposals are limited to existing regular, non-hidden files and bounded
content. Code tests are **not** executed by this entry point: reviewers must not
claim otherwise. A pushed fix runs the repository's ordinary CI; inspect those
checks before merging and request another fix or apply a manual change if they
fail. There is no automatic rollback or repeated fix loop. When the current
files already address the request (for example a repeated command on a fixed
thread), the fix ends as skipped with a reason and a +1 reaction, and nothing is
pushed.

A thread fix sees only its thread and that thread's file. After pushing, the bot
replies in each fixed thread with a link to the new commit, a one or two
sentence summary of the change and a hidden marker, and leaves the thread open: triage runs on the new head and resolves third-party bot threads it can
verify, while configured-CI threads stay untouched and human threads stay with the maintainer. A PR-wide `/cc-review fix`
skips resolved threads and threads that carry such a marker, works on the files
those remaining threads point to plus files named only by findings in the
latest review's summary (all changed files when there are none), and
marks the threads its change addresses. File contents are bounded by
`limits.fix_bytes` (default 200000), separately from `limits.diff_bytes`.

Single-item core commands also accept `--unattended`: `review --pr 7
--unattended`, `triage --pr 7 --unattended`, and `issue 42 --unattended`. Review
and triage reuse the bulk fixed policy on an explicit one-item selector. Issue
assessment uses the guarded assessment publisher and your authenticated posting
identity. Interactive invocations retain their draft/approval flows.

The CI analysis is proposal-only. It receives bounded diff/conversation evidence,
the bundled review perspectives or need/fit guidance, bounded default-branch
project guidance, and the unattended policy. Fix evidence additionally contains
the current contents of up to 20 changed regular files.
It has no GitHub token, question tool, shell, network or project execution.
Issue assessments additionally get read-only `Read`, `Grep` and `Glob`, confined
to the default-branch checkout (`--add-dir` plus `--permission-mode dontAsk`, so
any read outside it is denied), to check a reported bug against the code. Other
operations run without tools. The PR head is never checked out.
The deterministic publisher checks the structured proposal before any mutation.
When supplied evidence is insufficient to verify a fix or thread, it requests
maintainer attention. This intentionally limits conclusions to collected evidence.

Published text follows the [cc-prose](https://github.com/rhuss/cc-prose)
humanizer. The reusable workflow checks out cc-prose at a pinned commit and adds
its humanizer skill to the prompt as writing guidance (text only, never executed).
`prose: false` in `.cc-review/ci.yml` turns this off; without cc-prose the bundled
maintainer voice applies alone. Because guidance is not a guarantee, the publisher
also replaces any remaining em or en dash outside code with plain punctuation
(numeric ranges become a hyphen) before posting a review, assessment or thread
reply, and the status reason reports how many it replaced. Fix file contents are
never changed.

## Issue assessments

An assessment posts one comment in three layers, rendered by
`review/core/scripts/assessment.py` from the model's structured result:

1. A friendly reply to the reporter, visible to everyone.
2. A collapsed block for maintainers. Its title carries the verdict ("worth
   doing", "needs an example", "needs a maintainer decision", "not planned for
   now"), the kind and the impact. Inside: a short prose summary and the
   recommendation with its label.
3. One bare hidden line, `<!-- cc-review:assessment -->`, which lets later
   `issue --bulk` runs skip the issue.

```markdown
Thanks for writing this up so clearly! ...

<details>
<summary><b>Assessment:</b> worth doing · feature request · medium impact</summary>

A real gap, and the code confirms it: doctor reads the pinned commit but never
compares it with the latest release. The change is small.

| | |
|---|---|
| **Use case** | A maintainer runs `ci doctor` to check their CI installation. |
| **Why it matters** | A stale pin silently keeps every bug of its release. |

**Recommendation:** Pursue (`cc-review:pursue`). Small and bounded.
</details>
```

Replies follow the tone rules in the template: thanks first, no judgment of the
request or the person, examples asked for as an invitation, and a kind, plain
no with an alternative when declining.

The rules live in `review/core/templates/issue-assessment.md`. Without a
concrete, real-world example (for bugs: reproduction steps or a bug confirmed
in the code), the reply asks for one, severity and alternatives are left out,
and the recommendation cannot be Pursue. A bug counts as confirmed only when
the code shows it, cited with file and line. The label follows the
recommendation. The manual `issue` command renders the same format as its
draft and never posts.

## Forks and configuration trust

The workflow checks out only the default branch configuration and the pinned
cc-review integration. It never checks out a PR head. Automatic fork events
publish guidance to request review from a writer. An authorized `/cc-review
review` reads fork diff data through the API; it cannot execute fork code. Fork
triage and fixes are refused. Events authored by the configured bot are ignored.

A single updated bot status comment (heading `### cc-review CI`) shows a table
with one row per action: its result, when it was updated, and the run log.
Completed rows show a fixed outcome ("Assessment posted, labeled ...", "Review
posted", "2 bot threads answered, 1 resolved", "Fix pushed as ..." with a link to the commit); rows that
need attention show the reason and remedy. The model's reasoning goes to the
run's step summary only. A hidden marker in the same comment records
per-operation state.

The comment is posted as soon as an operation starts (a "Running" row) and is
edited in place afterwards. The status comment shows each action's result;
substantive review content lives in the PR review.
Only markers authored by the configured identity are trusted. Completion is
keyed to the review head, triage head/thread activity, or issue body/conversation.
Self-authored status/result updates do not invalidate their own evidence.
Publication markers recover a review/reply posted before a later step failed.
A triage reply ends with one hidden line that names its result and its thread;
fix commit messages carry none.
All entry points use the same per-item concurrency group. Active/current complete
operations are skipped by sweeps; abandoned running markers expire after the
configured timeout plus five minutes. GitHub Actions may coalesce pending jobs
in a concurrency group; later sweeps recover unfinished operations.

Before submitting and before any fallback submission, the publisher rechecks
that the PR is open and still has the analyzed head. If a review submission
response is uncertain, it reconciles against existing reviews before
considering another write; a matching review makes the retry a success. Only a
GitHub response that explicitly identifies an invalid inline comment anchor
permits one new submission. Identified findings move to the review body while
unaffected inline findings stay inline. A generic rejection or an unconfirmed
response remains retryable rather than posting twice.

## Public repositories: allow `pull_request_target`

PR events reach the workflow through `pull_request_target`, which runs the
default-branch workflow with access to secrets. From 2026-12-02 GitHub blocks
this trigger on public repositories unless an Actions event policy allows it.
Until then, runs show a "Workflow execution policy warning (evaluate mode)"
annotation. Private and internal repositories are not affected.

To keep automatic PR reviews working, a repository admin (or organization owner)
creates a policy under **Settings > Actions > Policies > New actions policy**.
The workflow file itself does not change.

- **Enforcement status:** Active.
- **Target workflows:** Add target > path `cc-review.yml`, so other workflows
  keep the default block.
- **Restrict events:** checked. Allowed events is an allowlist for the targeted
  workflow, so add every trigger in the caller's `on:` block, not only
  `pull_request_target`. For the default caller that is `pull_request_target`,
  `issues`, `issue_comment`, `pull_request_review`,
  `pull_request_review_comment`, `schedule` and `workflow_dispatch`. A trigger
  you leave out stops firing for cc-review.
- **Restrict actors** and **Require lockfile:** unchecked.

After saving, trigger a run (push to a PR or `gh workflow run cc-review.yml`).
If the "Workflow execution policy" annotation is gone, the policy matches.

See GitHub's [Securely using pull_request_target](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target).

## Identity

`GITHUB_TOKEN` is the simplest setup. Keep `identity.bot_login:
github-actions[bot]`. The caller requests contents/issues/pull-requests write and
checks/actions read. Organization policy must permit these workflow permissions.
GITHUB_TOKEN writes generally do not trigger new workflows; use a GitHub App if
fix pushes must trigger ordinary CI.

A named GitHub App is recommended for a reusable bot identity across repositories.
Setup generates a manifest with scoped permissions. GitHub's browser registration
and installation approvals remain user steps. The one-time manifest code is
exchanged privately; only the App ID (repository variable CC_REVIEW_APP_ID) and
private key (CC_REVIEW_APP_PRIVATE_KEY secret) are retained. Set bot_login to the
App slug plus `[bot]`. The manifest cannot set a logo; setup points you to
`review/core/assets/cc-review-app.png` to upload under the App's "Display
information" settings. The selection and worker jobs request repository-scoped
installation tokens, with contents read except during an authorized fix, so
reactions, status and replies all come from the App. Doctor can verify installation
access with a freshly minted token in CC_REVIEW_APP_TOKEN; request the workflow's
permissions during minting to verify the App grant. Never put keys/tokens in chat,
source or command arguments.

## Model providers

Set `model` to the provider's model identifier and `provider` to the selected path.
The generated caller passes the following names through to the pinned
[claude-code-action base action](https://github.com/anthropics/claude-code-action/tree/d5f7970ae232b6039636a16ea7f251e58e814f38/base-action).

| Provider | Secrets | Repository variables |
|---|---|---|
| `anthropic` | ANTHROPIC_API_KEY | none |
| `gateway` | ANTHROPIC_API_KEY | CC_REVIEW_ANTHROPIC_BASE_URL |

`gateway` sends the same API key to an Anthropic-compatible endpoint (for example
an internal model gateway). Earlier versions also offered `oauth`, `federation`,
`bedrock` and `vertex`; a configuration that still names one of them fails with a
message pointing to these two. Their workflow inputs stay declared but are
ignored, so older callers keep validating after `ci update`.

Supply secrets with `gh secret set` using stdin or a private local file. Doctor
reads secret names only. Provider values never enter item snapshots or prompts.

An optional `resolve_token` secret holds a fine-grained PAT with pull requests
read/write on the repository. App installation tokens can answer review
threads but GitHub refuses their `resolveReviewThread` mutation, so the
finish step falls back to this token when a triage proposes resolutions;
without it, a refused resolve is reported for a maintainer to do manually.
Store it as `CC_REVIEW_RESOLVE_TOKEN` with `gh secret set` and forward it in
the caller workflow's `secrets:` block:

```yaml
    secrets:
      resolve_token: ${{ secrets.CC_REVIEW_RESOLVE_TOKEN }}
```

The template `ci.py setup` writes already forwards it. Rotate the token by
generating a new PAT and overwriting the secret; nothing else changes.

## Limits and failures

Defaults: 10 sweep items, 30 model turns, 15 model minutes per item and 100,000 diff
bytes. Config validation bounds these to 100 items, 100 turns, 60 minutes and
1,000,000 diff bytes. A sweep's processed-item limit is separate from the bounded
API scan. Oversized, missing-patch or truncated evidence is withheld. No prompt
or permission request can suspend an item: a missing/malformed structured outcome,
model timeout or denied operation becomes needs attention with a remedy. An API
outage that prevents status publication is visible as a failing workflow and step
summary; inspect the run and retry. Manual cancellation may leave a running marker
until its expiry.

Common remedies:

- Fix refused for failed/pending checks: fix or wait for those checks, then rerun `/cc-review fix`.
- Changed head/conversation: rerun against current evidence.
- Missing credentials, labels or permissions: run `cc-review:ci doctor` and follow
  its specific setting/secret/grant instructions.
- Human threads or insufficient current-code evidence: inspect and handle them
  as a maintainer.
- Fork event: have a writer post `/cc-review review`.
- Model/tool/result failure: inspect the linked run and retry; raise a bounded
  resource setting only when the item requires it.

Status/doctor show recent runs and attention markers from the latest 30 open
items. Disable sets enabled false; `disable --remove` removes only managed
workflow/config/manifest files. Labels, secrets and App installations remain for
the owner to revoke if desired.

## Validation

`python3 -B tests/test_ci.py` exercises routing, provenance, freshness, publisher
restrictions, replay and installation using offline fixtures. `make test` runs
the repository suite, `make validate` checks manifests, and actionlint checks the
reusable workflow and generated caller. Paid provider execution, browser App
registration and installation access require a real configured repository; the
setup smoke dispatch reports what it actually tested.
