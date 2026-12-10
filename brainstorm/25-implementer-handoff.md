# Brainstorm: Handoff to an Implementer

**Date:** 2026-12-10 (session started 2026-11-25, resumed 2026-12-10)
**Status:** active
**Related:** cc-implement `brainstorm/01-issue-to-pr-implementer.md` (in `/Users/roland/Projects/plugins/cc-implement`, the full write-up), attic #11 (issue-assessment), #16 (ci-automation), #17 (bulk-issue-assessment), #22 (inbox-labels-triage-state)

"Roland" marks what the maintainer said or confirmed. "My proposal" marks what the assistant filled in, with the reason.

## Problem Framing

Roland asked how an incoming issue could lead to an automatic implementation, a PR, and a review run over that PR, and whether this still belongs in cc-review, in a "factory" on top of it, or in a companion plugin. His concern was building a Frankenstein.

The flow he described: the cc-review bot assesses an issue and labels it accepted. After a human release label, or automatically, a second bot implements it and opens a PR. The cc-review bot reviews the PR, the implementer fixes the findings, for a capped number of rounds, and the PR ends with a label. A human approves the merge unless auto-merge is on. CI must be green before the implementer starts.

The decision is a companion plugin, cc-implement. This document records cc-review's side: what cc-review has to provide so an implementer can pick up its verdicts and so its review can close the loop, without cc-review ever running code.

**Success:** an implementer, cc-implement or any other, can tell from GitHub state alone which issues cc-review accepted and whether a PR passed its review. cc-review's CI model still has no shell.

**Anti-goals:** a shell or project execution in cc-review's CI; cc-review approving, merging, or counting review rounds; one bot identity writing and reviewing the same PR; new posted markers without first trying a marker-free design; one project's label names hardcoded in core.

## Approaches Considered

The full comparison is in the cc-implement brainstorm. In short:

### A: Companion plugin, GitHub as the shared board (chosen)

cc-implement runs the work under its own identity. The two plugins talk through labels, PRs, reviews and checks.

- Pros: cc-review keeps the rule that its model never runs anything; author and reviewer stay separate; either side can be swapped.
- Cons: a second setup and identity; plumbing from `ci.py` is written again or shared later.

### B: An `implement` operation inside cc-review

- Pros: one install, one configuration, `ci.py` reused.
- Cons: a second runtime with a shell and project code inside cc-review, steered by issue text anyone can write. One identity writes and reviews the same PR. cc-review would have to know spex and superpowers.

### C: A cc-factory conductor

- Pros: one place for line policy across repositories.
- Cons: the largest build, overlapping with cc-review's CI events, before the loop has run once.

## Decision

Roland chose approach A on 2026-11-26 and the staging on 2026-12-10: **cc-review judges and hands off, and never executes.** cc-implement is built as a command first and as a label-driven bot second.

For the command, cc-review needs no change. For the bot, cc-review needs the requirements below.

OpenShell proposes the same three stages (Assessment, Implementation, Review) in RFC 0026 ([#6093](https://github.com/ai-openshell/openshell/pull/6093)), with the routing labels `ready-for-agent` and `ready-for-human` and a risk rubric. The proposals below reuse that vocabulary so the two can meet later.

## Key Requirements

### Prerequisite fixes

The review half of the loop does not work until these are fixed:

- [#44](https://github.com/rhuss/cc-review/issues/44): an automatic review is withheld while the PR's own checks are still running, and its failed job then blocks every retry. Every review round would stall.
- [#32](https://github.com/rhuss/cc-review/issues/32): CI triage cannot resolve review threads, so a round never ends clean.
- [#43](https://github.com/rhuss/cc-review/issues/43): the CI review sees only the diff, and a diff over 100 KB is not reviewed at all. Roland: the review must have the full source context. A verdict that can lead to a merge needs it.

### Acceptance

- Roland: for feature requests, the review bot checks hard criteria before it accepts an issue.
- My proposal: the criteria are checked against a written project scope. Without one, a feature request is never accepted automatically and waits for a human. cc-review's own constitution is still the blank template, so this repository would need one too.
- Reported on 2026-11-25 and not re-checked: assessments of issues the maintainer filed themselves use the contributor tone ("Thanks for filing", "a small PR would be welcome"). This belongs with the acceptance work.

### Risk rating (my proposal)

The assessment adds an advisory risk rating with the inputs of the RFC's rubric: reversibility, criticality, architecture, coupling, contracts and boundaries, and testing. Size is rated on a PR only. The highest rating wins and ambiguity rounds up. The implementer reads it to choose its route and may rate higher, never lower. Bulk assessment already estimates the fix (`fix_estimate`), which is a starting point.

### Routing labels (my proposal, Roland did not object)

- `ready-for-agent` is the release label of Roland's flow, `ready-for-human` the opt-out label.
- In manual mode a human sets `ready-for-agent`. In auto mode the assessment sets it on acceptance, for low and medium risk only. A middle setting limits this to issues opened by maintainers, so a stranger's issue text cannot start a shell-capable run.
- An agent never moves an issue from `ready-for-human` back to `ready-for-agent`.
- Names stay configurable, like the `labels` block of `.cc-review/ci.yml` today.

### Verdict after each review round

- Roland: after each round the review bot decides whether the PR is good to merge, and the PR ends with a label either way.
- My proposal: the verdict is GitHub state. cc-review still never approves, requests changes, or merges, and it does not count rounds. The implementer counts them.

### Reviewing the implementer's PRs

cc-review ignores events from its own bot identity only (`route()` in `review/core/scripts/ci.py`). A PR opened by a different App is reviewed like any same-repository PR. Later rounds rely on incremental review and convergence (specs 008 and 009), so they focus on material problems.

### No new posted markers

On 2026-11-26 I proposed a status tracker comment on the issue. Roland's rule on posted markers says to try a marker-free design first, so labels and PR state carry the status.

## Out of Scope

- Running code or tests, and opening implementation PRs beyond the existing small fix lane of `issue --bulk`.
- Counting review rounds, approving, merging.
- The implementer itself: route choice, sandbox, publishing. See the cc-implement brainstorm.

## Open Questions

- Is the verdict a new label, or existing GitHub state such as the follow-up review's "no outstanding material concerns" conclusion?
- Where does the written project scope live (constitution, CONTRIBUTING, a dedicated file), and what exactly are the hard criteria?
- Does the risk rating go into the posted assessment, which [#48](https://github.com/rhuss/cc-review/issues/48) already calls too heavy for upstream projects, or stay in local and CI output?
- How do `cc-review:pursue` and `ready-for-agent` relate: two labels, or one?
- Does the small fix lane of `issue --bulk` stay in cc-review once cc-implement's plan-first route exists?
- Inside the loop, who fixes review findings: cc-implement's agent, or cc-review's `/cc-review fix`?
- Order of the prerequisite fixes. Proposed on 2026-11-26: #44, then #32, then #43.
