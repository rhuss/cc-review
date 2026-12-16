# Feature Specification: Posted Marker Modes

**Feature Branch**: `018-posted-marker-modes`

**Created**: 2026-12-15

**Status**: Draft

**Input**: User description: "Two posting modes for cc-review. Marker-free (default for interactive runs): no hidden markers in posted GitHub text, state in local records, accepted costs documented. Marker mode (always for CI): one-line markers only where code reads them, payloads only when read. `_Source:` lines and the attribution sentence stay in both modes as reader-facing disclosure. Issue comments: marker-free posts only the reply (assessment kept locally); marker mode keeps a trimmed assessment block. Prominently configurable (global, per-repository override, per-run flag; init asks; the run header states the mode). Marker-free still reads existing markers. Marker inventory with per-marker keep, shrink or replace decisions confirmed by the maintainer, documented in a marker document. Constitution amendment 1.0.1 separating markers from disclosure. Delivered in phases: (1) configuration and mode, issue, bulk issue and reply (rhuss/cc-review#48), constitution fix, marker document; (2) review; (3) triage and bulk. Source: brainstorm/26-posted-marker-modes.md."

## Definitions

- **Marker**: text in posted GitHub content that exists for cc-review's own state rather than for the human reader: hidden HTML comments such as `<!-- cc-review:run-id:... -->`, and any payload they carry.
- **Disclosure**: visible text that tells the reader where content came from: the `_Source: <agent>_` line under a finding and the attribution sentence in a review's details. Disclosure is not a marker.
- **Posting mode**: either **marker-free** (no markers in anything posted; cc-review keeps its state in local records) or **marker mode** (markers on GitHub, so state survives without local files).
- **Local record**: what cc-review remembers on the user's machine about its own earlier actions on a target repository: what it posted, assessed or reviewed, and posting attempts in progress. Local runs keep it in both modes; in marker-free mode it is the only state.
- **Local run**: a command run on the user's machine, either **interactive** (in the user's session, a person can answer prompts) or **unattended** (with `--unattended`, nobody to ask). **CI run**: a run started by the cc-review GitHub workflow, posting as the bot.
- **Target repository**: the GitHub repository (owner/name) that receives the post, regardless of the checkout or directory the command runs from.

## Clarifications

### Session 2026-12-16

- Q: Should the local record and the per-repository mode override both be tied to the GitHub repository that gets the post, shared by every clone and worktree on this machine? → A: Yes. Both are keyed by the target repository (owner/name), stored in the user's own state and configuration outside any checkout, and shared by all clones and worktrees on the machine; they also work for repositories with no local checkout.
- Q: Should the bulk issue run stop posting its run marker (`<!-- cc-review:issue-bulk run=<id> -->`) in marker mode as well, leaving the local attempt record to do its job? → A: Yes, replace it in both modes. The local attempt record, plus the own-comment text match of FR-010, finds the run's own comment after a crash and keeps it from counting as a maintainer reply.
- Q: When this machine's local record and a marker already on GitHub disagree about the same pull request or issue, which one should cc-review believe? → A: "Already done" checks (posted, assessed, own thread, replied) count when either source says so; for the reviewed range, the most recent review wins, whichever source recorded it.
- Q: How long should cc-review keep local records before deleting them? → A: Until the user deletes them; no automatic pruning. The documentation names where the records live and what deleting them costs.
- Q: When cc-review checks whether an interrupted run already posted a comment, which of the user's comments on that item should it compare the text against? → A: Only the user's comments on the item created at or after the attempt record started; older comments never count as a match. (Plan review, same day: a 120-second allowance for clock differences between the machine and GitHub was added, approved by the maintainer.)

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Plain issue replies on projects I don't maintain (Priority: P1)

A contributor assesses a bug report in an upstream project they do not maintain and posts the reply cc-review helped them draft. Today the posted comment carries a collapsed assessment block with a verdict and evidence plus a hidden JSON comment, which made one comment 11.5 KB for a 1.9 KB reply and runs into the project's rule against AI traces. With marker-free mode (the interactive default), the posted comment is exactly the reply the user approved. The assessment stays on the user's machine, so later runs still know the issue was assessed.

**Why this priority**: this is the case that triggered the work (rhuss/cc-review#48), it affects every upstream project the user contributes to, and it is the first delivery phase.

**Independent Test**: run the single issue assessment and hand the draft to the reply command on a test issue in a repository where the user has read access only; the posted comment equals the approved reply text, and a second bulk issue run skips the issue as already assessed from the local record.

**Acceptance Scenarios**:

1. **Given** marker-free mode and a drafted issue reply, **When** the user approves it, **Then** the posted comment contains only the reply text: no collapsed assessment block, no hidden comment, no run marker.
2. **Given** an issue the user assessed in marker-free mode, **When** a later bulk issue run on the same machine selects issues, **Then** it treats the issue as already assessed and reports why it skipped it.
3. **Given** a bulk issue run in marker-free mode interrupted right after posting a comment, **When** the run resumes, **Then** it does not post the comment again.
4. **Given** marker-free mode, **When** the user approves a reply, **Then** the approval prompt showed exactly the text that is posted.

---

### User Story 2 - See and choose the posting mode (Priority: P1)

The user decides once, in one obvious place, which mode cc-review uses, can override it for a single repository or a single run, and sees the active mode at the start of every run. Setup asks the question explicitly instead of hiding it in a default.

**Why this priority**: the mode changes what is posted under the user's name; a setting the user cannot see is an anti-goal. Story 1 depends on it.

**Independent Test**: with no configuration, run a posting command and read its first line; set a global value, a per-repository override and a per-run flag in turn and confirm which one wins each time; run setup and confirm it asks for the mode.

**Acceptance Scenarios**:

1. **Given** no mode configured, **When** an interactive posting command starts, **Then** it uses marker-free mode and its first line says so.
2. **Given** a global setting and a different per-repository override for the current repository, **When** a command runs there, **Then** the per-repository value applies and the first line names the mode and where it came from.
3. **Given** any configuration, **When** the user passes the per-run mode flag, **Then** that run uses the flag's mode and no later run is affected.
4. **Given** a first-time setup, **When** the user runs the setup command, **Then** it asks which mode to use for interactive runs and explains both modes in one or two sentences each.
5. **Given** marker-free mode and a command whose conversion is not delivered yet, **When** it runs, **Then** its first line says which markers that command still posts.

---

### User Story 3 - Marker mode posts only markers that something reads (Priority: P2)

In CI, which always runs in marker mode, and in interactive runs where the user chose marker mode, every marker is a single line that a later run actually reads, and it carries a payload only when the payload is used. The issue assessment keeps a short visible block (summary and recommendation) and loses the hidden JSON that nothing reads.

**Why this priority**: it lowers noise in the repositories where markers stay, and it is a precondition for documenting a minimal set.

**Independent Test**: post an issue assessment and a review in marker mode on a test repository; every hidden line in the posted text appears in the marker document with a named reader, and the assessment comment has no hidden JSON.

**Acceptance Scenarios**:

1. **Given** marker mode, **When** an issue assessment is posted, **Then** the comment holds the reply, a collapsed block with only summary and recommendation, and at most one single-line assessment marker without a payload.
2. **Given** marker mode and a user whose comment would not count as an assessment for later runs (not a maintainer and not the bot), **When** an issue assessment is posted, **Then** no assessment marker is added, because nothing would read it.
3. **Given** a CI run, **When** the configuration asks for marker-free mode, **Then** the run still uses marker mode and states that CI always does.
4. **Given** marker mode, **When** any command posts, **Then** each marker it adds is on its own line and appears in the marker document.

---

### User Story 4 - Every marker is documented and decided (Priority: P2)

A maintainer or contributor wants to know what cc-review leaves on GitHub and why. One document lists every marker with its purpose, which part of cc-review reads it, what breaks without it, what marker-free mode does instead, and the keep, shrink or replace decision the maintainer confirmed. The constitution's definition matches the decision that disclosure is not a marker.

**Why this priority**: the constitution requires the document, and the per-marker decisions drive stories 3, 5 and 6.

**Independent Test**: compare the set of markers cc-review can post with the entries in the marker document; every one is listed with all fields filled, and none is missing.

**Acceptance Scenarios**:

1. **Given** the marker document, **When** someone looks up any marker cc-review can post, **Then** they find its purpose, reader, the effect of removing it, the marker-free behavior and the confirmed decision.
2. **Given** a change that adds, alters or removes a marker, **When** it is made, **Then** the marker document changes in the same change.
3. **Given** the amended constitution, **When** someone reads Principle I, **Then** it defines markers as hidden or machine-only state text and classifies `_Source:` lines and the attribution sentence as disclosure.

---

### User Story 5 - Marker-free reviews (Priority: P3)

The user reviews a pull request in an upstream project and posts the review in marker-free mode. The review carries its findings with their `_Source:` lines and the attribution sentence, but no hidden run, scope or coverage markers. On the same machine, a follow-up review still knows what was reviewed before and only covers new commits; triage still recognizes the user's own earlier findings.

**Why this priority**: reviews are the most frequent posts, but the review markers carry continuity and ownership, so they follow the issue case as the second phase.

**Independent Test**: post a review in marker-free mode on a test pull request, push a commit, and run a follow-up review on the same machine; the posted review has no hidden lines, and the follow-up covers only the new commit.

**Acceptance Scenarios**:

1. **Given** marker-free mode, **When** a review is posted, **Then** it contains no hidden cc-review lines, and the `_Source:` lines and the attribution sentence are present.
2. **Given** a marker-free review posted earlier on this machine, **When** a follow-up review runs, **Then** it reviews only what changed since the recorded review.
3. **Given** no local record of an earlier review (for example on another machine), **When** a follow-up review runs, **Then** it reviews the whole pull request and says why.
4. **Given** an earlier review posted in marker mode, **When** a marker-free follow-up review runs, **Then** it still reads the existing markers and keeps continuity.

---

### User Story 6 - Marker-free triage and bulk runs (Priority: P3)

The user triages review threads and runs bulk review or triage in marker-free mode. Thread replies and summary comments carry no hidden signatures. cc-review still never resolves a thread it has not replied to, never replies twice to the same thread, and finds its own summary comment to update it.

**Why this priority**: triage depends on the review records from story 5, so it is the third phase.

**Independent Test**: run triage in marker-free mode on a test pull request with open threads, interrupt it after one reply, and resume; posted replies have no hidden lines, no thread gets a second reply, and only replied threads are resolved.

**Acceptance Scenarios**:

1. **Given** marker-free mode, **When** triage posts a thread reply or a summary comment, **Then** the text has no hidden cc-review lines.
2. **Given** a thread without a reply from this triage, **When** triage would resolve it, **Then** it does not resolve the thread.
3. **Given** an interrupted marker-free bulk run, **When** it resumes, **Then** no thread receives a duplicate reply and no comment is posted twice.
4. **Given** no local record of earlier triage activity, **When** triage decides which review threads are the user's own, **Then** it treats the user's own authored review comments as theirs.

---

### Edge Cases

- **Local record missing**: on a new machine, or after the record was deleted, marker-free runs fall back to authorship (everything the user posted counts as theirs), reviews cover the whole pull request, and the run says so.
- **Crash between posting and recording**: a run that cannot tell whether a post went through checks the user's own comments on that item created since the attempt record started (with a 120-second allowance for clock differences) for the same text; if it is still unsure, an interactive run asks the user and an unattended run skips the post and reports it.
- **Unknown mode value**: an unknown value in any configuration level or in the flag stops the run before anything is posted, with a message naming the valid values.
- **Unreadable local record**: a damaged or unreadable record is treated as missing, and the run says so.
- **Mixed history**: an item with posts from both modes keeps working: existing markers are read in both modes, and local records are used in both modes when present. When the two disagree, an "already done" check (posted, assessed, own thread, replied) counts if either source says so, and the most recent review sets the reviewed range (FR-010a).
- **Conflicting settings**: the per-run flag beats the per-repository override, which beats the global setting.
- **Unattended local runs**: they follow the same configuration as interactive runs; they never wait for an answer.
- **CI configured as marker-free**: CI ignores the setting, uses marker mode and states it.
- **Repository the user cannot commit to**: the per-repository override is stored in the user's own configuration, not in the repository.
- **Contributor in marker mode**: markers that later runs would ignore (for example an assessment marker from a non-maintainer) are not posted.
- **Phases not yet delivered**: commands not converted yet keep today's output and their first line names the markers they still post.
- **Drafts handed between commands**: a draft passed from the issue assessment to the reply command already matches the mode; the reply command posts it unchanged.

## Requirements *(mandatory)*

### Functional Requirements

**Modes and configuration**

- **FR-001**: cc-review MUST support two posting modes, marker-free and marker mode, for every command that posts to GitHub: review and triage (single and bulk), issue assessment (single and bulk) and reply.
- **FR-002**: Local runs, interactive and unattended, MUST default to marker-free mode when nothing is configured.
- **FR-003**: CI runs MUST always use marker mode, regardless of configuration and of the per-run flag, and MUST state this when either asks for marker-free mode.
- **FR-004**: Users MUST be able to set the mode globally, override it per target repository in their own configuration, and override it for a single run with a flag; the precedence is flag, then per-repository, then global, then default. The per-repository override that applies is the one for the target repository, not for the checkout the command runs from.
- **FR-005**: An unknown mode value in any configuration level or in the flag MUST stop the run before anything is posted, with a message naming the valid values.
- **FR-006**: The setup command MUST ask for the mode of local runs and explain both modes briefly.
- **FR-007**: Every posting run MUST state its active mode, and where the mode came from, in its first line of output.

**Local records (both modes)**

- **FR-008**: Local runs MUST keep the state they need (posted items, assessments, reviewed ranges, own replies, attempts in progress) in local records that later runs on the same machine read, in both modes. Records are kept per target repository in the user's own state outside any checkout, so every clone and worktree of that repository on the machine, and runs with no checkout at all, share them. In marker mode, markers are posted in addition.
- **FR-009**: A damaged or unreadable local record MUST be treated as missing, and the run MUST say so.
- **FR-009a**: cc-review MUST NOT delete or prune local records on its own; they stay until the user deletes them. The documentation MUST name where they live and what deleting them costs (the effects listed in FR-016).
- **FR-010**: A local run MUST NOT post a comment, review or reply again when its local record, or a text match against the user's own comments on that item, shows an earlier post. The text match MUST consider only the user's comments on the item created at or after the attempt record started, allowing 120 seconds for clock differences between the user's machine and GitHub; older comments never count as a match. The attempt record MUST be written before posting. When neither settles the question, an interactive run MUST ask the user before posting, and an unattended run MUST skip the post and report it.
- **FR-010a**: When a local record and a marker on GitHub disagree, in either mode, a check whether something was already done (posted, assessed, own thread, replied) MUST count as done when either source says so, and the reviewed range for a follow-up review MUST come from the most recent review, whichever source recorded it.

**Marker-free mode**

- **FR-011**: In marker-free mode, posted text MUST contain no markers.
- **FR-012**: Marker-free mode MUST still read markers already present on GitHub.
- **FR-013**: In marker-free mode, an issue comment MUST consist of only the reply the user approved; the assessment MUST be kept locally.
- **FR-014**: Triage in marker-free mode MUST NOT resolve a thread it has not replied to, and MUST recognize the user's own review threads from local records, falling back to authorship when no record exists.
- **FR-015**: Follow-up reviews in marker-free mode MUST use the local record of the last reviewed range when present and MUST review the whole pull request, saying why, when it is absent.
- **FR-016**: The documentation MUST state the costs of marker-free mode: no recognition of earlier cc-review work across machines or after the local record is gone, full re-reviews without a record, and duplicate protection that relies on local records and text matching, which leaves a risk of a second post when a run on another machine meets an earlier post whose text was edited.

**Marker mode**

- **FR-017**: In marker mode, every marker MUST be one line, MUST be read by some part of cc-review, and MUST carry a payload only when a reader uses that payload.
- **FR-018**: In marker mode, the issue assessment comment MUST hold the reply, a collapsed block limited to summary and recommendation, and the assessment marker without a payload.
- **FR-018a**: The bulk issue run marker (`cc-review:issue-bulk run=<id>`) MUST NOT be posted in either mode. The local attempt record, with the own-comment text match of FR-010, MUST find a run's own posted comment after a crash or resume and MUST keep that comment from counting as a maintainer reply when the issue is checked again.
- **FR-019**: In marker mode, cc-review MUST NOT post a marker that later runs would ignore for the posting user (for example an assessment marker from a user whose comments do not count as assessments); the local record still holds that state.

**Disclosure**

- **FR-020**: `_Source:` lines under findings and the attribution sentence MUST stay in both modes, unchanged in content.

**Documentation and governance**

- **FR-021**: A marker document MUST list every marker cc-review can post, with purpose, reader, effect of removal, marker-free behavior and the decision (keep, shrink or replace) confirmed by the maintainer.
- **FR-022**: Each keep, shrink or replace decision MUST be confirmed by the maintainer before the corresponding behavior changes.
- **FR-023**: Constitution Principle I MUST be amended (version 1.0.1) through `/speckit-constitution`, with the maintainer's approval, to define markers as hidden or machine-only state text and to classify `_Source:` lines and the attribution sentence as disclosure.

**Delivery**

- **FR-024**: Delivery MUST follow three phases: (1) modes and configuration, local records, issue assessment, bulk issue assessment and reply, the constitution amendment and the marker document; (2) review; (3) triage and bulk review and triage.
- **FR-025**: Until a command's phase is delivered, the command MUST keep its current output and, in marker-free mode, MUST state in its first line which markers it still posts.

### Key Entities

- **Posting mode**: marker-free or marker mode; resolved per run from flag, per-repository override, global setting or default; CI is fixed to marker mode.
- **Marker**: a hidden line in posted text; has a name, the surface it appears on (review, inline comment, thread reply, issue comment, PR comment), its reader, an optional payload and a confirmed decision.
- **Disclosure line**: visible provenance text (`_Source:` line, attribution sentence); never treated as a marker.
- **Local record**: one per target repository (owner/name) on the user's machine, stored outside any checkout and shared by all its clones and worktrees, written by local runs in both modes; holds what was posted (with the item and text fingerprint), assessments, reviewed ranges, own thread replies and attempts in progress; kept until the user deletes it.
- **Marker document entry**: one per marker; purpose, reader, effect of removal, marker-free behavior, decision.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In marker-free mode, 100% of the text posted by the converted commands contains no hidden cc-review lines.
- **SC-002**: A marker-free issue comment is exactly the approved reply: for the #48 example, the posted comment shrinks from about 11.5 KB to the 1.9 KB reply.
- **SC-003**: Across the tested interruption points (before posting, after posting before recording, after recording), resumed marker-free runs post zero duplicates.
- **SC-004**: Every marker cc-review can post has a complete entry in the marker document; zero undocumented markers.
- **SC-005**: In marker mode, no posted marker carries an unread payload; the hidden part of an issue assessment drops from about 4.8 KB to a single line at most.
- **SC-006**: Users can identify the active mode from the first line of 100% of posting runs and change it with one setting or one flag.
- **SC-007**: CI runs behave as before apart from trimmed payloads: status updates, result deduplication and fixed-thread handling keep working.

## Assumptions

- Local records are per machine and are not synchronized between machines (a non-goal of this feature).
- Local records stay small (an item number, a text fingerprint or a commit range per entry, plus a kept issue assessment of a few kilobytes), so keeping them without pruning stays in the order of megabytes even for thousands of items.
- The per-repository override lives in the user's own configuration, keyed by the target repository, so it works for repositories the user cannot commit to or has not cloned.
- When no local record exists, triage treats the user's own authored review comments as theirs, consistent with the decision in brainstorm #21 (decision B).
- Markers already posted on GitHub stay where they are; this feature does not edit or remove old posts.
- The phase 1 issue markers are decided: the assessment marker is shrunk to one line without payload (FR-018), and the bulk issue run marker is replaced by the local attempt record (FR-018a). The keep, shrink or replace decisions for the review, triage and CI markers are made with the maintainer during planning, from the inventory in brainstorm #26; this spec fixes the rules they must satisfy, not each outcome.
- The names of the configuration key, its values and the per-run flag are chosen during planning.
- The inbox command posts nothing and is unaffected, apart from passing drafts that already match the mode.

## Out of Scope

- Editing or removing markers in posts that already exist on GitHub.
- Synchronizing local records between machines.
- Changes to CI behavior beyond trimming unread payloads.
- Changes to the inbox command, which posts nothing.
