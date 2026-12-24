# Deep Review Findings

**Date:** 2026-12-21
**Branch:** 019-inbox-auto-modes
**Rounds:** 2 (plus a stage-1 spec compliance review)
**Gate Outcome:** PASS
**Invocation:** quality-gate (speckit.spex-gates.review-code via the after_implement hook)

## Summary

| Severity | Found | Fixed | Remaining |
|----------|-------|-------|-----------|
| Critical | 1 | 1 | 0 |
| Important | 12 | 12 | 0 |
| Minor | 15 | 15 | 0 |
| Notable | 8 | - | 8 (captured to brainstorm/idea-inbox.md) |
| **Total** | **36** | **28** | **8** |

**Agents completed:** 5/6 (Goal Alignment skipped: no PR found)
**Agents failed:** none
**External tools:** CodeRabbit (3 findings + 1 unverified, discarded: refuted by the contract's startup-only kill-switch timing), Codex (10 findings), Copilot (disabled in config)

Stage 1 spec compliance: **96.3%** (26 of 27 live requirement items). All 19 functional requirements compliant; one edge case (an acceptance-only PR mapping to Skip) contradicts FR-002, the clarification session, the contract's mapping table and the brainstorm decision, all of which the implementation follows. That spec-internal inconsistency is an evolution candidate, not a code gap.

## Findings

### Round 1 (5 review agents + CodeRabbit + Codex)

#### FINDING-1: the unattended-gate could exit 1, a code no caller documents
- **Severity:** Important (reported by four reviewers independently)
- **Confidence:** 85
- **File:** review/core/scripts/posting_mode.py
- **What was wrong:** An unreadable user config (`yq` missing, invalid YAML) exited 1, while the contract table and all four command-file gate sections enumerate only 0, 2 and 3.
- **Why this matters:** The kill-switch is the feature's safety mechanism; an unspecified exit code leaves the fail-closed behavior to model improvisation.
- **How it was resolved:** The gate translates unreadable-config failures to exit 2 (config error); every gate section now stops on any non-zero exit with the resolver's one `Error:` line. Tests pin the exit code and message.

#### FINDING-2: overlapping unattended sweeps could double-post replies
- **Severity:** Important
- **Confidence:** 75
- **File:** review/core/scripts/reply.py
- **What was wrong:** Two overlapping `inbox --unattended` runs (cron misconfiguration) could each post a differently-worded reply to the same thread: no cross-run exclusion, per-run-directory locks, byte-identical-body record guards, and the change check hides the viewer's own comments.
- **Why this matters:** Duplicate public automated comments are exactly the accident the disclosure design exists to prevent.
- **How it was resolved:** An unattended post settles-or-refuses on ANY open attempt on the same item/surface (regardless of body hash): confirmed becomes already-posted, unconfirmed becomes needs attention (exit 4, no post).

#### FINDING-3: the disclosure line could be hidden by the draft's own ending
- **Severity:** Important
- **Confidence:** 80
- **File:** review/core/scripts/reply.py, review/core/scripts/ci.py
- **What was wrong:** A draft ending inside an unclosed code fence or an unbalanced HTML comment made the appended `_Source:` line render inside code or vanish, while the comment still posted.
- **Why this matters:** FR-012 makes the visible line the property that legitimizes unattended posting; thread content inducing such a draft would suppress it.
- **How it was resolved:** `posting_mode.disclosure_safe` (fence balance per CommonMark, HTML-comment balance outside code, inline code masked) fails closed in both posting paths. Tests pin each refusal with zero gh calls.

#### FINDING-4: the kill-switch was prompt-only on four of five entry points
- **Severity:** Important
- **Confidence:** 72
- **File:** review/core/scripts/inbox.py, review/core/scripts/ci.py
- **What was wrong:** Only reply.py enforced the gate in code; a model skipping the prompt step could collect and hand off unimpeded.
- **How it was resolved:** inbox.py gates before any collection (on `--repo` before any network call, else on the canonical resolved repository) and ci.py `local_assess` gates itself. The bulk shell machinery remains prompt-level (recorded as a Notable follow-up).
- **External tool analysis (Codex):** also flagged the renamed-repository case; the canonical-name resolution covers it on both paths.

#### FINDING-5: the local issue assessment could post without the disclosure line
- **Severity:** Important
- **Confidence:** 72
- **File:** review/core/scripts/ci.py
- **What was wrong:** The disclosure depended entirely on the model passing `--run-kind local-unattended`; a local `finish` without the flag posted silently undisclosed.
- **How it was resolved:** `local_assess` (exclusively the `issue N --unattended` path) requires the flag and refuses without it, so the disclosure is structurally guaranteed. CI never reaches the path (run_kind cleared under `GITHUB_ACTIONS`).

#### FINDING-6: the automatic mapping missed reviewer triage
- **Severity:** Important (CodeRabbit major)
- **Confidence:** 75
- **File:** review/core/commands/inbox.md
- **What was wrong:** The 7a triage row covered only feedback on the user's own PR; a PR needing reviewer triage (owned unresolved cc-review findings on another author's PR, per the shared assessment) mapped to Skip.
- **How it was resolved:** The row now derives from the shared assessment's triage eligibility, both roles. The mapping fixture already exercised the reviewer case (PR #203).

#### FINDING-7: a resumed unattended bulk run bypassed the gate
- **Severity:** Important (Codex P1)
- **File:** review/core/commands/bulk.md
- **What was wrong:** The gate ran only when the invocation itself resolved to unattended mode; a deferred-mode `--bulk --resume` of an unattended run skipped it.
- **How it was resolved:** The Kill-Switch section gates a resumed run whose recorded mode is unattended, whatever flags the resuming invocation gave.

#### FINDING-8 through FINDING-22 (Minor, all fixed in round 1)
- Disclosure text defined twice (posting_mode.py now owns it; reply.py and ci.py alias it).
- reply.py collect ran the gate twice unconditionally (now: once, plus once more only when the resolved repository differs).
- `refresh` dropped `posting_flag` while carrying the new `unattended` (both carried now).
- inbox.md's boundaries did not enumerate the gate's canonical-name lookup (both bullets amended).
- reply.md's posting-mode resolution had two trigger points with no disambiguation (the unattended section now owns it as startup check 2).
- issue.md's interface line omitted `--markers`/`--no-markers`/`--unattended`.
- The plan-Skip to needs-attention outcome mapping was implicit (7g states it).
- The plan confirmation did not honor the 6e OpenCode shell-form guard on revised confirmations (7c does).
- Unknown-outcome reply errors were classified failed (now needs attention, run directory kept).
- Snapshot recovery matched only repository/type/number (now also the run mode).
- The disclosure footer broke cross-mode duplicate matching (variant matching, both directions after round 2).
- `RecordBusy` escaped `local_assess` with a traceback (wrapped into a CIError needs-attention outcome).
- The quickstart's full-sweep step contradicted the no-checkout restriction (now requires the checkout).
- Test gaps: end-to-end flag echo, typed-without-repo gate refusal, acceptance-split and empty-group pins, unreadable-config exit, refresh carry-over (all added).

### Round 2 (re-review of the fix round)

#### FINDING-23: the dedup fix broke the record's own attempt bookkeeping
- **Severity:** Critical (introduced by FINDING-19's round-1 fix)
- **Confidence:** 95
- **File:** review/core/scripts/reply.py
- **What was wrong:** `record_hash` picked the lexicographically smaller of the two body hashes, so `record.finish`/`record.abandon` filters missed the run's own attempt: no posts entry was recorded, the attempt stayed open forever, and a later differently-worded unattended reply was refused or mislabeled.
- **Why this matters:** FR-010's never-send-again guarantee stopped covering the item; the round-1 overlap protection then fired on the run's own leftovers.
- **How it was resolved:** `record_hash` is the hash of the full transmitted body (what `record.begin` stores); the widened `body_hashes` serves only the matching lookups. A regression test asserts the attempt closes and a posts entry exists after a successful unattended post.

#### FINDING-24, FINDING-25, FINDING-26 (Minor, fixed in round 2)
- The fence scanner accepted any fence-char-leading line as a closer (now: same character, at least the opener's length, trailing whitespace only, per CommonMark).
- Inline code spans were counted for comment markers, refusing legitimate replies explaining comment syntax (now masked; indented code blocks remain counted, fail-closed).
- The cross-mode dedup comment claimed symmetry the interactive side did not deliver (now two-directional, both directions tested).

## Notable Observations

Captured to `brainstorm/idea-inbox.md`: durable accounting for interrupted sweeps; a per-repository unattended sweep lock; mechanical kill-switch calls in the bulk shell machinery; the `interactive: false` config versus the interactive hand-off promise; disclosure on unattended review side comments; the failed-to-needs-attention contract wording; the mapping fixture's one-directional coupling to inbox.py's schema.

## Goal Alignment

Skipped (no PR found for this branch).

## Post-Fix Spec Coverage

| Requirement | Implementation | Status |
|-------------|----------------|--------|
| FR-001 report identical in all modes | inbox.md Run Modes; collector untouched | ✓ |
| FR-002 fixed mapping (both triage roles, acceptance split, Assess split) | inbox.md 7a | ✓ |
| FR-003 no-checkout restriction | 7a checkout rule | ✓ |
| FR-004 plan format | 7b | ✓ |
| FR-005 one confirmation | 7c | ✓ |
| FR-006 tour-identical hand-offs | 7d | ✓ |
| FR-007 all items at once | 7d | ✓ |
| FR-008 unattended execution, fixed order, triage gate | 7f | ✓ |
| FR-009 Explicit-only auto replies | 7a + 7f | ✓ |
| FR-010 never reset a stale timer | 7a + 7g | ✓ |
| FR-011 outcomes report, closed vocabulary | 7g | ✓ |
| FR-012 disclosure on every local unattended post, never hideable | reply.py, ci.py, posting_mode.disclosure_safe, docs/markers.md | ✓ |
| FR-013 CI output unchanged | run-kind cleared under GITHUB_ACTIONS; CI dispatch never passes it | ✓ |
| FR-014 unattended reply mode, fail-closed, replaces the refusal | reply.md Unattended Reply Mode + reply.py | ✓ |
| FR-015 kill-switch at every entry point before any collection | inbox.md+inbox.py, reply.md+reply.py, bulk.md, unattended.md, ci.py | ✓ |
| FR-016 both flags behave as unattended | inbox.py | ✓ |
| FR-017 Assess never in --unattended | 7a + 7f | ✓ |
| FR-018 non-interactive --auto prints and stops | 7e | ✓ |
| FR-019 plan never contradicts the report | 7a | ✓ |

## Test Suite Results

| Round | Command | Result |
|-------|---------|--------|
| Pre-fix | bash tests/run.sh | 2207 passed, 0 failed |
| After round 1 | bash tests/run.sh | 2210 passed, 0 failed |
| After round 2 (final, HEAD 0f0b471) | bash tests/run.sh | 2210 passed, 0 failed (220 tests; the round-2 test additions run inside their suites, which the runner counts as one check each) |

Round-3 verification agent: PASS, no new findings (two below-the-bar observations recorded in this file's Notable context: the abandon-filter branch shares the now-regression-tested record_hash, and the inline-code masking deviation from CommonMark backtick rules is provably fail-closed in every reachable case).

## Remaining Findings

None at Critical or Important severity. The spec's acceptance-only-PR edge case remains in tension with FR-002 (see stage 1); resolve it with a spec evolution if the edge case is meant literally.
