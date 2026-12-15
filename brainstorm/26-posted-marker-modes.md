# Brainstorm: Posted Marker Modes

**Date:** 2026-12-15
**Status:** active
**Issue:** https://github.com/rhuss/cc-review/issues/48

## Problem Framing

cc-review writes its own bookkeeping into the text it posts to GitHub: hidden `<!-- cc-review... -->` comments, some with JSON payloads. The heaviest case is the `issue` comment from rhuss/cc-review#48: on `ai-openshell/openshell#6119` it came to 11.5 KB, of which 1.9 KB was the reply and 4.8 KB a hidden assessment JSON. Nothing reads that JSON. `issue_bulk.py` checks only for the `<!-- cc-review:assessment` prefix, and only on comments by a maintainer or a bot, so a marker in a contributor's comment does nothing at all. On projects the user does not maintain, such text reads as tool output dropped into someone else's tracker, and OpenShell's AGENTS.md rules out AI traces in issues.

Constitution Principle I (v1.0.0, Minimal Posted Markers) now requires a minimal, documented set of markers, used only where every marker-free alternative is much worse. The existing markers predate it.

**Success:** the user can run every interactive command on a project they do not maintain and post nothing hidden, while CI keeps working through state it reads back from GitHub. Every marker that remains is one line, read by code, and documented with its purpose.

**Non-goals:** removing every marker everywhere; syncing local records between machines; changing CI behavior beyond trimming payloads.

**Anti-goals (a failure even if it works):**
- a marker-free mode that silently breaks duplicate protection or continuity (posting twice, resolving the wrong threads);
- hiding from readers that content comes from an agent (`_Source:` lines and the attribution sentence stay);
- a mode setting the user cannot see.

### Marker inventory (as found on 2026-12-15)

| Marker | Where it is posted | Read by | Purpose |
|---|---|---|---|
| `cc-review:run-id` | review summary body | `review_continuity.py`, `reviewer_activity.py`, `pr_actions.py`, `review_scope.py`, `bulk-select.sh`, `bulk-apply.sh` | recognize the user's cc-review reviews (continuity, triage ownership), avoid double posts |
| `cc-review-scope:v1 {json}` | review summary body | `review_scope.py` | reviewed range (base/head oid, coverage key) for incremental re-review |
| `cc-review-incomplete:v1` | review summary body | `review_scope.py`, `pr_actions.py`, `bulk-select.sh` | incomplete coverage puts the PR back into the bulk queue |
| `cc-review-triage` | every triage thread reply | `triage.md` hard rule, `bulk-apply.sh`, `triage_preview.py`, `reviewer_summary.py` | never resolve a thread without a signed reply; find own replies |
| `cc-review-triage:deferred` | deferred triage replies | `triage.md` | deferred variant of the signature |
| `cc-review-activity:v1 {json}` | reviewer replies in own review threads | `reviewer_activity.py` | record handled reviewer activity |
| `cc-review-continuation:v1 <run> <id>` | continuation replies | `review.md`, `bulk.md` | avoid double continuation replies |
| `cc-review-triage-summary:v1` | triage summary PR comment | `reviewer_summary.py` | find and update the summary comment |
| `cc-review:assessment {json}` | `issue` comment | `issue_bulk.py` (prefix only, maintainer or bot authors only) | "already assessed" |
| `cc-review:issue-bulk run=<id>` | `issue --bulk` comment | `issue_bulk.py` | find this run's own comment after a crash or resume |
| `cc-review:ci:v1 {json}`, `cc-review:summary:v1`, `cc-review:fixed:v1`, `cc-review:ci-result:v1` | CI bot comments | `ci.py` | CI status, summary block, fixed threads, result dedup |
| `cc-review:*` labels | issues and PRs (CI) | `ci.py` | assessment outcome as GitHub state |

Visible, reader-facing text that is **not** a marker (decided in this session): `_Source: <agent>_` lines under findings and the attribution sentence in Review Details.

## Approaches Considered

### A: Shared state layer with two backends (chosen)
Each kind of state that markers carry today gets one small interface ("is this mine", "did I already post this", "what did I last review", "is this issue assessed") with two backends: GitHub markers or local records. The mode picks the backend; rendering asks the same mode what to append.
- Pros: writers and readers cannot drift apart; both modes testable per concern; the inventory maps one to one onto concerns, which gives the marker document its shape.
- Cons: the largest change, across about ten scripts; `run-id` carries review continuity and triage ownership and needs care.

### B: Strip on the way out (rejected)
Render as today and remove hidden markers in one filter before posting when the mode is marker-free.
- Pros: small and quick.
- Cons: readers still expect the markers, so triage's signed-reply rule, duplicate protection and continuity would misbehave silently; it cannot express non-marker changes such as dropping the assessment block.

### C: One command at a time (folded into A as its delivery order)
Convert `issue`/`reply` first, then review, then triage, each with its own local record.
- Pros: #48 lands first, small steps.
- Cons: "marker-free" would not mean marker-free in unconverted commands; local-record logic would be duplicated.

### D: Pick the mode from the user's permission (dropped)
#48 proposed choosing the mode from `viewerPermission` and `authorAssociation`. The user chose configuration instead: the config decides, not the access level.

## Decision

Approach A, specified as one spec and delivered in phases that follow C's order:

1. Config and mode plumbing; `issue`, `issue --bulk` and `reply` (#48); the constitution fix; `docs/markers.md`.
2. Review.
3. Triage and bulk.

Until a phase lands, its commands keep today's behavior, and the run header says so (for example "markers: off (review still posts run-id until phase 2)").

## Key Requirements

1. **Two modes.** Marker-free: no hidden markers in posted text; state lives in local records. Marker mode: markers on GitHub, so state survives without local files. (user)
2. **Defaults.** Interactive runs default to marker-free; CI always uses marker mode. (user)
3. **Prominently configurable.** (user) Proposed and confirmed: one setting in the config, global with a per-repository override, plus a per-run flag; `init` asks for it; every run states its mode in its first line.
4. **Low noise in both modes.** (user) A marker exists only where code reads it; it is one line with an id or hash and carries a payload only when a reader uses it. The assessment JSON payload goes. The spec checks the scope, activity and CI status payloads against this rule. (rule: user; application: proposed, confirmed)
5. **Disclosure stays.** `_Source:` lines stay in both modes because they tell the reader a finding comes from an agent. (user) The attribution sentence stays for the same reason. (my inference from that answer, not objected to)
6. **Issue comments.** Marker-free mode posts only the reply and keeps the assessment in the local run directory. Marker mode keeps the collapsed block, trimmed to summary and recommendation, without the evidence list that repeats it. (proposed, confirmed)
7. **Commands.** Every posting command follows the mode: `review` and `triage` (single and `--bulk`), `issue`, `issue --bulk` and `reply` (which posts the `issue` draft byte for byte, so the draft must already match the mode). `inbox` posts nothing; CI is always marker mode. (proposed, confirmed)
8. **Old markers.** Marker-free mode still reads markers that are already on GitHub, so earlier marker-mode reviews keep their continuity. (proposed, confirmed)
9. **Accepted costs of marker-free mode**, stated to the user and in the docs: no recognition of earlier cc-review work across machines or after the local record is gone (authorship becomes the fallback); a full re-review when no local review record exists; weaker crash protection, which relies on the local attempt record plus matching the user's own recent comment text. (user accepts local-only drawbacks; the list is my reading of the code)
10. **Inventory and decisions.** The spec lists every marker with purpose, reader, what breaks without it and what marker-free mode does instead, and proposes keep, shrink or replace for each; the user confirms each decision. The result becomes `docs/markers.md`. (user)
11. **Constitution 1.0.1.** Amend Principle I's definition: markers are hidden or machine-only text that exists for cc-review's state; disclosure is visible text that tells the reader where content came from. `_Source:` lines and the attribution sentence move from "markers" to "disclosure". (proposed, confirmed)

## Open Questions

- Where do local records live so that resumed runs, later runs and other worktrees of the same repository find them (a per-repository store rather than the per-run directory)?
- In marker-free mode, does triage recognize "owned" review threads by authorship alone when the local record is missing (everything the user posted counts as theirs), consistent with brainstorm #21's decision B?
- Can a local attempt record plus a text match of the user's own recent comments replace `cc-review:issue-bulk run=<id>` and the review `run-id` duplicate check reliably?
- Which payloads survive the "read by code" rule in marker mode: `cc-review-scope:v1`, `cc-review-activity:v1`, `cc-review:ci:v1`?
- Where does the per-repository override live for repositories the user cannot commit to: in user config keyed by repository?
- Names of the config key, its values and the per-run flag.
