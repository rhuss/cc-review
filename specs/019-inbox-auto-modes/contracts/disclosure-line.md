# Contract: Disclosure Line

**Date**: 2026-12-16 | **Plan**: [../plan.md](../plan.md) | **Data model**: [../data-model.md](../data-model.md)

## Text and placement

The line is fixed:

```markdown
_Source: cc-review unattended run_
```

It is appended as the final line of the comment, separated from the body by a blank line, by the posting step after the mechanical body fixes. Wording is never configurable (FR-012).

## Where it applies

| Posting path | Carries the line |
|---|---|
| Unattended reply mode (local run, user's login) | yes |
| Local unattended issue assessment (`issue N --unattended` through `ci.py finish`) | yes, gated by the explicit local-unattended run kind (research R-006) |
| Unattended triage thread replies | no, until the follow-up change that unlocks them together with the triage hand-off gate (research R-008) |
| Any interactive post (draft a human approved) | no; approved text is posted unchanged, per reply's existing invariant |
| CI runs (bot account) | no; CI requests never carry the local-unattended run kind and CI output is byte-for-byte unchanged (FR-013) |
| Reviews | already satisfied by the attribution sentence and `_Source:` finding lines; nothing is added |

## Invariants

- Present in **both posting modes** (marker-free and markers): the line is disclosure in the sense of spec 018's amendment 1.0.1, not a marker, so mode resolution never removes it.
- Exists for the reader, not for cc-review: nothing reads it back, it carries no state, and it is never used for continuity, dedup, or "already posted" checks.
- Documented in `docs/markers.md` (the marker and disclosure document) in the same change that introduces it, per the constitution's documentation requirement.
- Test coverage asserts presence on every local unattended post path and absence on every interactive and CI path, across both posting modes.
