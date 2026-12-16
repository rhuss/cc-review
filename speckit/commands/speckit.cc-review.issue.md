---
name: speckit.cc-review.issue
description: Assess initial issues for concrete need and project fit
---

# cc-review: Assess an Issue

This user command works independently of ship mode and does not require a feature spec.

Resolve core from the installed cc-review plugin, then .cc-review/core, then ~/.cc-review/core. Verify commands/issue.md, scripts/assess_issue.py, templates/need-and-fit.md, and templates/maintainer-voice.md. If missing, report “cc-review issue core not found; update or reinstall cc-review.”

Set CC_REVIEW_CORE_DIR to the resolved absolute directory in every shell block, except the collector command, which uses the literal absolute script path as the command describes. Read and execute commands/issue.md from that directory, preserving the invoking working directory and all user arguments.

Supported arguments: issue number or URL, --repo owner/name, --markers, --no-markers, --help. Do not inject --spec or other review/triage arguments. The output is an assessment and draft reply, which interactive mode can hand to reply for posting after the maintainer approves; implementation is a separate action.

Forward `--unattended` unchanged for single items and bulk flows; the shared core policy owns all unattended defaults.
