---
name: reply
description: Use when the user wants to answer someone in a GitHub issue, Discussion, or pull request conversation; drafts the reply in their voice and posts exactly one comment after they approve it, or unattended under a fixed policy
argument-hint: "<issue#N|pr#N|discussion#N|URL> [--repo owner/name] [--markers|--no-markers] [--unattended] [--intent TEXT]"
---

# Reply to a Conversation

Resolve cc-review core in order:

1. The installed plugin's core directory (relative to the plugin root).
2. .cc-review/core in the invoking project.
3. ~/.cc-review/core.

Use the first directory containing commands/reply.md, scripts/reply.py, and templates/participant-voice.md. If none exists, report “cc-review reply core not found; update or reinstall cc-review.”

Set CC_REVIEW_CORE_DIR to that absolute directory in every shell block, except the reply.py commands, which use the literal absolute script path as the command describes. Read and execute commands/reply.md, preserving the invoking working directory and forwarding all user arguments unchanged: the target (issue#N, pr#N, discussion#N, or the item URL), --repo owner/name, --draft-file PATH, --since TIME, --markers, --no-markers, --unattended, --help, --intent TEXT (always last; everything after it is the intent).

The script needs network access to the GitHub API. In a sandboxed harness, request network permission for its first run, as commands/reply.md describes.

reply posts exactly one comment, and only after the user approves the full draft and the target it names. It needs no checkout. With --unattended it posts without approval under the fixed unattended policy in commands/reply.md, and the posted comment carries the Source disclosure line.
