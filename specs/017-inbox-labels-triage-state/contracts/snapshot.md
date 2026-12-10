# Contract: Collector Snapshot Additions

Producer: `review/core/scripts/inbox.py`. Consumer: `review/core/commands/inbox.md` (report, tour, per-item briefings). Schema version stays 1; all fields are additive.

## Requests

| Request | When | Count |
|---|---|---|
| `InboxRepository` (`viewerPermission`, `labels(first: 100, after:)`) | Once per run, after `InboxIdentity`, before discovery | 1 to 5 |
| `InboxDetail_<kind>` | Unchanged count: one per selected item | +0 |

`InboxRepository` failures never fail the run. They add a `repository: ...` warning and leave `viewer_permission: null`, `labels_complete: false`.

## Example (excerpt)

```json
{
  "schema_version": 1,
  "repository": "acme/widgets",
  "repository_context": {
    "viewer_permission": "READ",
    "labels": [
      {"name": "needs-triage", "description": "New, not yet reviewed by a maintainer"},
      {"name": "accepted", "description": "Approved for a community PR"},
      {"name": "inactive", "description": "No activity; closes automatically"}
    ],
    "labels_total": 3,
    "labels_complete": true
  },
  "scope": {"detail_bounds": {"labels": 20, "label_events": 20, "linked_issues": 10, "repository_labels": 500}},
  "items": [
    {
      "type": "issue", "number": 44, "author": "alice",
      "labels": [
        {"name": "needs-triage", "description": "New, not yet reviewed by a maintainer",
         "added_at": "2026-10-01T09:00:00Z", "added_by": "triage-bot", "added_by_type": "Bot"},
        {"name": "inactive", "description": "No activity; closes automatically",
         "added_at": "2026-12-01T08:17:03Z", "added_by": "github-actions", "added_by_type": "Bot"}
      ],
      "labels_complete": true,
      "label_events_complete": true,
      "detail": {"comments": {"nodes": [{"author": {"login": "github-actions", "__typename": "Bot"},
                                          "createdAt": "2026-12-01T08:17:02Z",
                                          "body": "... It may be closed in 14 days ..."}]}}
    },
    {
      "type": "pr", "number": 109, "author": "alice",
      "labels": [],
      "labels_complete": true, "label_events_complete": true,
      "linked_issues": [
        {"number": 44, "url": "https://github.com/acme/widgets/issues/44", "repository": "acme/widgets",
         "same_repository": true, "labels": [{"name": "needs-triage", "description": "..."}], "labels_complete": true}
      ],
      "linked_issues_complete": true
    }
  ]
}
```

The label names in this example are illustrative test data, not defaults. Neither `inbox.py` nor `inbox.md` may contain project label names as match values or examples (SC-006).

## Guarantees

- `labels`, `labels_complete` and `label_events_complete` are present on every item whose detail was read; `linked_issues` and `linked_issues_complete` on every such PR. When detail could not be read they are absent, and the item is already marked `context_complete: false`.
- `added_at`/`added_by`/`added_by_type` come from the most recent collected `LabeledEvent` with an identical label name, never from a guess. Discussions always have `null` there.
- All strings are sanitized with the collector's `clean_text`.
- The raw `labels`, `labelEvents` and `linkedIssues` connections do not remain in `detail`.
- Truncation of any of the three connections adds the existing per-path "activity is truncated" warning and sets the matching `*_complete` flag to `false`.
- No field derives a triage state, close date, acceptance verdict, or acceptance step.
