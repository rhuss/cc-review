---
name: speckit.cc-review.inbox
description: Read-only personal repository inbox for PRs, issues, and Discussions
---

# cc-review: Inbox (spec-kit integration)

This user command works independently of ship mode and does not require a feature spec.

Resolve cc-review core from the installed cc-review plugin, then .cc-review/core, then ~/.cc-review/core. Verify commands/inbox.md and scripts/inbox.py. If missing, report “cc-review inbox core not found; update or reinstall cc-review.”

Set CC_REVIEW_CORE_DIR to the resolved absolute directory in every shell block, except the collector command, which uses the literal absolute script path as the command describes. Read and execute commands/inbox.md from that directory, preserving the invoking working directory and all user arguments.

Supported arguments: --repo owner/name, repeatable --type pr,issue,discussion, --limit N, --since YYYY-MM-DD, --auto, --unattended, --help. Do not inject --spec or other review/triage arguments.

The report is read-only by default and never acts on its own. After it, core inbox.md may offer an opt-in guided tour of the attention items and, only on the user's explicit choice, hand off to the existing review, triage, issue, or bulk command (inside a local checkout) or to reply, which posts only a reply the user approved and needs no checkout. With --auto or --unattended, core inbox.md instead builds a plan from the report's own assessments and hands off after one confirmation (--auto) or with no human (--unattended, unattended hand-offs).
