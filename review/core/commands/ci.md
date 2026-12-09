# Manage cc-review CI

Resolve `CC_REVIEW_CORE_DIR` as the shim describes. This command manages the
invoking target repository; it does not enable CI in cc-review's source checkout
unless that is the user's selected target. Pass arguments as individual quoted
words, never eval generated shell. Use `ci.py --help` for helper syntax.

## Asking the User

Whenever this command asks the user to choose between named answers (for example **Approve**, **Edit**, **Skip**, **Stop (resume later)**, or a confirmation), ask with your harness's question tool (Claude Code: `AskUserQuestion`), so the user picks from a selection instead of typing an answer. Only when the harness has no question tool, list the same choices in plain text and end the turn.
- Text the user reads before choosing (a table, a briefing, a preview, a draft) goes in a message of its own. Make at least one tool call after it, for example re-reading the state the question is about, then ask. A question dialog collapses text streamed in the same message, so that text must already be in the transcript.
- Each question stands on its own: name the PR, issue or item it is about, because the dialog can hide what came before.
- Use the choice names this command gives as option labels, each with a one-line description. When the command proposes or recommends a choice, put it first and append "(Recommended)" to its label.
- An answer in the user's own words (an edit described in plain words, item numbers, a custom value) comes through the tool's free-text answer (Claude Code: Other).
- Claude Code allows two to four options per question and up to four questions per call; a step with more choices splits them across questions.

## Inputs

`ci setup|status|update|disable|doctor [--repo owner/name] [--ref COMMIT] [--remove]`

Infer the repository from authenticated `gh repo view --json nameWithOwner` when
not explicit. Require a matching local checkout before writing files. `setup`
is interactive configuration; CI item execution is always headless. Reuse any
preferences and authorization already supplied by the user.

## Setup

1. Inspect existing `.github/workflows/cc-review.yml` and `.cc-review/ci.yml`.
   Choose an immutable 40-character cc-review commit containing the CI workflow,
   preferably the latest released CI version; verify it with GitHub API. Never
   use a moving tag/main as the generated pin. The helper refuses unmanaged
   workflow replacement and preserves existing valid config.
2. Collect missing choices: provider/model, enabled triggers, operation modes (`auto`, `on-demand` or `off` per operation; ask whether new issues and PRs should be assessed and reviewed automatically or only on request), identity
   (named GitHub App recommended, GITHUB_TOKEN fallback), existing label mapping,
   resource limits. Explain the fixed policy in `commands/unattended.md`.
   Run `python3 <core>/scripts/ci.py setup --root <target> --ref <commit>`.
   Adjust generated JSON-compatible YAML with validated chosen settings. The
   source helper default config is `review/config/ci.yml`.
3. Provision provider credentials without displaying values: `gh secret set
   ANTHROPIC_API_KEY --repo <repo>`; use stdin from the user or a private local
   file. Never put secrets in arguments, config, chat, commits or logs. Supported
   providers are `anthropic` and `gateway`; gateway also needs the repository
   variable CC_REVIEW_ANTHROPIC_BASE_URL.
4. For GITHUB_TOKEN keep bot_login `github-actions[bot]`. For App identity use
   `.cc-review/github-app-manifest.json`: set a unique App name and owner URL,
   submit its JSON as the `manifest` form field to GitHub's App registration
   page (`https://github.com/settings/apps/new` or the organization's settings).
   This requires the user's browser approval; never claim it happened silently.
   The manifest redirects with a one-use `code` to localhost:8765; have the user
   provide that code or receive it with a local callback. Exchange through
   `POST /app-manifests/{code}/conversions`. Capture output only into a private
   chmod-600 temporary file. Read App ID/slug from it, pipe its pem field directly
   to `gh secret set CC_REVIEW_APP_PRIVATE_KEY`, set repository variable
   CC_REVIEW_APP_ID, and set bot_login to `<slug>[bot]`. Delete private output
   immediately. Ask the user to complete GitHub's installation page and select
   the target repository, then continue setup. Never commit the private key.
   Offer the App avatar: GitHub's manifest cannot set a logo, so show the
   absolute path of `<core>/assets/cc-review-app.png` and the App's settings
   page (`https://github.com/settings/apps/<slug>`, or
   `https://github.com/organizations/<org>/settings/apps/<slug>` for an
   organization App) and ask the user to upload it under "Display
   information". This is optional; never claim the upload happened.
5. Inspect existing labels. Preserve the repository's scheme using config label
   mappings. Create only missing configured labels via `gh label create` with
   neutral descriptions; never rename/delete unrelated labels.
6. Check visibility with `gh repo view --json visibility`. For a public
   repository, explain that from 2026-12-02 GitHub blocks `pull_request_target`
   on public repositories without an Actions event policy that allows it, which
   stops automatic PR events. Ask the user to create a policy under Settings >
   Actions > Policies > New actions policy: Enforcement status Active; Target
   workflows via Add target > path `cc-review.yml`; check Restrict events and add
   every event key from the generated caller's `on:` block (by default
   `pull_request_target`, `issues`, `issue_comment`, `pull_request_review`,
   `pull_request_review_comment`, `schedule`, `workflow_dispatch`). Allowed
   events is an allowlist, so an omitted trigger stops firing for this workflow.
   Leave Restrict actors and Require lockfile unchecked. This is a browser step;
   never claim it happened. A remaining "Workflow execution policy" annotation
   on the next run means the policy does not match.
7. Review/commit/push generated files within the user's authorized setup scope.
   Run `gh workflow run cc-review.yml --repo <repo>` after the workflow is on
   the default branch (or use an explicitly selected --ref for a test branch).
   Find the exact dispatched run, watch it with `gh run watch --exit-status`,
   inspect its summary and report pass/failure with a link. A successful empty
   sweep proves wiring only; dispatch an agreed existing item number + help to
   verify status publication, then a disposable PR/issue for a paid model smoke
   test when authorized. Never claim unexecuted smoke tests passed.

## Status

Run `ci.py status --root <target> --repo <repo>`. Present enabled triggers and
commands, identity, model/provider, immutable ref, recent run URLs/conclusions,
and attention items. Report the attention scan scope (latest 30 open items).
Read-only status never changes config or posts comments.

## Doctor

Run `ci.py doctor --root <target> --repo <repo>`. It validates config, consistent
pins, secret names (never values), provider variables, labels, recent runs and
remote plugin version. Explain every failure and the next action. Inspect caller
permissions: issues/pull-requests write, checks/actions read, contents write for
fixes; repository/org policy may restrict these.
For a public repository, remind the owner that `pull_request_target` needs an
explicit Actions event policy (see setup step 6); doctor cannot read it.
For an App, verify installation access with a freshly minted installation token
(scoped to this repository and required permissions) in CC_REVIEW_APP_TOKEN, then
run doctor again. Minting must request exactly the permissions the workflow uses;
a token mint failure identifies missing installation/grants. Check the latest
workflow's App-token step and test dispatch, rather than inventing effective
permissions from a username. Delete local token/key material afterwards.

## Update

Resolve a new immutable integration commit. Run `ci.py update --root <target>
--ref <commit>`. The helper updates both pins while retaining caller additions
and config settings. Unsupported config schema stops with an explicit migration
message; do not reset user settings to defaults. Re-run doctor and an authorized
smoke dispatch after committing/pushing.

## Disable

`ci.py disable --root <target>` sets enabled false, preventing all events,
commands, dispatches and sweeps after commit/push. With explicit `--remove`,
remove only managed workflow/config/manifest files. Keep unrelated files, labels,
secrets and App installations; explain how the owner can revoke those separately.
Report pending/running workflow runs and offer cancellation only if requested.
