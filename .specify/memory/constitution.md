# cc-review Constitution

## Core Principles

### I. Minimal Posted Markers

Everything cc-review posts to GitHub (reviews, inline comments, thread replies, issue and pull
request comments) is read by people, often on projects the user does not maintain. Text that exists
for cc-review rather than for those readers is noise to them, and some projects forbid it.

- New features MUST NOT add markers to posted content. A marker is hidden or machine-only text
  that exists for cc-review's own state: hidden HTML comments (`<!-- cc-review... -->`), tool
  signatures, or similar. `_Source:` lines and the attribution sentence are disclosure (visible
  provenance written for the reader), not markers.
- Markers that existed when this principle was ratified MAY stay until a spec removes, shrinks or
  replaces them.
- The allowed set of markers is minimal: state markers that readers would not take for noise, each
  used only when every marker-free alternative is much worse.
- A change that seems to need state on GitHub MUST first design a marker-free alternative (who
  authored the content, GitHub state such as labels, reviews and threads, or local files). It MUST
  lay out the pros and cons of both options and get the maintainer's explicit approval before
  adopting a marker. The proposal names the marker, its purpose, who reads it and what breaks
  without it.
- One marker document lists every marker cc-review posts, with its purpose and its readers. A
  change that adds, alters or removes a marker MUST update that document in the same change.

Rationale: upstream projects such as ai-openshell/openshell, whose AGENTS.md forbids mentioning AI
agents in issues, find markers and machine blocks unacceptable, and a marker posted by a
contributor can be ignored by cc-review itself (rhuss/cc-review#48). Users must be able to see what
cc-review leaves on GitHub and why. Decided by the maintainer on 2026-12-10.

## Governance

- This constitution takes precedence over feature specs, plans and command documents. Every plan
  checks compliance in its Constitution Check, and reviews of spec and code changes check it too.
- Amendments go through `/speckit-constitution`, need the maintainer's explicit approval, and bump
  the version.
- Versioning follows semantic versioning: MAJOR for removing or redefining a principle, MINOR for a
  new principle or materially expanded guidance, PATCH for clarifications and wording.
- Runtime development guidance lives in `CLAUDE.md` and `AGENTS.md`; where they conflict with this
  constitution, the constitution wins.

**Version**: 1.0.1 | **Ratified**: 2026-12-15 | **Last Amended**: 2026-12-16
