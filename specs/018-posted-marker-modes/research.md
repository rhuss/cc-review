# Research: Posted Marker Modes

All paths are relative to `review/core/` unless they start with `tests/`, `docs/` or `review/`.

## R1. Configuration names and location

- **Decision**: one setting `posting.mode` with the values `marker-free` and `markers`; a per-repository map `posting.repositories` keyed by `owner/name` (matched case-insensitively) with the same values; per-run flags `--markers` and `--no-markers`. All posting keys are read only from the user config `~/.cc-review/config.yml`. A `posting` key in the project config (`.cc-review/config.yml`) or a `--config` file is ignored, and the run prints a one-line warning naming the file and the user config; the bundled profiles carry no `posting` key.
- **Rationale**: the mode decides what is posted under the user's name, so a file inside someone else's checkout must not decide it, and `issue` and `reply` often target a repository other than the checkout they run from. `on`/`off` values were rejected because YAML 1.1 readers turn them into booleans. The README's general resolution order (CLI flags > `--config` > `--profile` > project > user > defaults) stays for every other key.
- **Alternatives considered**: a list of `{repo, mode}` entries (works with `resolve-config.sh`'s key syntax, which forbids `/` in a segment, but is harder to read; the resolver reads the map with `yq` directly, so the restriction does not apply); one value flag `--posting-mode <value>` (longer, and every other boolean option uses a `--x`/`--no-x` pair).

## R2. Mode resolver and the first line

- **Decision**: a new `scripts/posting_mode.py` (stdlib plus `yq`, like `ci.py load_config`) with a `resolve` subcommand: `--repo owner/name`, `--command <name>`, optional `--markers`/`--no-markers`. It prints one JSON line: `mode`, `source` (`flag`, `repository`, `global`, `default`), `still_posts` (markers an unconverted command still posts in marker-free mode) and `header`, the exact first line the command prints, for example `Posting mode: marker-free (default).` or `Posting mode: markers (repository setting for rhuss/cc-review in ~/.cc-review/config.yml).` An unknown value exits 2 with `Error: posting mode must be marker-free or markers (found '<value>' in <where>).` before any network call. Python scripts import the same module.
- **Rationale**: one resolver, one header wording, testable without a model. Commands print `header` verbatim as their first line (FR-007); scripts that post receive the resolved mode as an argument and record it, so a resumed bulk run keeps the mode it started with.
- **Conversion table**: `still_posts` comes from a constant in `posting_mode.py` that each phase shrinks: phase 1 leaves `review` (run-id, scope, incomplete, continuation), `triage` (triage signature, activity, summary) and `bulk` (both sets). Phase 3 empties it.

## R3. Local record store

- **Decision**: one JSON document per target repository and GitHub login at `${XDG_STATE_HOME:-~/.local/state}/cc-review/records/<host>/<owner>/<name>/<login>.json` (directories 0700, file 0600; override `CC_REVIEW_RECORD_FILE` for tests), written under `fcntl.flock` on `<file>.lock` with mkstemp, fsync and `os.replace`, the same pattern as `reviewer_activity.py` and `run_state.py`. A new `scripts/local_record.py` offers an import API and a CLI. A file that fails to parse or fails schema validation is treated as missing: the run says so and, on its next write, moves the damaged file aside as `<file>.damaged-<UTC timestamp>` instead of overwriting it. Nothing is pruned (FR-009a).
- **Rationale**: the layout mirrors the existing reviewer-activity cache, so every clone, worktree and checkout-less run shares one record per repository (clarification 1). Keying by login keeps two GitHub accounts on one machine apart.
- **Alternatives considered**: an append-only JSONL ledger (crash-friendly, but a torn last line needs its own recovery rule and FR-009 asks for "damaged means missing"); beads (a git-backed agent issue tracker that lives in a `.beads/` directory inside the project repository, which would put a trace into upstream checkouts and add a binary dependency for every user; its main extra, git sync between machines, is a non-goal); records inside the run directories (lost after a run, not shared).

## R4. Duplicate protection

- **Decision**: every local post goes through the same three steps of `local_record.py`: `begin` writes an attempt (item, surface, SHA-256 of the exact body, `started_at`, command, run id) before the network call; `finish` turns it into a post entry with the URL or id; a leftover attempt on the next run is settled by a text match against the user's own comments, reviews or replies on the item whose `createdAt` is at or after `started_at` minus 120 seconds, an allowance for clock differences between the machine and GitHub added in the plan review (FR-010). Match means the same SHA-256 after the normalization `reply.py prepare_body` already applies (CRLF to LF, trailing whitespace). No match and no certainty: interactive runs ask, unattended runs skip and report.
- **Rationale**: `reply.py post` already implements this inside its private run directory (`attempt.json`, `find_duplicate`); moving it into the shared record makes it survive the run directory and serve `issue --bulk`, `reply` and later review and triage. The bulk issue recheck must add `createdAt` to its comment query (today it has none).

## R5. Issue comment per mode

- **Decision**: `assessment.py render` gains `--mode marker-free|markers` and `--assessment-marker yes|no`. Marker-free renders only the reply. Marker mode renders the reply, a `<details>` block whose summary line stays `<b>Assessment:</b> verdict · kind` and whose body holds only the summary and the recommendation line, and, when `--assessment-marker yes`, the single line `<!-- cc-review:assessment -->`. The JSON payload, the table, the alternatives and the nested evidence block are gone in both modes; the full assessment goes to the local record (`assessments.<number>`).
- **Who counts as an assessor (FR-019)**: the reader (`issue_bulk.py classify`) counts markers from OWNER, MEMBER or COLLABORATOR authors and bots. The writer cannot know the future comment's association, so it asks `repository.viewerPermission` and posts the marker only for TRIAGE, WRITE, MAINTAIN or ADMIN. READ is skipped even though an org member with READ would count: posting one marker too few is harmless (the local record still holds the assessment), posting one that is ignored is what FR-019 forbids. `assess_issue.py` adds `viewerPermission` to its existing query; the bulk run already reads it at `start`.
- **Readers**: `classify` keeps matching the prefix `<!-- cc-review:assessment`, so old JSON markers and the new bare line both count (FR-012); it also counts `assessments.<number>` in the local record (FR-010a).
- **Stale text**: `issue.md:138`, the `assessment.py` docstring and `docs/guide/docs/using/inbox-and-issue.md` still describe an `### Assessment` section; they are corrected in the same change.

## R6. Reply hand-off

- **Decision**: `issue` resolves the mode, renders the draft for it, and passes `--markers` or `--no-markers` to `reply` together with `--draft-file`, so both runs use one mode and `reply` prints the same header. `reply.md` names the hidden block only when the draft has one ("the draft ends with a one-line hidden marker that lets later `issue --bulk` runs skip this issue"). `reply.py post` records every post in the local record (surface `issue-comment`, `discussion-comment` or `pr-comment`) and, for a handed-over draft, the assessment from the `issue` run (`--assessment-file`).
- **Rationale**: the draft is posted byte for byte (spec edge case), so the mode must be fixed before rendering. A standalone `reply` has no markers in either mode today and keeps none.

## R7. Bulk issue assessment

- **Decision**: the run marker is no longer written (FR-018a). `recheck_verdict` finds the run's own comment through the item's attempt in the local record and the `createdAt` text match; `without_own_comment` drops the comment whose URL or id the item recorded. `start` records the resolved mode in the run options, and resume reuses it. Selection skips an issue as `already_assessed` when the local record holds an assessment or an old or new assessment marker by a maintainer or bot exists (FR-010a).
- **Rationale**: both readers of the run marker work inside one run on one machine, where the local record is always present (FR-008).

## R8. Local `issue --unattended` through `ci.py`

- **Decision**: `unattended.md` resolves the mode and passes it to `ci.py prepare/finish`. For a local run (no `GITHUB_ACTIONS`), `ci.py` posts no status comment and no result marker in either mode, renders the comment like `issue` does for the resolved mode, records the post and the assessment in the local record, and uses the local record's assessment fingerprint instead of the status comment for "already done". The label is applied as today.
- **Rationale**: `read_status` and the result-marker check only accept comments by the configured bot login (`ci.py:290-302`, `:697`), so the status comment and result marker a user posts locally are never read back; FR-019 forbids them. Labels are GitHub state, not posted text, and stay out of this feature (listed in the marker document as "not a marker").

## R9. CI

- **Decision**: `ci.py` running under `GITHUB_ACTIONS` always uses marker mode, ignores any mode argument, and writes `Posting mode: markers (CI always posts markers).` to the step summary; when `.cc-review/ci.yml` contains a `posting` key, the summary adds that it was ignored (FR-003). The assessment comment loses its payload through the shared renderer in phase 1 (SC-007: status updates, result dedup and fixed-thread handling unchanged).

## R10. Marker decisions (confirmed by the maintainer on 2026-12-16, FR-022)

The maintainer confirmed every row below and the configuration choices of R1 on 2026-12-16, after seeing the marker-free alternative and the effect of each change.

| # | Marker | Readers today | Marker mode (proposal) | Marker-free mode | Phase |
|---|---|---|---|---|---|
| 1 | `cc-review:assessment {json}` | `issue_bulk.py classify` (prefix, maintainer or bot) | Shrink: one line, no payload, only when the poster counts (R5) | Local record `assessments` | 1 (confirmed in spec) |
| 2 | `cc-review:issue-bulk run=<id>` | `recheck_verdict`, `without_own_comment` | Replace by local attempt record | Same | 1 (confirmed, FR-018a) |
| 3 | `cc-review:run-id:<id>` | `post-review.sh` and `bulk-apply.sh` dedup; `bulk-select.sh`, `pr_actions.py` re-review selection; `reviewer_activity.py owned_root`; `review_scope.py` | Keep one line; absorb 4 and 5 (see below) | Local record `reviews` plus authorship | 2 |
| 4 | `cc-review-scope:v1 {json}` | `review_scope.py` incremental baseline | Shrink into line 3 as `base=<oid> cov=<key> parent=<run>`; drop `identity`, `head_oid`, `run_id`, `complete`, `mode` (all derivable from the review author, the review's commit, line 3 itself and the incomplete flag) | Local record `reviews.<pr>` | 2 |
| 5 | `cc-review-incomplete:v1` | `review_scope.py`, `pr_actions.py`, `bulk-select.sh` | Shrink into line 3 as the word `incomplete` | Local record | 2 |
| 6 | `cc-review-continuation:v1 <run> <id>` | `review.md` retry dedup only | Replace by local attempt record | Same | 2 |
| 7 | `cc-review-triage` | `bulk-apply.sh own_reply` crash recovery; triage rule "never resolve without a signed reply" | Replace: own replies come from the local record (FR-014); the rule reads "without a reply recorded by this triage" | Same | 3 |
| 8 | `cc-review-triage:deferred` | none | Remove | Same | 3 |
| 9 | `cc-review-activity:v1 {json}` | `reviewer_activity.py` recovery and fingerprint (drops own reply) | Replace: the reviewer-activity cache (already local) records the reply id, and the fingerprint drops replies by id | Same | 3 |
| 10 | `cc-review-triage-summary:v1 <key>` | `reviewer_summary.py` find own summary (reuse or error) | Replace by local record (summary comment id) plus text match | Same | 3 |
| 11 | `cc-review:ci:v1 {json}` (CI only) | `ci.py` status, dedup, sweep, doctor | Shrink: drop the unread `run_id` field | n/a (CI) | 3 |
| 12 | `cc-review:summary:v1` delimiters (CI only) | `ci.py read_summary` | Keep (no payload) | n/a | n/a |
| 13 | `cc-review:ci-result:v1 <sha>` (CI only) | `ci.py` retry dedup (bot author) | Keep; fold the unnamed `<!-- <sha(thread)> -->` line of triage replies into it as `thread=<sha>`; stop writing it into fix commit messages (no reader) | n/a; local unattended runs post none (R8) | 3 |
| 14 | `cc-review:fixed:v1 <sha>` (CI only) | `ci.py thread_fixed` | Keep | n/a | n/a |

**Not markers** (listed in the marker document for completeness): `_Source: <agent>_` lines and the attribution sentence (disclosure, FR-020), and the `cc-review:*` labels (GitHub state, applied by CI and local unattended issue runs).

**Effect in marker mode after phase 3**: a review carries one hidden line; thread replies, continuation replies and triage summaries carry none; an issue assessment carries at most one; CI keeps its status, summary, result and fixed markers.

## R11. Phases 2 and 3 storage

- **Phase 2**: single-PR reviews write their completion (run id, base, head, coverage key, parent and root run, complete flag, review id) to `reviews.<pr>` in the local record; `review_scope.select_baseline` reads the local record first and the markers second and takes the most recent review (FR-010a). The temporary `$TMPDIR/cc-review-run.*/scope` stays as working space.
- **Phase 3**: `.cc-review/.triage-state.json` lives in the checkout today, which conflicts with clarification 1; triage reads it once, writes handled threads and own replies to `threads.<pr>` in the local record, and stops writing the checkout file. Bulk run state under `.cc-review/bulk/` stays per run but mirrors every post into the local record.

## R12. Constitution and marker document

- **Decision**: amendment 1.0.1 through `/speckit-constitution` in phase 1, before the marker document lands: markers are hidden or machine-only text that exists for cc-review's state; `_Source:` lines and the attribution sentence are disclosure. PATCH, because it clarifies the definition. The marker document is `docs/markers.md`, linked from the README configuration section; it lists every marker from R10 with purpose, reader, effect of removal, marker-free behavior, decision and phase, and is updated in each phase's change (FR-021). A contract test compares the markers found in `review/core` with the document's entries (SC-004).
