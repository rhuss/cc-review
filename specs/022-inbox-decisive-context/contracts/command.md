# Contract: Command Rules

Rules `review/core/commands/inbox.md` states, each pinned by a contract test:

1. Decisive texts are read whole, in slices when long, before the item is assessed.
2. `decisive_complete: false` is the first assessment rule: "Needs your attention", `Uncertain`, no recommended action, what is missing, a link. It wins over the stale, acceptance, review-request and triage rows.
3. The detail block's take for such an item reads "My take: no recommendation, because ...".
4. The tour's question for it has no "(Recommended)" label; Skip stays, together with the actions that apply.
5. The briefing has one line on decisive completeness, quotes decisive texts and summarizes the rest.
6. The plan's first mapping row: Skip with what is missing (`--auto`), needs attention with the same reason (`--unattended`); no other action is recorded.
7. The coverage account explains the window rule.
