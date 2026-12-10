# Data Model: Inbox Labels and Triage State

All entities live in the collector snapshot (`snapshot.json`), which `inbox.md` reads. Fields are additive to schema version 1.

## RepositoryContext (snapshot top level: `repository_context`)

| Field | Type | Meaning |
|---|---|---|
| `viewer_permission` | string or null | `ADMIN`, `MAINTAIN`, `WRITE`, `TRIAGE`, `MODERATE`, `READ`, or `null` when unavailable |
| `labels` | list of `{name, description}` | Repository labels in name order, sanitized; `description` may be `null` |
| `labels_total` | int or null | Total labels the repository reports; `null` when unavailable |
| `labels_complete` | bool | `true` only when every label was read (at most 500) |

Validation: `viewer_permission` is accepted only from the known enum; any other value becomes `null` with a warning. Names are strings; nodes that are not objects are skipped with a warning.

## ItemLabel (item field: `labels`, list)

| Field | Type | Meaning |
|---|---|---|
| `name` | string | Label name, sanitized |
| `description` | string or null | Label description, sanitized |
| `added_at` | string or null | ISO timestamp of the most recent collected `LabeledEvent` for this label; `null` when not collected, and always `null` for Discussions |
| `added_by` | string or null | Login of that event's actor; `null` when unknown or deleted |
| `added_by_type` | string or null | Actor `__typename` (`Bot`, `User`, ...) |

Item-level companions: `labels_complete` (bool: all current labels were collected) and `label_events_complete` (bool: no older label events were cut off; Discussions: `true`, since there are none to read).

## LinkedIssue (PR item field: `linked_issues`, list; issues and Discussions: absent)

| Field | Type | Meaning |
|---|---|---|
| `number` | int | Issue number |
| `url` | string | Issue URL from the API |
| `repository` | string or null | `owner/name` of the issue's repository |
| `same_repository` | bool | `repository` equals the inbox repository (case-insensitive) |
| `labels` | list of `{name, description}` | The issue's labels, sanitized |
| `labels_complete` | bool | All of the issue's labels were collected |

PR item companion: `linked_issues_complete` (bool).

## Scope additions (`scope.detail_bounds`)

`labels: 20`, `label_events: 20`, `linked_issues: 10`, `repository_labels: 500`.

## Derived in the report only (never in the snapshot)

- **Acceptance step**: the acceptance label(s) the model infers once per run from `repository_context.labels` (falling back to every label seen when incomplete), or none.
- **Triage state**: the short phrase per item ("needs triage", "not accepted", "accepted", "acceptance unknown", "stale, closes 2026-12-15", "stale since 2026-12-01", "stale, commented since 2026-12-03").
- **Close date**: UTC date of the stale label's `added_at` plus the day count from the matching comment.

## State transitions (stale lifecycle as the report sees it)

```text
no stale label
  -> stale label, matching bot comment with day count  => "stale, closes <date>"  (attention if own item, FR-011)
  -> stale label, no day count or unknown added_at     => "stale since <date>"    (not attention by itself)
  -> stale label, a person (not the labeling account) commented after added_at
                                                        => "stale, commented since <date>" (not attention by itself)
  -> label removed by the bot                          => no stale state
```
