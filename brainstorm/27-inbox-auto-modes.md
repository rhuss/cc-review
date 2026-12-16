# Brainstorm: Inbox Auto Modes

**Date:** 2026-12-16
**Status:** active
**Sequences after:** spec 018 (posted marker modes; the disclosure definition and constitution amendment 1.0.1)

## Problem Framing

The inbox report is fully automatic, but acting on it is not. After the report, the guided tour asks one question per attention item (in batches of five), then a confirmation, and then each delegated command asks its own approvals. A queue of N attention items costs N+1 meta-questions before any real work starts. There is also no way to run inbox with no human at all: `reply` refuses unattended ("reply always needs your approval; it has no unattended mode") and never posts in a non-interactive run, so a scheduled sweep cannot answer anything, even on repositories the user maintains.

The execution machinery for unattended work mostly exists: `review`, `triage`, `issue` and `bulk` have `--unattended` variants with a fixed fail-closed policy. What is missing is the decision layer in inbox (which action per item) and the posting of replies without approval.

**Success:** one command sweeps the inbox. `--auto` decides every action and asks exactly one confirmation; `--unattended` runs the whole sweep with no human, and every comment it posts without human approval carries a visible `Source:` disclosure line.

**Non-goals:** changing the report or its assessment rules; widening discovery beyond personally related items (the maintainer queue is a separate session, recorded in `idea-inbox.md` as `maintainer-queue-inbox-scope`); new write authority in inbox (it still only hands off to existing commands); new config for choosing the mode (the flags are the interface; the only new config is the kill-switch).

**Anti-goals (a failure even if it works):**
- a fully automated post without its `Source:` line (the line is never configurable away);
- an auto-decided plan that contradicts the report (the plan is the report's next steps made executable, not a second opinion);
- an auto-posted reply whose only effect is resetting a stale timer (fabricated activity);
- auto-posting on a repository whose rules forbid AI mentions (the kill-switch; failing closed);
- reply's unattended mode growing review or triage powers (thread resolution, inline comments, labels).

## Approaches Considered

### Where the human re-enters in `--auto`

- **A: decide, confirm once, hand off interactively (chosen).** The plan replaces the tour; one confirmation; the delegated commands keep their own approvals. N+1 meta-questions become one, and every write keeps its existing approval point.
- **B: decide and hand off with no plan confirmation (rejected).** Zero inbox questions, but no cancel point before several commands launch; the delegated approvals come too late to stop the batch as a whole.
- **C: decide and hand off straight to the unattended variants (rejected).** That is level 2. It also removes reply approval, which belongs to the explicit `--unattended` consent.

### The gate for auto-posted replies

- **The flag itself (chosen).** `--unattended` is the explicit consent. Every inbox run targets exactly one repository, so per-run consent is per-repository consent in practice (what you schedule, or invoke by hand, is where auto-posting happens). Plus one per-repository kill-switch for repositories whose rules forbid AI mentions.
- **Per-repository opt-in config, off by default (rejected).** Safe, but a setup tax on every repository, and forgetting to enable it silently keeps the feature off where it was wanted.
- **Write access as the default gate (rejected).** Fails open: the constitution's own cautionary repository (OpenShell) forbids AI mentions in issues, and write access would qualify it for exactly the wrong posting.

### Which items may be auto-answered

- **Explicit only (chosen).** A direct request addressed to the user; Inferred and Uncertain items become `needs_attention` with reasons. Matches the certainty discipline the report already carries and the fail-closed philosophy of the existing unattended contract.
- **Every item whose next step is a reply (rejected).** Uncertain items would get answers built on context the run itself flagged as incomplete.
- **Explicit + Inferred (deferred).** Adds derived steps such as acceptance requests; more automation for more risk. Revisit once outcome data exists.

### Whether unattended runs may post issue assessments

- **`--auto` only (chosen).** Issues in a needs-triage or not-accepted state map to Assess in the `--auto` plan; the user confirms the plan and `issue` still asks its own approvals. `--unattended` never executes Assess; such items are `needs_attention`. Assessment posting and labeling keep a human approval.
- **Never (rejected).** Auto plans would map issues to Reply or Skip only; the unattended issue machinery would go unused from inbox, and no plan line names the obvious maintainer action for a needs-triage issue.
- **Full (rejected).** `--unattended` would post a maintainer-voice assessment and apply its recommendation label with nobody reviewing it; an unreviewed need-and-fit verdict posted publicly, with repository state applied, is a bigger risk than an unreviewed reply.

## Decision

Two flags, three behaviors. Naming follows the established vocabulary (`--unattended` means the same here as in review, triage and issue) instead of `--full-auto`.

| Invocation | Decides the actions | Confirms | Delegated commands run |
|---|---|---|---|
| (none) | the user, per item (tour) | per batch | interactive |
| `--auto` | cc-review | one plan confirmation | interactive |
| `--unattended` | cc-review | nothing | unattended |

`--unattended` implies the auto-decision (nobody can answer otherwise); passing both flags is harmless redundancy.

## Key Requirements

1. **Report unchanged.** Steps 1 to 4 (collect, assess, present) are identical in all three behaviors. (settled by design)
2. **`--auto` decides the actions** by mapping each attention item's assessment to the action its next step already names: a review request to Review; unresolved feedback on the user's own PR to Triage; "answer the comment" to Reply; a stale item to Skip with its decision as the reason ("comment before <date> or let it close"), never to an auto-drafted reply; an acceptance request (Inferred) to Reply in `--auto`, where the user approves the text in `reply`, and to `needs_attention` in `--unattended`; an issue whose triage state is needs-triage or not accepted to Assess in `--auto` only, where the user confirms the plan and `issue` still asks its own approvals; in `--unattended` Assess never runs and such items are `needs_attention`; and anything uncertain, manual-only or without an applicable action to Skip with the reason in the plan. Multi-action items (Reply plus Triage) stay possible. Without a local checkout of the target repository, actions are Reply or Skip only. (user for the mapping base and the Assess trigger; stale and acceptance detail my call, from the builder check)
3. **Plan format.** No per-item briefings, no notes: one line per item in the recorded-choices format (link, actions, skip reason). The assessment's detail blocks above the plan carry the context. (proposed, not objected)
4. **One confirmation:** Run these / Change a choice / Cancel, with the plan in the message text and in the option preview (the must-see-text rule). Change a choice re-opens the per-item question only for the items the user names, with full note support from 6e. (user for the confirmation; note handling my call)
5. **All attention items at once, in `--auto` and `--unattended`.** The top-five batching is gone in these two modes; it existed to cap per-item interaction, which the auto-decision removes. The no-flag tour keeps its batches unchanged. (proposed, not objected; tour scoping my call, from the builder check)
6. **Hand-offs unchanged.** Replies first (one at a time, interactive, each with reply's own approval), then bulk review and triage, then issues one at a time; a launched command that stops early ends only that command; the Follow-ups checklist covers Skips and unposted replies. (settled by design)
7. **`--unattended` executes the plan with no confirmation.** PRs go to `review --bulk --prs ... --unattended`, issues to `issue N --unattended`, replies through the new unattended reply mode, in the same order (replies, bulk, issues). Triage hand-offs stay `needs_attention` until 018 phase 3 lands: triage's unattended thread replies carry no visible disclosure today, and a fully automated reply without its `Source:` line is an anti-goal; review is unaffected because its posts already carry the attribution sentence. Without a local checkout, review, triage and issue items become `needs_attention` with reasons, while replies still run (so a cron can run `inbox --repo owner/name --unattended` from anywhere). The run ends with an outcomes report instead of a tour: per item, posted / needs_attention / skipped, each with a one-line reason. Everything not acted on is `needs_attention` with its reason. (user; the triage gate my call, from the builder check)
8. **The flag is the gate** for auto-posting replies; there is no per-repository opt-in config. One exception: a per-repository kill-switch (config, unused unless written) that stops every unattended posting path for that repository: `inbox --unattended`, directly invoked `reply --unattended`, and the `--unattended` modes of review, triage and issue all check it, so no direct invocation can route around it. It aborts the whole run with a clear error, checked at startup before collection begins, so a cron log shows the error immediately instead of after a three-minute collection. It protects repositories whose rules forbid AI mentions. (user for the flag; kill-switch scope and timing my call, from the builder check)
9. **Explicit-only auto-answer.** Only attention items whose certainty is Explicit get auto-posted replies; Inferred and Uncertain items become `needs_attention` with reasons. Never auto-post a reply whose only effect is resetting a stale timer: stale items surface in the outcomes as a decision (comment with substance or let it close). (user)
10. **Disclosure on every unattended post.** Every comment a local run posts under the user's own login without a human approving its text carries a `Source:` line: the new unattended replies and the unattended issue assessment comments; triage replies join when their hand-offs unlock (requirement 7). Reviews already carry the attribution sentence and `_Source:` finding lines, which satisfies it. CI runs post as the bot account and keep their existing disclosure and markers; 019 changes no CI output (the shared posting code gets a run-kind gate so CI callers are unchanged). The line is disclosure in spec 018's sense: present in both posting modes, never configurable away; a repository that forbids AI disclosure never receives auto-posted replies (that is what the kill-switch is for). Exact wording is settled in the spec. (user, generalized from "any fully automated things"; local-run scoping my call, from the builder check)
11. **Unattended reply mode.** `reply --unattended` drafts from the thread alone (no `--intent`; no user words exist), in the participant voice, posts exactly one comment, appends the `Source:` line, and fails closed on consequential unresolved judgment (locked or archived target, uncertain fit, anything the interactive flow would ask about) with a needs-attention outcome. It is invocable directly as well as from the inbox hand-off. Today's hard refusal ("reply always needs your approval; it has no unattended mode") is replaced by this mode and its fixed policy; the "never post in a non-interactive run" boundary gains `--unattended` as its only exception. (my call; the one new piece of machinery)
12. **Non-interactive `--auto`.** When no person can answer the confirmation, print the plan and stop without handing anything off, pointing at `--unattended` for full automation. (my call)
13. **Sequencing.** Builds on spec 018 phase 1 (reply, posting modes, the disclosure definition and constitution amendment 1.0.1); 019 itself adds the `Source:` line to the unattended reply and issue paths. Triage hand-offs in `--unattended` unlock when 018 phase 3 lands (requirement 7). Delivered as spec 019. (settled in session; detail my call, from the builder check)
14. **Out of scope.** The maintainer-queue widening of discovery; recorded in `idea-inbox.md` (`maintainer-queue-inbox-scope`) with the note that it should be part of any potential CI workflow. (user)
