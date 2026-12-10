# Research: Tour Follow-up Notes and Reply Intent

## R1. Where `--intent` is parsed

- **Decision**: In the `reply.md` prompt only. The agent splits the invocation at the first ` --intent ` token; everything before it is checked as today (target, `--repo`, `--draft-file`, `--since`, `--help`, the `--unattended` refusal, unknown flags), everything after it is the intent. The `collect` command is built only from the part before `--intent`.
- **Rationale**: FR-017 forbids passing the intent to a shell command or script. `reply.py` never needs it: drafting happens in the prompt. Keeping it out of the command line also avoids shell quoting of user text.
- **Alternatives considered**: An `--intent` option in `reply.py` (rejected: the script would carry text it never uses, and the text would travel through a shell command); an intent file in the run directory (rejected: `inbox` may not write files, FR-007).

## R2. Quote handling

- **Decision**: `--intent` is always last and takes the rest of the invocation verbatim. When the first and last characters are the same quote character, those two are removed. The tour always writes `--intent '<note>'`.
- **Rationale**: Harnesses pass a command's arguments to the agent as one raw string, and the agent splits them. Taking the rest verbatim makes apostrophes, double quotes, and flag-like words safe without an escaping rule. Removing one enclosing pair keeps the documented `--intent '...'` form working for direct use.
- **Alternatives considered**: POSIX `'\''` escaping (rejected by the user after spec review: error-prone in a prompt and in a printed command).

## R3. Where the note rules live in `inbox.md`

- **Decision**: A new subsection "6e. Notes" after 6d holds the capture, parsing, lifecycle, verbatim, and display rules (FR-001 to FR-008). "Asking during the tour", 6c, 6d, and 7 reference it with short sentences.
- **Rationale**: The rules are used by several steps; one place avoids drift. The existing step numbers 6a to 6d stay stable for the tests and docs that cite them.
- **Alternatives considered**: Inline rules in each step (rejected: repetition, and the tests would have to pin the same rule several times).

## R4. How the per-item question announces notes

- **Decision**: The question text ends with a short hint, for example "#5858 (relay agent OTLP logs): which actions should I record? You can add a one-line note through Other." Harnesses without a free-text answer get the plain-text form "or tell me a one-line note".
- **Rationale**: Claude Code allows at most four options per question, and the pull request question already uses four (Triage, Review, Reply, Skip). A fifth "Add a note" option does not fit, and a note is not an action anyway.
- **Alternatives considered**: A note mention in the Skip option's description (rejected: the note applies to every option, not only Skip).

## R5. Where the "Follow-ups" checklist is emitted

- **Decision**: In step 7 (Clean Up), as the closing part of the run's final message, for every exit path that had a tour: the tour completed, the user declined the next batch, or a batch launched a bulk run or issue assessment. Step 6d's fresh-context recommendation moves after the checklist and says to copy the follow-ups first.
- **Rationale**: Step 7 runs at the true end of every path, so one rule covers all exits. FR-006 requires that only the clear recommendation may follow the checklist.
- **Alternatives considered**: Emitting the list at the end of each batch (rejected: notes of later batches would be split across messages, and FR-006 asks for one list covering the run).

## R6. Reply outcomes in the checklist

- **Decision**: The tour maps each reply hand-off's final outcome, as `reply` reports it in the same conversation, to the checklist: posted (not listed), abandoned, refused, failed, `unknown` / `busy` / `pending` / lost output then Stop ("unknown, check the item"), not run (batch cancelled), printed (degradation).
- **Rationale**: `reply` already ends every run with the link to the posted comment or with what was not posted and why (reply.md step 6), so the outcome is in the conversation.
- **Alternatives considered**: A machine-readable outcome from `reply` (rejected: `inbox` keeps no context of the launched command beyond what the conversation shows, and the feature needs no script change).

## R7. Testing approach

- **Decision**: String-contract tests, as for the existing tour and `reply` rules: a `TourNotesContract` class in `tests/test_inbox_report.py`, new assertions in `ReplyCommandContract` in `tests/test_reply.py`, and an `--intent` check per shim in `tests/run.sh`.
- **Rationale**: Both commands are prompts; their behavior is pinned by the phrases the prompt must keep. The existing tests show the pattern (for example `test_reply_handoff_uses_target_identity`).
- **Alternatives considered**: An executable parser for answers (rejected: the agent, not a script, reads the answer; adding a script would add a file write path to `inbox`). The general weakness of prompt-only guarantees is tracked in the idea inbox (`prompt-only-guarantees`).

## R8. Documentation and guide anchors

- **Decision**: Update the prose in `README.md`, `docs/guide/docs/using/inbox-and-issue.md`, and `docs/guide/docs/reference/cli.md`. Leave the guide's source anchors and `docs/guide/baseline.yaml` to the guide's own drift workflow (`/guide:evolve`).
- **Rationale**: The anchors record which source lines a page was verified against; refreshing them is the guide workflow's job and needs its review step.
- **Alternatives considered**: Hand-editing the anchor line ranges (rejected: bypasses the guide's verification).

## R9. Existing tests that pin current wording

- **Decision**: Keep these phrases in `inbox.md`: "`reply <item url>` with the item's collected `url`", "replies run first, one at a time", "A reply that does not post does not stop the batch", "the tour ends with this batch", "recommend continuing from a fresh context", "run `inbox` again", "only launched actions were replies", "`inbox` adds no write authority of its own". The sentence "Hand over only the target's identity and never draft text" changes (FR-011); no test pins it.
- **Rationale**: The amendment must not break the spec 012 and spec 015 contract tests.
