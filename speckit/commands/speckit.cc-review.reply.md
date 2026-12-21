---
name: speckit.cc-review.reply
description: Draft and post one approved reply to an issue, Discussion, or PR conversation
---

# cc-review: Reply (spec-kit integration)

This user command works independently of ship mode and does not require a feature spec.

Resolve cc-review core from the installed cc-review plugin, then .cc-review/core, then ~/.cc-review/core. Verify commands/reply.md, scripts/reply.py, and templates/participant-voice.md. If missing, report “cc-review reply core not found; update or reinstall cc-review.”

Set CC_REVIEW_CORE_DIR to the resolved absolute directory in every shell block, except the reply.py commands, which use the literal absolute script path as the command describes. Read and execute commands/reply.md from that directory, preserving the invoking working directory and all user arguments.

Supported arguments: the target (issue#N, pr#N, discussion#N, or the item URL), --repo owner/name, --draft-file PATH, --since TIME, --markers, --no-markers, --unattended, --help, --intent TEXT (always last; everything after it is the intent). Do not inject --spec or other review/triage arguments. The script needs network access to the GitHub API; in a sandboxed harness, request network permission for its first run.

reply posts exactly one comment, and only after the user approves the full draft and its target. With --unattended it posts without approval under the fixed unattended policy in core reply.md, and the posted comment carries the Source disclosure line.
