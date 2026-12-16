---
runbook_version: 1
feature: 018-posted-marker-modes
status: passed
mode: light
steps_total: 10
step_results: passed,passed,passed,passed,passed,passed,passed,passed,passed,passed
drafted_at: 7aab548
drafted_fingerprint: 20581957c54b9d78b9fd80dc3cb38756b7f3ebdbcf66e591d061746f23680d55
tested_at: 7aab548
tested_fingerprint: 20581957c54b9d78b9fd80dc3cb38756b7f3ebdbcf66e591d061746f23680d55
updated: 2026-12-16
---

# Try it: Posted marker modes

<!-- runbook-status -->
> **Status:** passed · 10 of 10 steps (10 passed) · Mode: light · Tested at 7aab548 · 2026-12-16
<!-- /runbook-status -->











## What you're testing

cc-review can post to GitHub in two modes: marker-free (the local default, no hidden lines, state
in a local record) and markers (one-line markers a later run reads; CI always uses it). This
jour walks the whole resolution chain first (default, global setting, repository override,
per-run flag, a bad value that stops the run, the CI override, and the still-posts note for a
not-yet-converted command), then shows what actually gets posted in each mode, and finally what
a damaged local record looks like. Everything runs against a throwaway HOME, so your real
configuration and records are never touched.

## Test environment

No fixtures: every step runs locally against throwaway directories under `/tmp`.

## Steps

### Step 1 of 10: The default is marker-free (US2)

**Why this step:** With nothing configured, every local run must resolve to marker-free mode and
say so in its header line.

**Needs:** Nothing.

**Run:**

```
WALK_HOME=/tmp/cc-review-walkthrough; rm -rf "$WALK_HOME" && mkdir -p "$WALK_HOME"
HOME="$WALK_HOME" python3 -B review/core/scripts/posting_mode.py resolve --repo rhuss/cc-review --command issue
```

**What you should see:** One JSON line with `"mode":"marker-free"`, `"source":"default"`, an
empty `still_posts` list and the header `Posting mode: marker-free (default).` No `Error:` on
standard error, exit code 0.

**If you see something else:** `Error: cannot read ~/.cc-review/config.yml` means your real HOME
leaked in (check the `HOME=` prefix); a missing file error means the script path is wrong (run
from the repository root).

**Result:** Passed (agent-run, 2026-12-16). One JSON line: `"mode":"marker-free"`, `"source":"default"`, `still_posts` empty, header `Posting mode: marker-free (default).` Exit 0, no stderr. All three expectations matched exactly.

### Step 2 of 10: A global setting wins over the default (US2)

**Why this step:** One setting in the user config decides the mode for every repository.

**Needs:** Step 1 (the throwaway home exists).

**Run:**

```
WALK_HOME=/tmp/cc-review-walkthrough
mkdir -p "$WALK_HOME/.cc-review"
printf 'posting:\n  mode: markers\n' > "$WALK_HOME/.cc-review/config.yml"
HOME="$WALK_HOME" python3 -B review/core/scripts/posting_mode.py resolve --repo rhuss/cc-review --command issue
```

**What you should see:** `"mode":"markers"`, `"source":"global"`, and the header
`Posting mode: markers (posting.mode in ~/.cc-review/config.yml).`

**If you see something else:** Still `default` means the config file was not written to
`$WALK_HOME/.cc-review/config.yml` (check the `mkdir` ran); a YAML error means the `printf`
output got mangled.

**Result:** Passed (agent-run, 2026-12-16). `"mode":"markers"`, `"source":"global"`, header `Posting mode: markers (posting.mode in ~/.cc-review/config.yml).` Exit 0.

### Step 3 of 10: A repository override wins over the global setting (US2)

**Why this step:** The per-repository override applies to the target repository, matched
case-insensitively, wherever you run from.

**Needs:** Step 2 (the global setting exists).

**Run:**

```
WALK_HOME=/tmp/cc-review-walkthrough
printf 'posting:\n  mode: markers\n  repositories:\n    RHUSS/CC-Review: marker-free\n' > "$WALK_HOME/.cc-review/config.yml"
HOME="$WALK_HOME" python3 -B review/core/scripts/posting_mode.py resolve --repo rhuss/cc-review --command issue
```

**What you should see:** `"mode":"marker-free"`, `"source":"repository"`, and the header
`Posting mode: marker-free (setting for rhuss/cc-review in ~/.cc-review/config.yml).` The key
written as `RHUSS/CC-Review` still matches the lowercase target.

**If you see something else:** `"source":"global"` means the `repositories:` block is not
indented under `posting:`; exit 2 with `not owner/name` means the key lost its slash.

**Result:** Passed (agent-run, 2026-12-16). `"mode":"marker-free"`, `"source":"repository"`: the uppercase key `RHUSS/CC-Review` matched the lowercase target, and the header named the setting. Exit 0.

### Step 4 of 10: The per-run flag beats everything (US2)

**Why this step:** `--markers` forces marker mode for this one run only, whatever the config says.

**Needs:** Step 3 (the repository override exists).

**Run:**

```
WALK_HOME=/tmp/cc-review-walkthrough
HOME="$WALK_HOME" python3 -B review/core/scripts/posting_mode.py resolve --repo rhuss/cc-review --command issue --markers
```

**What you should see:** `"mode":"markers"`, `"source":"flag"`, and the header
`Posting mode: markers (--markers for this run).`

**If you see something else:** An error `use either --markers or --no-markers, not both.` means
both flags were passed; `repository` as the source means the flag was not appended.

**Result:** Passed (agent-run, 2026-12-16). `"mode":"markers"`, `"source":"flag"`, header `Posting mode: markers (--markers for this run).` Exit 0.

### Step 5 of 10: An unknown value stops the run before anything is posted (US2)

**Why this step:** A typo in the setting must fail loudly, naming the valid values, with nothing
on standard output.

**Needs:** Step 1 (the throwaway home exists).

**Run:**

```
WALK_HOME=/tmp/cc-review-walkthrough
printf 'posting:\n  mode: off\n' > "$WALK_HOME/.cc-review/config.yml"
HOME="$WALK_HOME" python3 -B review/core/scripts/posting_mode.py resolve --repo rhuss/cc-review --command issue
```

**What you should see:** Exit code 2, nothing on standard output, and one line on standard
error: `Error: posting mode must be marker-free or markers (found 'off' in posting.mode of
~/.cc-review/config.yml).` A command file that sees this exit stops before posting anything.

**If you see something else:** A JSON line means the old config from step 2 or 3 was still in
place; a different message still names the valid values, which also passes the intent.

**Result:** Passed (agent-run, 2026-12-16). Exit 2, empty stdout, and exactly one stderr line: `Error: posting mode must be marker-free or markers (found 'off' in posting.mode of ~/.cc-review/config.yml).`

### Step 6 of 10: CI always posts markers and says so (US2, US3)

**Why this step:** Under GITHUB_ACTIONS the mode is fixed to markers even when the config and
the flag ask for marker-free.

**Needs:** Step 3 (a config that sets marker-free for the repository).

**Run:**

```
WALK_HOME=/tmp/cc-review-walkthrough
printf 'posting:\n  mode: markers\n  repositories:\n    RHUSS/CC-Review: marker-free\n' > "$WALK_HOME/.cc-review/config.yml"
HOME="$WALK_HOME" GITHUB_ACTIONS=true python3 -B review/core/scripts/posting_mode.py resolve --repo rhuss/cc-review --command issue --no-markers
```

**What you should see:** `"mode":"markers"`, `"source":"ci"`, and the header
`Posting mode: markers (CI always posts markers).` The repository setting and `--no-markers`
are both ignored.

**If you see something else:** `"source":"flag"` or `"repository"` means GITHUB_ACTIONS did not
reach the process (check it is on the same line as HOME).

**Result:** Passed (agent-run, 2026-12-16). With the repository override set to marker-free and `--no-markers` given, the resolver answered `"mode":"markers"`, `"source":"ci"`, header `Posting mode: markers (CI always posts markers).` Exit 0.

### Step 7 of 10: A not-yet-converted command names the markers it still posts (US2)

**Why this step:** Review conversion ships in a later delivery phase, so a marker-free review
run must tell you which markers it still posts on its first line (FR-025).

**Needs:** Step 1 (the throwaway home exists, no config).

**Run:**

```
WALK_HOME=/tmp/cc-review-walkthrough
rm -f "$WALK_HOME/.cc-review/config.yml"
HOME="$WALK_HOME" python3 -B review/core/scripts/posting_mode.py resolve --repo rhuss/cc-review --command review
```

**What you should see:** `"still_posts"` lists `cc-review:run-id`, `cc-review-scope:v1`,
`cc-review-incomplete:v1`, `cc-review-continuation:v1`, `cc-review-triage` and
`cc-review-activity:v1`, and the header ends with ` This command still posts these markers:
cc-review:run-id, cc-review-scope:v1, cc-review-incomplete:v1, cc-review-continuation:v1,
cc-review-triage, cc-review-activity:v1.`

**If you see something else:** An empty `still_posts` with `--command issue` is correct (issue
is converted); a nonempty list for `issue` would be a bug.

**Result:** Passed (agent-run, 2026-12-16). `still_posts` listed all six review markers and the header ended with ` This command still posts these markers: cc-review:run-id, cc-review-scope:v1, cc-review-incomplete:v1, cc-review-continuation:v1, cc-review-triage, cc-review-activity:v1.` Exit 0.

### Step 8 of 10: A marker-free issue comment is the reply only (US1)

**Why this step:** The #48 case: the posted comment must be exactly the approved reply, with no
collapsed block and no hidden line.

**Needs:** Step 1 (the throwaway home exists).

**Run:**

```
WALK_ASSESS=/tmp/cc-review-walkthrough-assessment.json
cat > "$WALK_ASSESS" <<'JSON'
{"body": "Thanks for the clear steps. Could you share the exact command you ran?",
 "assessment": {"kind": "question", "use_case": "", "why": "", "concrete_example": false,
   "check": {"result": null, "note": ""}, "severity": null, "severity_reason": "",
   "alternatives": [], "fit": "", "recommendation": "needs_evidence",
   "recommendation_reason": "We need one concrete example.", "limits": "", "summary": "Needs an example."}}
JSON
python3 -B review/core/scripts/assessment.py render --input "$WALK_ASSESS" --mode marker-free
```

**What you should see:** The reply sentence and nothing else: no `<details>`, no `<!--`, no
`Assessment:` block. Exactly one paragraph.

**If you see something else:** `Error:` output means the assessment JSON is invalid (check the
heredoc copied as one block); a collapsed block means `--mode` was not passed or misspelled.

**Result:** Passed (agent-run, 2026-12-16). The output was exactly the reply sentence `Thanks for the clear steps. Could you share the exact command you ran?` and nothing else: no `<details>`, no `<!--`, no assessment block. Exit 0.

### Step 9 of 10: Marker mode posts a trimmed block and one bare line (US3)

**Why this step:** In marker mode the comment keeps a short visible assessment and ends with a
single marker line without a payload, which is what later `issue --bulk` runs read.

**Needs:** Step 8 (the assessment file exists).

**Run:**

```
WALK_ASSESS=/tmp/cc-review-walkthrough-assessment.json
python3 -B review/core/scripts/assessment.py render --input "$WALK_ASSESS" --mode markers --assessment-marker yes
```

**What you should see:** The reply, then a `<details>` block whose summary line reads
`<b>Assessment:</b> needs an example · question`, with the short summary and the recommendation
line inside, then `</details>` and a last line `<!-- cc-review:assessment -->`. No table, no
`Other ways to solve it`, no `Evidence and limits`, and no JSON payload.

**If you see something else:** Without `--assessment-marker yes` the last line is `</details>`
(the marker line is only added when the poster's comment would count); `Error:
--assessment-marker yes needs --mode markers.` means the flag order was mixed up.

**Result:** Passed (agent-run, 2026-12-16). The output held the reply, a `<details>` block with `<summary><b>Assessment:</b> needs an example · question</summary>`, the short summary and the recommendation line, then `</details>` and the last line `<!-- cc-review:assessment -->`. No table, no alternatives, no evidence block, no JSON. Exit 0.

### Step 10 of 10: A damaged local record is treated as missing, with a warning (US1)

**Why this step:** The local record carries cc-review's state in marker-free mode; when its file
is unreadable the run must say so and continue without it (FR-009).

**Needs:** Nothing.

**Run:**

```
WALK_STATE=/tmp/cc-review-walkthrough-state; rm -rf "$WALK_STATE"
mkdir -p "$WALK_STATE/cc-review/records/github.com/acme/widget"
printf '{broken' > "$WALK_STATE/cc-review/records/github.com/acme/widget/me.json"
XDG_STATE_HOME="$WALK_STATE" python3 -B review/core/scripts/local_record.py show --repo acme/widget --user me
```

**What you should see:** One JSON line with `"warning": "Local record for acme/widget is
unreadable; continuing without it."` and empty `attempts`, `posts` and `assessments`, exit code
0. The next write would move the broken file aside as `me.json.damaged-<timestamp>`.

**If you see something else:** A traceback means the path or the JSON is wrong (check the
`printf` wrote to the exact file); no `warning` means the file landed in a different directory.

**Result:** Passed (agent-run, 2026-12-16). One JSON line with `"warning": "Local record for acme/widget is unreadable; continuing without it."` and empty `attempts`, `posts` and `assessments`. Exit 0; the run continued without the record.

## Not covered here

- **Posting a real marker-free reply through `reply`** (quickstart sections 3 and 5): needs a
  sandbox repository, an authenticated `gh`, and posts a real comment under your name. Run it
  with `/cc-review:issue` per `specs/018-posted-marker-modes/quickstart.md` when you have a
  sandbox; the interrupted-bulk recovery is additionally covered by
  `tests/test_issue_bulk.py`.
- **`cc-review:init` asking the posting-mode question** (quickstart section 7): needs a live
  plugin session (`/reload-plugins` after loading the worktree); the file it writes is
  `~/.cc-review/config.yml` as in step 2.
- **A real CI run**: the CI header and the ignored `--mode` are asserted by
  `tests/test_ci.py` (`CIHeaderTests`); running GitHub Actions needs a workflow dispatch.
- **Review, triage and bulk conversion**: phases 2 and 3 of the delivery plan, not in this
  branch's pull request.
- **`docs/markers.md` completeness**: enforced by `tests/run.sh test_markers_doc_complete`.

## Coverage

- **US2 (see and choose the mode): fully covered** by steps 1 to 7, including the precedence
  chain, the failure case and the CI override.
- **US1 (plain issue replies): the render half is covered** by step 8 and the record's
  damage behavior by step 10; the actual posting needs a sandbox repository (see above), and
  its duplicate protection is covered by `tests/test_reply.py` and `tests/test_issue_bulk.py`.
- **US3 (markers only where read): the issue comment layout and the CI override are covered**
  by steps 6 and 9; the viewer-permission gate needs a real repository response
  (`viewerPermission`), asserted in `tests/test_issue_bulk.py` and `tests/test_ci.py`.
- **US4 (every marker documented): not a runbook journey**; it is enforced by the contract test.
- **US5, US6 (review and triage conversion): later delivery phases**, out of scope here.

## Results

**10 steps: 10 passed, 0 failed, 0 skipped** (all agent-run on 2026-12-16, branch
`018-posted-marker-modes`, commit `7aab548`).

A reader now knows from trying it:

- The full precedence chain works exactly as specified: flag over repository override over
  global setting over the marker-free default, and CI always pins markers with its own header.
- A bad value in `posting.mode` stops the run before anything is posted, with one error line
  naming the valid values and nothing on standard output.
- A not-yet-converted command (`review`) names the six markers it still posts in its first line.
- The marker-free issue comment is exactly the approved reply (SC-002); markers mode posts the
  trimmed collapsed block and one bare `<!-- cc-review:assessment -->` line with no payload
  (SC-005).
- A damaged local record is treated as missing, the run says so in its one-line warning, and it
  continues (FR-009).

Live posting through `reply` on a sandbox repository remains the maintainer's quickstep
(`specs/018-posted-marker-modes/quickstart.md` sections 3 to 8), see "Not covered here".
