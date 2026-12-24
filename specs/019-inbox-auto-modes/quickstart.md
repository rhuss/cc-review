# Quickstart: Validating Inbox Auto Modes

Contracts: [inbox-modes.md](contracts/inbox-modes.md), [unattended-reply.md](contracts/unattended-reply.md), [kill-switch.md](contracts/kill-switch.md), [disclosure-line.md](contracts/disclosure-line.md).

## Prerequisites

- `gh` authenticated, `jq` and `yq` on the PATH, Python 3.9+.
- Spec 018 phase 1 landed on the branch this builds on (`posting_mode.py`, local record, config layer, amendment 1.0.1, `docs/markers.md`).
- A sandbox repository you own (called `<you>/<sandbox>` below) with seeded attention items: an open issue carrying a direct question to you, an issue with a needs-triage label, a stale issue with a close date, and an open PR.
- A throwaway `HOME` for config-sensitive steps so your real configuration stays untouched.
- The plugin loaded from this worktree; run `/reload-plugins` after changing a command file.

## 1. Automated suites

```bash
bash tests/run.sh
python3 -B tests/test_inbox_auto.py
python3 -B tests/test_reply_unattended.py
```

Expected: all pass. `tests/run.sh` includes the new command-file contract checks: the flag table, the mapping rules, the confirmation options, the outcomes vocabulary, and the disclosure-line invariants from the contracts.

## 2. `--auto` asks exactly one question (US1)

Run `/cc-review:inbox --auto` inside the sandbox checkout.

Expected: the report renders as today, then the plan lists one line per attention item (Review, Triage, Reply, Assess, Skip with reason), then exactly one confirmation with the plan in the option preview. Pick **Change a choice**, name the stale issue, answer its per-item question, confirm **Run these**: replies run first with their own approval prompt, then the bulk runs, then the issue. The closing Follow-ups checklist lists every Skip.

## 3. Non-interactive `--auto` stops early (FR-018)

Pipe the run (`/cc-review:inbox --auto` with no interactive harness, or however your harness runs non-interactive commands).

Expected: the plan is printed, no hand-off runs, and the closing line points at `--unattended`.

## 4. `--unattended` runs the whole sweep (US2)

```bash
export HOME="$(mktemp -d)"
# seed the throwaway config with gh auth as needed
```

Run `/cc-review:inbox --repo <you>/<sandbox> --unattended` from a checkout of the sandbox (bulk review needs the checkout; step 8 covers the no-checkout degradation).

Expected: no question is asked. The direct question is answered with a posted comment ending in `_Source: cc-review unattended run_`; the needs-triage issue and the stale issue appear as needs attention with reasons; the PR goes to bulk unattended review. The outcomes report lists every attention item exactly once with posted / needs attention / skipped.

## 5. Kill-switch refuses everything (US3, FR-015)

Write the throwaway config:

```yaml
automation:
  repositories:
    <you>/<sandbox>:
      unattended: never
```

Run the same `--unattended` command, then `reply issue#N --unattended` directly.

Expected: both stop before any collection or read, each with the one-line error naming the repository and the config key. Remove the entry and both run again.

## 6. Both posting modes carry the line (FR-012)

Repeat step 4 once with `posting: {mode: marker-free}` and once with `posting: {mode: markers}` in the throwaway config.

Expected: the posted reply ends with the disclosure line in both runs; the markers run adds nothing else to the reply.

## 7. Certainty gates the reply (FR-009, FR-010)

Seed one Inferred item (a stale-labeled issue with a close date) and one Uncertain item (an item whose decisive context the collector cannot read).

Expected: neither receives a reply; the outcomes report carries their reasons (the stale one surfaces the decision "comment with substance or let it close").

## 8. No-checkout degradation (FR-003, FR-008)

Run step 4 from `$HOME` with `--repo <you>/<sandbox>` and no checkout.

Expected: review, triage and issue items are needs attention with that reason; replies still post.
