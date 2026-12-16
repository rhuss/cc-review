# Contract: Posted Text per Command and Mode

`<reply>` is the approved reply after `assessment._safe` (outside code spans `<` and `>` become entities). Every posted body ends with exactly one newline before `reply.py prepare_body` strips trailing whitespace.

## Issue assessment comment (phase 1)

Applies to `issue` (through `reply`), `issue --bulk` and `issue --unattended`.

**Marker-free**: the reply only.

```text
<reply>
```

**Marker mode**:

```text
<reply>

<details>
<summary><b>Assessment:</b> <verdict> · <kind>[ · <severity> impact]</summary>

<summary text>

**Recommendation:** <recommendation> (`<label>`). <recommendation reason>

</details>
<!-- cc-review:assessment -->
```

- The last line appears only when the poster's comment would count for `issue_bulk.py classify`: `viewerPermission` is TRIAGE, WRITE, MAINTAIN or ADMIN, or the poster is the CI bot (FR-019).
- Gone in both modes: the use case table, "Other ways to solve it", the nested "Evidence and limits" block, the JSON payload and the `cc-review:issue-bulk run=<id>` line. They stay in the local record (`assessments.<number>`).
- CI posts the marker-mode layout with the marker line and its result line (`<!-- cc-review:ci-result:v1 <sha> -->`) unchanged.
- Local `issue --unattended` posts no status comment and no result line in either mode; the label is applied as before.

### Readers

`issue_bulk.py classify` skips an issue as `already_assessed` when a maintainer or bot comment contains `<!-- cc-review:assessment` (old JSON form or new bare line) or the local record has `assessments.<number>`.

## `reply` approval text (phase 1)

- Draft without a marker line: no mention of hidden content.
- Draft with the marker line: before approval, `reply` says: `The draft ends with one hidden line (<!-- cc-review:assessment -->) that lets later issue --bulk runs skip this issue.`
- A standalone `reply` posts only the approved text in both modes.

## Review (phase 2)

**Marker-free**: no hidden line. The `_Source: <agent>_` footers and the attribution sentence stay (FR-020).

**Marker mode**: the last line of Review Details is one line:

```text
<!-- cc-review:run-id:<run-id> base=<base-oid> cov=<coverage-key> parent=<parent-run-id|->[ incomplete] -->
```

- `<run-id>` keeps its current form (UUID, or `<bulk-run-id>/pr-<n>`); `<base-oid>` and `<coverage-key>` are lowercase hex; `parent` is `-` for a first review; ` incomplete` appears when coverage was incomplete.
- Replaces the separate `cc-review-scope:v1 {json}` and `cc-review-incomplete:v1` lines. `identity`, `head_oid`, `run_id`, `complete` and `mode` are derived from the review author, the review's commit, the run id and the flag; `root_run_id` is found by following `parent` through the user's earlier reviews on the PR (or the local record), and a chain that cannot be followed makes the baseline untrusted, as today.
- Continuation replies and PR comments carry no `cc-review-continuation:v1` line in either mode.
- Readers accept the new line and the old three-line form (FR-012).

## Triage (phase 3)

In both modes, thread replies, deferred replies, reviewer replies and the triage summary carry no hidden line: no `cc-review-triage`, `cc-review-triage:deferred`, `cc-review-activity:v1` or `cc-review-triage-summary:v1`. Readers keep recognizing the old lines in existing posts.

## CI (phase 3)

- Status JSON: the per-operation `run_id` field is no longer written.
- Triage replies: `<!-- cc-review:ci-result:v1 <sha> thread=<sha(thread id)> -->` replaces the result line plus the separate `<!-- <sha(thread id)> -->` line.
- Fix commit messages no longer contain a result line.
- `cc-review:summary:v1` delimiters, `cc-review:fixed:v1` and the status heading are unchanged.

## Marker document (phase 1, updated in each phase)

`docs/markers.md` has one entry per marker of [research.md](../research.md) R10 with the fields of the data model's marker document entry, plus "Not markers" (`_Source:` lines, the attribution sentence, `cc-review:*` labels). The contract test extracts every `<!-- cc-review` literal and `cc-review-*:v1` name from `review/core` and fails when one has no entry.
