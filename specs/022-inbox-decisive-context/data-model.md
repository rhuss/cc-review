# Data Model: Inbox Decisive Context

## Item (additions to a snapshot item)

| Field | Type | Meaning |
|---|---|---|
| `decisive_complete` | boolean | The whole decisive window was collected. `false` whenever `decisive_missing` is not empty. |
| `decisive_missing` | list of strings | Plain sentences naming what is missing; empty when complete. |

`decisive_complete: false` implies `context_complete: false`. The reverse does not hold.

## Text node (additions inside `detail`)

| Field | Type | Meaning |
|---|---|---|
| `decisive` | `true` or absent | The node's `body` belongs to the window, is human text and is whole. On `detail` itself it refers to the description. |

## Scope

`scope.detail_bounds.decisive_window` is a sentence that describes the rule.
