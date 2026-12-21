# Idea Inbox

Ideas captured from code reviews for future brainstorming.

### goal-alignment-skip-behavior

- **Source**: triage
- **Date**: 2026-08-03
- **Reference**: PR rhuss/cc-spex#51 (051-extract-cc-review)
- **Summary**: The spec's user story 1 mentions goal-alignment as a review perspective but doesn't explicitly state it should be skipped when no PR context exists. The behavior is defined in research.md R-005 and tasks.md T015b but not in the spec itself.

> CodeRabbit flagged that FR-003 lists goal-alignment as a required perspective, while the no-PR flow has no defined behavior for it. The downstream artifacts (research.md, plan, tasks) already handle this correctly by skipping goal-alignment without PR context. Consider adding an explicit note to the spec's acceptance scenarios or FR-003 stating that goal-alignment is skipped gracefully when no PR body/issue metadata is available.


### spec-completeness

- **Source**: triage
- **Date**: 2026-08-03
- **Reference**: PR rhuss/cc-spex#51 (051-extract-cc-review)
- **Summary**: Spec and documentation artifacts don't fully reflect implementation decisions around triage removal and skip behaviors.

> When extracting/removing features, update all spec-level references, not just code-level ones. Pattern detected from 3 CodeRabbit findings about gaps between what the spec describes and what the code implements.

### reviewer-schema-single-source

- **Source**: deep-review
- **Date**: 2026-10-13
- **Reference**: 004-reviewer-plugins
- **Summary**: Frontmatter rules live twice, in the jq validator and in reviewer.schema.json, which no code or test reads; the reserved-name list is copied into the script, schema, docs and data model.

> Adding a field or flag means editing four or five places with nothing catching drift. A test that validates fixtures against the schema, or compares the schema's reserved list with CC_REVIEW_RESERVED_NAMES, would keep one source honest.

### goals-report-section-contract

- **Source**: deep-review
- **Date**: 2026-10-13
- **Reference**: 004-reviewer-plugins
- **Summary**: The report's Goal Delivery section is keyed on the generic `goals` context block but assumes goal-alignment's own table output.

> A contributed reviewer declaring `context: [goals]` would trigger the section without producing those tables. A reviewer-declared report-section contract would remove the last reviewer-shaped assumption from the review command.

### command-finding-path-validation

- **Source**: deep-review
- **Date**: 2026-10-13
- **Reference**: 004-reviewer-plugins
- **Summary**: Findings from command reviewers carry a `file` taken verbatim from external tool output and feed the autonomous fix loop without a containment check.

> LLM-backed tools read the untrusted diff and could be steered to emit absolute or `..` paths. Dropping findings whose file is absolute, has a `..` segment, or is not in CHANGED_FILES before the fix loop would close this.

### deterministic-command-output-parsing

- **Source**: deep-review
- **Date**: 2026-10-13
- **Reference**: 004-reviewer-plugins
- **Summary**: The `json` and `delimited` formats have no deterministic converter, so the orchestrator must read whole tool output; detection also runs for reviewers later disabled by config or --no-external.

> A shipped parse-command-output.sh for json/delimited would keep tool output out of the orchestrator's context, and passing config-disabled names to discovery would skip their network auth probes.

### timeout-process-group-detach

- **Source**: deep-review
- **Date**: 2026-10-13
- **Reference**: 004-reviewer-plugins
- **Summary**: The perl timeout backend now leaves the caller's process group like coreutils timeout, so a harness interrupt no longer reaches a running tool; it stops at its own bound.

> Recording the timeout wrapper's PID so the orchestrator can send TERM (now forwarded to the tool's group) would allow prompt cancellation of slow external reviewers.

### bulk-worktrees-outside-tree

- **Source**: deep-review
- **Date**: 2026-10-25
- **Reference**: 005-bulk-review-triage
- **Summary**: Bulk worktrees and run state live inside the user's working tree, and finished or abandoned runs are kept forever with no retention.

> Tools that ignore nested .gitignore files (linters, test runners, IDE indexers) see full nested checkouts while a run keeps them; placing worktrees under the git common dir and offering a prune option for old runs would bound disk use and avoid that.

### explicit-prs-canonical-equivalence-test

- **Source**: deep-review
- **Date**: 2026-11-06
- **Reference**: 012-inbox-tour-orchestration
- **Summary**: The explicit `--prs` selector test asserts only `.assessment.review.eligible == true`, not that the explicit path's assessment equals the canonical `pr_actions.py assess` output. SC-004/FR-018 ("no separate selection authority that could diverge") would be more strongly pinned by a canonical-equivalence assertion like `test_bulk_select_shared_roles_and_scope`.

> A single-field truthiness check would still pass if the explicit path's assessment diverged in role/reason/exclusion from the canonical assessor.

### uncertain-certainty-fixture-coverage

- **Source**: deep-review
- **Date**: 2026-11-06
- **Reference**: 012-inbox-tour-orchestration
- **Summary**: No inbox snapshot fixture item exercises the "Uncertain"/"Inferred" certainty branch (every assessment has `uncertain: false`), so `test_certainty_values_are_known` is a near-tautology. Add an attention item with `uncertain: true` to give the uncertain-responsibility report branch (FR-003) concrete coverage.

> A report/collector change that mishandled uncertain items would have no fixture to surface it.

### user-defined-named-profiles

- **Source**: presentation prep
- **Date**: 2026-11-06
- **Reference**: review/core/scripts/resolve-config.sh (profile lookup)
- **Summary**: `--profile <name>` only resolves bundled profiles in `review/config/profiles/` (quick, thorough, ci); a user or project cannot add their own named profile.

> Look up `<name>.yml` in the project config directory and the user config directory first, then fall back to the bundled profiles, so a team can ship `--profile security-audit` with its repo. Open points: precedence when a project profile shadows a bundled name, listing all available profiles (with their source) in the "unknown profile" error, and whether `init` should scaffold an example profile. Today's workaround is `--config path/to/profile.yml`.

### comment-voice-and-template-overrides

- **Source**: presentation prep
- **Date**: 2026-11-06
- **Reference**: review/core/templates/reviewer-voice.md, review/core/commands/review.md (7.5f, 7.5i), review/config/config-template.yml (`pr_posting.voice_profile`)
- **Summary**: `pr_posting.voice_profile` is written by `init` but never read; the posting step always loads the bundled reviewer-voice.md. That file mixes two concerns (prose voice and comment structure), and the summary layout is hard-coded in review.md, so neither tone nor layout can be adjusted without editing the plugin.

> Split the concerns. (1) Voice: make `pr_posting.voice_profile` select the cc-prose voice used to word comments, defaulting to the bundled `reviewer` voice; keep only tone guidance in the voice file. (2) Layout: add separate settings such as `pr_posting.comment_template` and `pr_posting.summary_template` that point to a project or user file and fall back to the bundled layout. Keep the what/why/fix elements, the source footer and the run-id marker mandatory regardless of template, since they carry the comments' value and the follow-up machinery depends on the marker. Validate custom templates for the required placeholders before posting.

### critic-merge-weak-upgrade

- **Source**: presentation prep
- **Date**: 2026-11-06
- **Reference**: review/core/commands/review.md (Verdict Application, Severity Calibration)
- **Summary**: The critic merge is meant to resolve disagreement toward the lower severity, but a Calibrator upgrade is applied unconditionally, even to a finding the Skeptic marked `weak`.

> The rules cover confirmed + downgrade (downgrade wins) and weak without calibration (drop one level), but a weak finding with a calibrated severity above the original is raised. Either clamp: a `weak` finding never ends above its original severity, or require the Skeptic to confirm before any upgrade. Add a fixture with a weak finding plus an upgrade so the rule is tested. Rare in practice (the Calibrator almost never upgrades), but the talk claims "lower severity wins".

### skeptic-never-removes

- **Source**: presentation prep
- **Date**: 2026-11-06
- **Reference**: review/core/agents/meta-skeptic.md, brainstorm/13-skeptic-false-positives.md
- **Summary**: The Skeptic is supposed to refute findings against the code, but across 6 local runs (128 findings) and the OpenShell runs it removed 0 findings and only marked some as weak, while the user held back 29 findings by hand.

> How it works today: it receives each finding with the reviewer's rationale, confidence and source, reads the cited range plus 20 lines of context, tries to refute it, and answers confirmed, weak or false-positive (false-positive needs cited counter-evidence; confirmed needs nothing). Likely causes: anchoring on the reviewer's narrative, no burden of proof for "confirmed", same model family as the reviewers. Candidate fixes (blind refutation, reachability proof for Critical/Important, cross-vendor second skeptic, a labeled eval set from the OpenShell outcomes) are collected in brainstorm #13.

### enforce-locked-edit-fields

- **Source**: deep-review
- **Date**: 2026-11-06
- **Reference**: 011-review-draft-approval
- **Summary**: FR-016 forbids an approval-time edit from changing paths, lines, the pinned commit or the run marker, but only the LLM instructions enforce it.

> `review_draft.py assemble` could compare the locked fields per slot id against the previous payload of the same inputs key and refuse a change, so the restriction holds by construction like the labels do.

### bulk-issue-api-cost

- **Source**: deep-review
- **Date**: 2026-11-23
- **Reference**: 015-bulk-issue-assessment
- **Summary**: A full `issue --bulk --scan 1000` selection can spend about 1000 of the 5000 hourly GraphQL points before the first assessment.

> Each 20-issue search page asks for the last 100 comments, 50 timeline events, and 50 reviews plus 50 comments per linked PR. Smaller nested pages with a follow-up query only for issues that need it would cut the cost and the risk of server-side timeouts on heavy timelines.

### bulk-run-dir-pruning

- **Source**: deep-review
- **Date**: 2026-11-23
- **Reference**: 015-bulk-issue-assessment
- **Summary**: Bulk issue run directories, request files and snapshots are never pruned.

> An age-based sweep of finished and abandoned runs (like `inbox.sweep_stale_snapshots`) and deleting `comment-request.json`/`label-request.json` after the call would bound the growth.

### run-state-vs-bulk-review-layout

- **Source**: deep-review
- **Date**: 2026-11-23
- **Reference**: 015-bulk-issue-assessment
- **Summary**: `run_state.py` uses a different directory and state layout than the bulk review (`bulk.md`, `bulk-state.sh`).

> The shared-runner refactor (brainstorm #18) will need a migration or a compatibility reader for unfinished review runs.

### fix-worktrees-outside-checkout

- **Source**: deep-review
- **Date**: 2026-11-23
- **Reference**: 015-bulk-issue-assessment
- **Summary**: Fix worktrees and run state live inside the maintainer checkout, one relative path away from its `.git` and ignored files.

> Moving them to the per-user state directory and giving workers only their own item directory would shrink the surface a prompt-injected worker can reach; the helpers' detection cannot see writes to ignored paths.

### report-finishes-as-side-effect

- **Source**: deep-review
- **Date**: 2026-11-23
- **Reference**: 015-bulk-issue-assessment
- **Summary**: `issue_bulk.py report RUN` changes the run status to finished, unlike `report --selection`, which is read-only.

> A separate `finish` step, or a `--finish` flag, would make the report a pure query.

### prompt-only-guarantees

- **Source**: deep-review
- **Date**: 2026-11-23
- **Reference**: 015-bulk-issue-assessment
- **Summary**: SC-001 (one decision prompt per issue), FR-015 (flag embedded instructions), FR-032 (inline fallback warning) and the fix worker's "run nothing" rule are enforced only by prompts.

> A scripted harness eval (a fake model driving the command file) could cover them.

### shared-dash-protection

- **Source**: deep-review
- **Date**: 2026-12-07
- **Reference**: 016-reply-command
- **Summary**: `assessment.repair_dashes` (narrow `CODE_SPANS`) and `reply.prepare_body` (fenced, indented and quoted code, links, reference labels) are two dash-repair engines sharing only `DASH_RULES`; drafts from `issue` pass the weaker one first.

> Moving the masking into one `protect(text)` helper used by both would give every posted draft the same FR-009 protection and stop the two policies from drifting.

### label-timeline-own-alias

- **Source**: deep-review
- **Date**: 2026-12-09
- **Reference**: 017-inbox-labels-triage-state
- **Summary**: The inbox `labelFacts` alias groups the nullable `labels` and `linkedIssues` with the non-null `timelineItems`, so a timeline failure also loses current labels and linked issues.

> A third alias of the same node for the label timeline alone would keep labels, needs-triage and acceptance facts on a timeline failure, still within one request per item.

### follow-ups-term-collision

- **Source**: deep-review
- **Date**: 2026-12-09
- **Reference**: 016-tour-follow-ups-reply-intent
- **Summary**: The inbox's closing "Follow-ups" checklist reuses the word the README and guide already use for incremental PR follow-up reviews.

> A distinct label ("Your follow-ups", "Notes to act on") would avoid a user expecting review follow-ups; FR-006 fixes the name today.

### reply-outcome-coupling

- **Source**: deep-review
- **Date**: 2026-12-09
- **Reference**: 016-tour-follow-ups-reply-intent
- **Summary**: inbox.md 6e maps Reply note outcomes from `reply`'s internal status names (`unknown`, `busy`, `pending`, **Stop**), with no test linking the two files.

> Mapping from the user-facing outcome `reply` states at its end, or a contract test that fails when the two lists drift, would keep the checklist correct when `reply` changes.

### compaction-note-warning

- **Source**: deep-review
- **Date**: 2026-12-09
- **Reference**: 016-tour-follow-ups-reply-intent
- **Summary**: Notes given through the question tool are tool results, which compaction may drop in long bulk runs; the checklist can then be silently incomplete, and nothing tells the user the confirmation is the reliable copy.

> One sentence at the confirmation of a batch that launches a bulk run, and one in README and guide, would surface the known limit until brainstorm #24 reduces it.

### greedy-action-parse

- **Source**: deep-review
- **Date**: 2026-12-09
- **Reference**: 016-tour-follow-ups-reply-intent
- **Summary**: FR-002's rule (actions end at the first comma) turns "reply, review" into Reply with the intent "review", and "reply please" into the intent "please".

> Amending FR-002 so that a remainder made only of action names joined by commas or "and" counts as further actions would fix the common plain-text multi-action answer.

### intent-round-trip-test

- **Source**: deep-review
- **Date**: 2026-12-09
- **Reference**: 016-tour-follow-ups-reply-intent
- **Summary**: The inbox side (single quotes, no escaping, `--intent` last) and the reply side (rest verbatim, strip one pair) of the hand-off are pinned in separate test files that never reference each other.

> One test reading both files would document the coupling SC-004 depends on.

### tour-text-before-questions

- **Source**: walkthrough
- **Date**: 2026-12-10
- **Reference**: 016-tour-follow-ups-reply-intent (RUNBOOK.md steps 6 and 9)
- **Summary**: In the walkthrough session the model wrote no message text between dialogs: the per-item briefings (items 2 to 4, later all items), the reply draft, and the recorded-choices summary appeared only inside question text or previews, although the "Briefing first, then one tool call, then the question" rule asks for message text.

> Structural fixes worked where they target the dialog (the "Your instructions" quote and the recorded-choices summary in the option preview). Briefings need their own design: single-select issue and Discussion questions could carry the briefing in the recommended option's preview, but pull request questions are multi-select and have no preview. Also consider flagging an OpenCode `` !` `` note already at the item's answer, not only at the confirmation, and avoiding the duplicate "Your instructions" quote when no fit question precedes the approval request.

### maintainer-queue-inbox-scope

- **Source**: brainstorm
- **Date**: 2026-12-16
- **Reference**: brainstorm/27-inbox-auto-modes.md
- **Summary**: inbox discovery finds only personally related items (authored, assigned, mentioned, commented, reviewed, review_requested), so a maintainer's incoming queue (all open issues and PRs, optionally label-filtered) never reaches the inbox flow; an accept/decline sweep today only exists through `issue --bulk --search` and `bulk --search`.

> Widen inbox with a maintainer-queue scope: discovery over all open items or a label filter, probably a seen-since-last-run state, and its own assessment semantics (everything is attention by definition, so section 3's "who acts next" changes meaning). It should be part of any potential CI workflow, so CI can run the same maintainer sweep rather than only local runs. The execution modes from brainstorm #27 (`--auto`, `--unattended`, the `Source:` disclosure line, the kill-switch) compose with it; sequence it after specs 018 and 019.

### unattended-sweep-durable-accounting

- **Source**: deep-review
- **Date**: 2026-12-21
- **Reference**: 019-inbox-auto-modes
- **Summary**: An interrupted `inbox --unattended` sweep leaves no durable accounting: the plan and outcomes report live only in the conversation, so a crashed cron run gives the morning reader nothing per-item.

> Write the plan (item link, action, reason) to the snapshot directory before execution and name the file in the outcome message; optionally let the unattended reply mode settle or abandon record attempts older than a threshold when the thread provably has no matching comment.

### unattended-sweep-run-lock

- **Source**: deep-review
- **Date**: 2026-12-21
- **Reference**: 019-inbox-auto-modes
- **Summary**: Overlapping unattended sweeps against one repository are now fail-closed at reply posting (any open attempt on the item refuses), but the sweep itself has no cross-run lock; a per-repository flock checked at `inbox --unattended` startup would refuse the second sweep outright, mirroring bulk's unfinished-run refusal.

### bulk-shell-kill-switch-mechanics

- **Source**: deep-review
- **Date**: 2026-12-21
- **Reference**: 019-inbox-auto-modes
- **Summary**: The bulk machinery's kill-switch check lives only in the command prompt; inbox.py, reply.py and ci.py local_assess now enforce the gate in code, but bulk-state.sh/bulk-apply.sh never call the resolver.

> Add a mechanical `posting_mode.py unattended-gate` call to the bulk scripts that perform the posts, so a skipped prompt step can never post there either.

### interactive-false-config-vs-plan-handoffs

- **Source**: deep-review
- **Date**: 2026-12-21
- **Reference**: 019-inbox-auto-modes
- **Summary**: `--auto` and the tour hand PRs to bulk promising interactive approvals, but a user config `interactive: false` makes the launched bulk run unattended (bulk.md resolves the mode from config when no `--unattended` flag is given), so the delegated run can post without the per-PR approvals the plan promised.

> Either add an explicit interactive override flag to bulk, or state in the inbox hand-off that the launched command follows the repository's configured mode.

### unattended-review-side-comments-disclosure

- **Source**: deep-review
- **Date**: 2026-12-21
- **Reference**: 019-inbox-auto-modes
- **Summary**: An unattended bulk REVIEW can also post continuation replies, resolution replies and PR conversation comments; only the review body carries the visible attribution, so those side comments reach the thread under the user's login without a disclosure line (the disclosure contract treats reviews as satisfied by their attribution sentence).

> Fold visible disclosure into the unattended review side-comment paths, or withhold them in unattended mode, when the triage hand-off unlock (spec 018 phase 3) revisits unattended thread replies anyway.

### failed-outcome-contract-wording

- **Source**: deep-review
- **Date**: 2026-12-21
- **Reference**: 019-inbox-auto-modes
- **Summary**: contracts/unattended-reply.md says the inbox outcomes report maps reply outcomes one to one, but the outcomes vocabulary (posted/needs_attention/skipped) has no failed; inbox.md 7f reconciles this by mapping failed to needs attention with the operational error as the reason.

> Align the unattended-reply contract's outcome wording with the closed inbox vocabulary so the two artifacts stop disagreeing.

### inbox-fixture-coupling-canary

- **Source**: deep-review
- **Date**: 2026-12-21
- **Reference**: 019-inbox-auto-modes
- **Summary**: tests/fixtures/inbox-auto-snapshot.json is a hand-built prompt-input fixture, not a faithful inbox.py output (comment nodes lack ids, PR details lack review connections); the end-to-end flag tests now pin the scope fields a real snapshot carries, but the mapping-consumed assessment and label field names are still only pinned by the fixture itself.

> Extend the end-to-end inbox tests to assert a collected snapshot contains every field name the mapping rules reference (assessment.review.uncertain/complete/eligible, linked_issues[].same_repository, labels[].added_by), so a producer rename fails a test.
