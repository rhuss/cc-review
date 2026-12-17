# Research: Inbox Auto Modes

**Date**: 2026-12-16 | **Plan**: [plan.md](plan.md)

Grounded in the codebase as of branch `019-inbox-auto-modes` (main plus this spec) and the spec 018 phase 1 implementation on branch `018-posted-marker-modes` (commit b4abde6, `posting_mode.py`, local record store). No NEEDS CLARIFICATION markers remained after planning; every decision below was settled from the feature spec, the brainstorm session (brainstorm/27-inbox-auto-modes.md) or direct code inspection.

## R-001: Where the flags are parsed

**Decision**: `inbox.py` gains `--auto` and `--unattended` as store_true arguments and echoes both in its one-line JSON summary; the command flow (inbox.md) reads them from that summary.

**Rationale**: The invocation contract (one simple command, every user argument a single-quoted word) requires the collector to accept the flags; argparse rejects unknown arguments today, so an unparsed flag would abort collection. Echoing them in the summary keeps the command flow honest about the effective mode and lets harness approval-prefix matching keep working.

**Alternatives considered**: Parsing the flags only in the command file (rejected: the invocation would still pass them to `inbox.py`, which would exit with a usage error); a separate mode argument like `--mode auto` (rejected: two flat flags match the vocabulary of the other commands, where `--unattended` already exists).

## R-002: The action mapping lives in the prompt layer

**Decision**: The assessment-to-action mapping (FR-002) is written as rules in `inbox.md`, not computed by a script. The plan line format, the confirmation protocol and the outcomes report format are part of the same command file; `tests/run.sh` gains contract checks over the command text, as it already does for first-line contracts.

**Rationale**: The mapping consumes the semantic assessment the model produced in section 3 of the report (next step, certainty, triage state). A script cannot re-derive that from the snapshot without duplicating the model's judgment; the existing pattern (tour recording rules in 6c/6e) is likewise prompt-level with fixture tests around it.

**Alternatives considered**: A `plan.py` script computing the plan from snapshot fields (rejected: it would need the model's assessment as input anyway, so it would only reformat, while adding a second authority that can drift from the report; FR-019 forbids a plan that contradicts the report).

## R-003: Kill-switch resolver and config location

**Decision**: `posting_mode.py` (018 phase 1) gains an `unattended-gate --repo owner/name` subcommand. It reads only `~/.cc-review/config.yml` and exits 0 when unattended posting is allowed, 3 when the repository's kill-switch is set (printing a one-line error naming the repository and the config key), 2 on usage errors. The config key follows 018's shape: `automation.repositories.<owner/name>.unattended: never`.

**Rationale**: The kill-switch must be checked by four entry points (inbox, directly invoked reply, review/triage bulk unattended, issue unattended), so it belongs in one resolver, and `posting_mode.py` already owns this config file, its repository pattern and its layering. User-level config only: a project checkout anyone can write must never influence whether unattended posting happens, and the kill-switch's only direction is "off", which is the user's knowledge about a repository, not the repository's own.

**Alternatives considered**: A separate `unattended_gate.py` script (rejected: duplicates config reading and repo validation for no gain); allowing the kill-switch in project config (rejected: a checkout is untrusted input); making the kill-switch also a global default-off switch for all unattended modes (rejected: the flag is the consent, the kill-switch is the exception; a global switch would recreate the opt-in model the spec's owner rejected).

## R-004: The Source line wording

**Decision**: `_Source: cc-review unattended run_`, appended as the final line of the posted comment, separated from the body by a blank line.

**Rationale**: Matches the existing `_Source: {source_agent}_` house pattern (review findings), is short enough not to dominate short replies, and states the one fact the reader needs: this comment was produced by an unattended cc-review run, so no human approved the text.

**Alternatives considered**: `_Source: posted automatically by cc-review (no human review)_` (rejected: long, and parentheticals read as boilerplate); naming the model or the harness (rejected: the reader cares about the automation fact, not the vendor; the constitution's spirit is minimal posted text); making the wording configurable (rejected: FR-012 forbids it).

## R-005: Where the Source line is appended

**Decision**: At the posting step, never in the draft. In `reply.py`, the `post` subcommand appends the line when the run is unattended (the unattended flag reaches `post`), after `prepare_body`'s mechanical fixes. In `ci.py`, the `finish` path appends it only for local unattended runs (R-006). Interactive drafts never carry the line, so the text a user approves is exactly the text posted, unchanged from today.

**Rationale**: The line marks who posted without approval; a human-approved comment does not need it and must not silently change at post time. Appending after `prepare_body` keeps the dash and formatting repairs applied to the whole comment consistently.

**Alternatives considered**: Appending in the draft phase (rejected: the interactive approval invariant "approved text equals posted text" would break); a wrapper script around `gh` (rejected: `reply.py` and `ci.py` already own their posting steps; a wrapper adds a fourth posting path).

## R-006: Distinguishing local unattended runs from CI in the shared path

**Decision**: The local `issue N --unattended` path passes an explicit run kind to `ci.py finish` (a `--run-kind local-unattended` flag on the finish invocation, or the equivalent field in the proposal context), and only that kind appends the Source line. CI dispatch requests never carry the flag and their output is byte-for-byte unchanged.

**Rationale**: `unattended.md` routes single-item unattended issue assessment through `ci.py prepare/finish`, the same code CI uses, so the gate must be an explicit input rather than environment sniffing; an explicit flag is testable and cannot misfire on CI runners that happen to look local.

**Alternatives considered**: Detecting `GITHUB_ACTIONS` (rejected: posting_mode.py already uses it for mode resolution, but the Source-line rule is about who initiated the run, not where it executes; a self-hosted CI runner blurs it); posting the Source line for CI too (rejected: FR-013 forbids changing CI output; CI posts as the bot account, whose identity already discloses automation).

## R-007: Explicit-only determination

**Decision**: The Explicit/Inferred/Uncertain certainty comes from the report's section 3 discipline, unchanged. The plan records it per reply item, and only Explicit items reach the unattended reply mode; Inferred and Uncertain items become `needs_attention` with their reason. Fixture tests cover all three branches for the mapping (the existing inbox fixtures lack an `uncertain: true` item, a known gap recorded in `brainstorm/idea-inbox.md` as `uncertain-certainty-fixture-coverage`; this feature adds such a fixture).

**Rationale**: Reusing the report's certainty keeps one authority (FR-019) and makes the fail-closed rule mechanically checkable in fixtures. A stale item is Explicit by the table but is carved out by FR-010 before the reply mode is ever invoked.

**Alternatives considered**: Recomputing certainty in the plan step (rejected: two authorities, drift risk); asking the model to "rate confidence" at reply time (rejected: not anchored to the collected evidence the way the table is).

## R-008: The triage gate and its unlock

**Decision**: In `--unattended`, the mapping sends triage items to `needs_attention` with a fixed reason ("triage replies carry no visible disclosure yet"), and no code path exists yet for unattended triage replies carrying the Source line. The unlock is a deliberate follow-up change after spec 018 phase 3 lands: that change adds the Source line to the unattended triage reply path and removes the gate, in one commit.

**Rationale**: The gate exists because of the disclosure anti-goal, not because of bulk mechanics; making the unlock automatic (for example keyed off `posting_mode.py`'s `still_posts` table) would couple it to marker removal, which is a different concern (a triage reply can be marker-free and still carry no disclosure). A named follow-up keeps the dependency visible in the spec's task list instead of hiding it in inference.

**Alternatives considered**: Gating on `still_posts` (rejected: wrong signal, see above); shipping unattended triage replies without the Source line now (rejected: violates FR-012 and the anti-goal).

## R-009: Sequencing against spec 018

**Decision**: This feature is implemented on top of spec 018 phase 1 only: `posting_mode.py` (config layer, mode resolution, and the new `unattended-gate` subcommand), the local record store, the reply posting-mode conversion, constitution amendment 1.0.1 and `docs/markers.md`. The 019 branch rebases onto main after 018 phase 1 merges; nothing in 019 touches review or triage posting beyond the kill-switch check they already run.

**Rationale**: FR-012's disclosure line rides on 018's disclosure definition; the kill-switch reuses 018's config file and repo pattern; reply's unattended mode builds on 018's reply conversion. Reviews are the one delegated command that may run unattended from day one because their posts already carry the attribution sentence.

**Alternatives considered**: Implementing against pre-018 main (rejected: two config layers and two reply posting paths would be built and then thrown away); waiting for all of 018 including phases 2 and 3 (rejected: phase 1 is the actual dependency; phases 2 and 3 only affect the triage gate's unlock).
