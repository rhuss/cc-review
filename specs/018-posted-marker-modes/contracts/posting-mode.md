# Contract: Posting Mode

## Settings

Only `~/.cc-review/config.yml` is read for these keys.

```yaml
posting:
  mode: marker-free            # or: markers. Default when absent: marker-free
  repositories:                # optional per target repository overrides
    rhuss/cc-review: markers
    ai-openshell/openshell: marker-free
```

- Repository keys are `owner/name`, compared case-insensitively with the target repository.
- `posting` in `.cc-review/config.yml` of the current git toplevel, or in the file a command received with `--config` (passed to the resolver as `--config PATH`), is ignored. The command prints, after its first line: `Warning: posting settings in <path> are ignored; set them in ~/.cc-review/config.yml.` The bundled profiles under `review/config/profiles/` never contain a `posting` key (a contract test pins this), so a profile cannot set the mode.
- An empty file, `posting:` with no value, or `repositories:` with no value counts as unset. Repository keys may contain dots (`socketio/socket.io`).

## Flags

Every posting command (`review`, `triage`, `review --bulk`, `triage --bulk`, `issue`, `issue --bulk`, `issue --unattended`, `reply`) accepts:

| Flag | Effect |
|---|---|
| `--markers` | marker mode for this run |
| `--no-markers` | marker-free mode for this run |

Both together is a usage error: `Error: use either --markers or --no-markers, not both.` A resumed bulk run keeps the mode recorded at its start (stored as `posting_mode` in the run options, because `issue_bulk.py` already uses `mode` for start or resume); `--markers` or `--no-markers` together with `--resume` is a usage error, like every other option on resume: `a resumed run keeps its recorded posting mode; remove --markers.` The resumed run prints the header of the recorded mode with the source `recorded at the start of this run`.

## Resolver CLI

```text
python3 -B <core>/scripts/posting_mode.py resolve --repo owner/name --command <name> [--markers | --no-markers] [--config PATH]
```

The resolver makes no network call and does not need `gh`. It calls `yq` only when `~/.cc-review/config.yml` (or the `--config` file) exists.

`<name>`: `review`, `triage`, `bulk`, `issue`, `issue-bulk`, `unattended-issue`, `reply`.

Standard output, one JSON line:

```json
{"mode":"marker-free","source":"default","repository":"ai-openshell/openshell","command":"issue","still_posts":[],"warnings":[],"header":"Posting mode: marker-free (default)."}
```

Exit codes: 0 resolved; 1 the user config exists but cannot be read (`Error: cannot read ~/.cc-review/config.yml: <reason>`, for example invalid YAML or `yq` not installed); 2 usage error or unknown value. On exit 1 or 2, standard error has one line and nothing is printed to standard output; the command stops before anything is posted. On exit 2:

```text
Error: posting mode must be marker-free or markers (found 'off' in posting.repositories["rhuss/cc-review"] of ~/.cc-review/config.yml).
Error: posting mode must be marker-free or markers (found 'yes' in posting.mode of ~/.cc-review/config.yml).
Error: posting.repositories key 'cc-review' is not owner/name (in ~/.cc-review/config.yml).
```

Python callers use `posting_mode.resolve(repository, command, flag=None, config=None)`, where `flag` is `"markers"`, `"marker-free"` or `None` and `config` is the `--config` path or `None`; it returns the same dict or raises `PostingModeError` (with `exit_code` 1 or 2) and the same message.

A resumed run prints its recorded mode with `posting_mode.py recorded --mode <mode> --repo owner/name --command <name>` (same JSON line, `source: recorded`; Python: `posting_mode.recorded(mode, repository, command)`).

## First line (FR-007, FR-025)

Each posting command prints `header` verbatim as its first line of output, before any other text, warning or question. To learn the target repository it may first make read-only lookups (for example `gh repo view`); a resolver error stops the command before anything is posted. The header follows these patterns:

| Source | Header |
|---|---|
| default | `Posting mode: marker-free (default).` |
| global | `Posting mode: <mode> (posting.mode in ~/.cc-review/config.yml).` |
| repository | `Posting mode: <mode> (setting for <owner/name> in ~/.cc-review/config.yml).` |
| flag | `Posting mode: <mode> (--markers for this run).` / `(--no-markers for this run).` |
| CI | `Posting mode: markers (CI always posts markers).` |
| resumed run | `Posting mode: <mode> (recorded at the start of this run).` |

`<mode>` is written `marker-free` or `markers`. When `still_posts` is not empty, the same line continues: ` This command still posts these markers: <name>, <name>.` For example:

```text
Posting mode: marker-free (default). This command still posts these markers: cc-review:run-id, cc-review-scope:v1, cc-review-incomplete:v1, cc-review-continuation:v1.
```

`still_posts` by phase (marker-free mode only):

| Command | After phase 1 | After phase 2 | After phase 3 |
|---|---|---|---|
| `review` | run-id, scope, incomplete, continuation, triage signature, activity | triage signature, activity (resolution and continuation replies) | none |
| `triage` | triage signature, deferred, activity, triage summary | same | none |
| `bulk` | all of the above | triage signature, deferred, activity, triage summary | none |
| `issue`, `issue-bulk`, `unattended-issue`, `reply` | none | none | none |

## CI (FR-003)

`ci.py` under `GITHUB_ACTIONS=true` uses marker mode, ignores a `--mode` argument, and writes the CI header to the step summary. When `.cc-review/ci.yml` (or the bundled copy) has a `posting` key, the summary adds: `posting settings are ignored in CI.`

## Setup question (FR-006)

`init` asks, as a single-select question with the current value preselected (default `marker-free`):

```text
How should cc-review post on GitHub from your machine?
- Marker-free (recommended): posts only what you approve, with no hidden lines; cc-review remembers its own work in a local record on this machine.
- Markers: adds one-line hidden markers so cc-review recognizes its own work from any machine; CI always uses this mode.
```

The answer is written to `posting.mode` in `~/.cc-review/config.yml` (created with mode 0600 when missing; other keys kept). `init` never writes `posting` into the project config.
