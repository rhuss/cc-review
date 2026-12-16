# Quickstart: Validating Posted Marker Modes

Contracts: [posting-mode.md](contracts/posting-mode.md), [local-record.md](contracts/local-record.md), [posted-text.md](contracts/posted-text.md).

## Prerequisites

- `gh` authenticated, `yq` and `jq` on the PATH, Python 3.9+.
- A sandbox repository you own (called `<you>/<sandbox>` below) with one open issue.
- An issue in a public repository where you have read access only (called `<other>/<repo>#<n>`). Use one where a short, genuine reply is welcome, or create a second account's repository for the test.
- The plugin loaded from this worktree; run `/reload-plugins` after changing a command file.

## 1. Automated suites

```bash
bash tests/run.sh
python3 -B tests/test_posting_mode.py
python3 -B tests/test_local_record.py
```

Expected: all pass. `tests/run.sh` includes the first-line contract for every posting command and the `docs/markers.md` completeness check (SC-004).

## 2. Mode resolution (US2)

Run these with a throwaway home so your real configuration stays untouched:

```bash
export HOME="$(mktemp -d)"
python3 -B review/core/scripts/posting_mode.py resolve --repo rhuss/cc-review --command issue
```

Expected `header`: `Posting mode: marker-free (default).`

Then, one at a time:

| Change | Expected `header` |
|---|---|
| `~/.cc-review/config.yml` with `posting: {mode: markers}` | `Posting mode: markers (posting.mode in ~/.cc-review/config.yml).` |
| add `repositories: {rhuss/cc-review: marker-free}` under `posting` | `Posting mode: marker-free (setting for rhuss/cc-review in ~/.cc-review/config.yml).` |
| add `--markers` to the command | `Posting mode: markers (--markers for this run).` |
| set `mode: off` | exit 2, `Error: posting mode must be marker-free or markers (found 'off' ...)` |
| put `posting: {mode: markers}` into `.cc-review/config.yml` of a checkout and run from there | value ignored, warning line names the file |

With `--command review` and marker-free mode, the header continues with `This command still posts these markers: ...` until phase 3.

## 3. Marker-free issue reply on a project you do not maintain (US1, SC-002)

1. Run `/cc-review:issue https://github.com/<other>/<repo>/issues/<n>` with no posting configuration. The first line reads `Posting mode: marker-free (default).`
2. Accept **Post this reply with `reply`**. The approval shows only the reply and says nothing about hidden content.
3. After posting, compare:

```bash
gh api repos/<other>/<repo>/issues/comments/<id> --jq .body
```

Expected: exactly the approved reply. No `<details>`, no `<!--`.

4. Check the record: `python3 -B review/core/scripts/local_record.py show --repo <other>/<repo> --user <login>` lists the post and `assessments.<n>`.
5. Run `/cc-review:issue --bulk --repo <other>/<repo>` and confirm that issue `<n>` is skipped as already assessed, with the local record named as the reason (US1 scenario 2).

## 4. Marker mode (US3)

1. On `<you>/<sandbox>`, run `/cc-review:issue <issue url> --markers` and post through `reply`. The posted comment has the reply, a collapsed block with only the summary and the recommendation, and one last line `<!-- cc-review:assessment -->` (you are the owner, so the marker counts).
2. On `<other>/<repo>`, run the same with `--markers`. The comment has the collapsed block but no marker line (FR-019).

## 5. Interrupted bulk run (US1 scenario 3, SC-003)

Covered by `tests/test_issue_bulk.py` at three points: before the POST, after the POST before recording, and after recording. To try it live, start `/cc-review:issue --bulk --repo <you>/<sandbox>`, approve one reply, and stop the session right after the post appears on GitHub. Resume the run: it reports the comment as posted (text match since the attempt started) and does not post again.

## 6. Unattended and CI (US3 scenario 3, SC-007)

- `/cc-review:issue <sandbox issue> --unattended` in marker-free mode posts only the reply and the label: no `### cc-review CI` status comment, no `cc-review:ci-result` line.
- `python3 -B tests/test_ci.py` covers CI: marker mode regardless of settings, the step summary header, and the "posting settings are ignored in CI" note.

## 7. Setup (US2 scenario 4)

Run `/cc-review:init` in a scratch repository with a throwaway `HOME`. It asks "How should cc-review post on GitHub from your machine?" with both modes explained, and writes the answer to `~/.cc-review/config.yml` only.

## 8. Clean up

Delete the sandbox comments you posted. Remove the test record with `rm` on the path from `local_record.py show` if you used your real `HOME`.
