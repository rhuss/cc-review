# Contract: Kill-Switch

**Date**: 2026-12-16 | **Plan**: [../plan.md](../plan.md) | **Data model**: [../data-model.md](../data-model.md)

## Config shape

`~/.cc-review/config.yml`, user config layer only (never project config; a checkout anyone can write must not influence unattended posting):

```yaml
automation:
  repositories:
    ai-openshell/openshell:
      unattended: never
```

`never` is the only accepted value. There is no `always`, no global default, and no per-run override flag: the `--unattended` flag is the consent, the kill-switch is the exception. Absence of the entry means the flag governs. An invalid repository key or value is a config error reported at gate time.

## Resolver

`posting_mode.py unattended-gate --repo owner/name`

| Exit | Meaning | Output |
|---|---|---|
| 0 | allowed | nothing |
| 3 | kill-switch set | one line: `Error: unattended posting is disabled for <owner/name> (automation.repositories.<owner/name>.unattended in ~/.cc-review/config.yml).` |
| 2 | usage or config error | the existing config-error format of `posting_mode.py` |

The resolver reads only the user config file, validates the repository against the existing pattern, and never touches the network.

## Check timing and entry points

The check runs at startup, before any collection or thread read, in every unattended posting path:

1. `inbox --unattended` (before the collector runs; a cron log shows the error immediately),
2. `reply <target> --unattended` (direct or handed off),
3. `review --bulk --prs ... --unattended` and `triage --bulk --prs ... --unattended`,
4. `issue N --unattended`.

On exit 3 the command stops with the resolver's error line as its message; nothing is read, posted, or changed. In an interactive `--auto` run the gate does not apply (no unattended posting happens there).

## Rationale boundaries

The kill-switch protects repositories whose rules forbid AI disclosure from receiving auto-posted comments under the user's personal login; it is deliberately per-repository, user-level, and one-directional (it can only disable). See research R-003 for the rejected alternatives.
