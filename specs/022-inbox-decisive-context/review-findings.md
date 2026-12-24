# Deep Review Findings

**Date:** 2026-12-24
**Branch:** 022-inbox-decisive-context
**Rounds:** 1, plus a mutation check of the added tests
**Gate Outcome:** PASS

**Agents completed:** 5/6 (Goal Alignment skipped: no PR)
**External tools:** CodeRabbit not installed, Codex not logged in, Copilot disabled in the config. None ran.

## Fixed

| Finding | Severity | Reported by | Resolution |
|---|---|---|---|
| A pending review without a time hid unread reviews | Important | correctness, security, production | Only real times count |
| A search that lost a match was taken as complete | Important | correctness | It proves nothing about any item |
| A capped search made every long conversation `Uncertain` | Important | production | Its order proves absence for newer items |
| More than 20 review threads always made a reviewed PR `Uncertain` | Important | production | The number of inline comments per review shows whether one of the user's is unread |
| The user's own unread review summary was not named | Important | production | Named |
| An unreadable answer or description was not named | Minor | correctness | Named |
| The briefing was told both to quote the user and never to state what they said | Important | architecture | Quoting is the stated exception |
| "No applicable action" skipped an incomplete item without a question | Important | architecture | Always asked |
| Texts said everything the user wrote stays whole; a description may not | Important | architecture | Corrected everywhere |
| Quotes had no safe container | Important | security | Fenced; stay untrusted |
| Raw error text could reach one-line plan entries | Minor | security | Fixed sentences |
| The `jq` example gave no way to slice; the close date rule conflicted; wording; function size | Minor | architecture, production | Fixed |
| Eleven gaps in the tests, among them markers, equal timestamps and query fields | Important and Minor | test quality | Tests added, and checked with 16 mutants |

## Not changed

| Finding | Severity | Why |
|---|---|---|
| No total limit on decisive text | Important | The maintainer decided that human text in the window is not capped. An item that cannot be read to its end counts as incomplete instead. |
| Unread or shortened text in a resolved thread | Important, Minor | The maintainer decided that resolved threads keep today's limits. The spec now says so for unread comments too. |
| An older text edited after the user's latest comment | Minor | The decided window goes by the time of writing. Listed as an edge case. |
