# Reply to a Conversation

Answer someone in a GitHub issue, Discussion, or pull request conversation, and post exactly one comment after the user approves it.

Resolve core from the installed plugin's core directory, or the path in .opencode/plugins/cc-review/.core-path when installed by install.sh, then .cc-review/core, then ~/.cc-review/core. Verify commands/reply.md, scripts/reply.py, and templates/participant-voice.md exist.

If no core is found, report “cc-review reply core not found; update or reinstall cc-review.”

Set CC_REVIEW_CORE_DIR to the resolved absolute path in every shell block, except the reply.py commands, which use the literal absolute script path as the command describes. Read and execute commands/reply.md, preserving the invoking working directory. Forward all arguments unchanged: the target (issue#N, pr#N, discussion#N, or the item URL), --repo owner/name, --draft-file PATH, --since TIME, --markers, --no-markers, --unattended, --help, --intent TEXT (always last; everything after it is the intent).

The script needs network access to the GitHub API; in a sandboxed harness, request network permission for its first run. reply posts only a draft the user approved, needs no checkout. With --unattended it posts without approval under the fixed unattended policy in commands/reply.md, and the posted comment carries the Source disclosure line.
