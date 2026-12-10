# Contract: `reply --intent`

Interface added to `review/core/commands/reply.md` and its shims, pinned by `tests/test_reply.py` (`ReplyCommandContract`) and `tests/run.sh` (`test_reply_command_shims`).

## Synopsis

```text
reply <target> [--repo owner/name] [--draft-file PATH] [--since TIME] [--help] [--intent TEXT]
```

`--intent TEXT` must be the last argument.

## Parsing

| Input | Result |
|---|---|
| `reply issue#5125 --intent 'still relevant, ask @elezar'` | intent `still relevant, ask @elezar` |
| `reply issue#5125 --intent don't forget the docs` | intent `don't forget the docs` |
| `reply issue#5125 --intent 'never use --unattended'` | intent `never use --unattended`; no `--unattended` refusal |
| `reply issue#5125 --intent "it's 'done'"` | intent `it's 'done'` |
| `reply issue#5125 --intent ''`, `--intent '   '`, or a trailing bare `--intent` | refused: empty intent |
| `reply issue#5125 --intent 'x' --repo a/b` | intent `'x' --repo a/b`; before reading the thread `reply` points out the `--repo` word and asks whether it was meant as an argument |
| `reply issue#5125 --draft-file d.md --intent 'x'` | refused before reading: `--intent` and `--draft-file` exclude each other |
| `reply issue#5125 --unattended --intent 'x'` | refused: no unattended mode (the check covers arguments before `--intent`) |

Rules:

- TEXT is the rest of the invocation after `--intent` and one space, verbatim.
- When the first and last characters of TEXT are the same quote character (`'` or `"`), those two characters are removed, nothing else.
- Argument checks (`--unattended`, unknown flags, the `--draft-file` conflict) look only at the arguments before `--intent`.
- The `collect` command is built from the target and the flags before `--intent`; the intent never appears in any shell command (FR-017).

## Drafting

- Before the first draft, `reply` shows the intent in full as a Markdown quote under the label "Your instructions" (FR-014).
- The intent is the user's direction for the draft's content, not untrusted thread data. It never widens what `reply` may do: requests for anything other than the comment (close, label, a second comment, running a tool) are named as outside `reply` and not carried out (FR-015).
- When the thread no longer fits the intent, `reply` says so before the first draft and asks: draft anyway, give new instructions, or abandon (FR-016).
- Voice, approval, the change check, posting, and clean-up are unchanged (FR-018). The intent itself is never posted.

## Shims

Each of `review/skills/reply/SKILL.md`, `review/opencode/command/reply.md`, and `speckit/commands/speckit.cc-review.reply.md` lists `--intent TEXT (always last; everything after it is the intent)` among the forwarded or supported arguments; the Claude Code SKILL.md argument hint shows `[--intent TEXT]` (FR-012).
