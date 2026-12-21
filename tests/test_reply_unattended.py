"""Tests for the unattended reply mode (spec 019): exclusions, kill-switch, disclosure.

The drafting policy is prompt text (commands/reply.md), so these tests assert
the scriptable parts (T016, T019, T020):

1. --unattended excludes --draft-file (the script refuses the combination as an
   input error before any read) and --intent (the command file documents the
   refusal);
2. the kill-switch gate stops collect before any gh call, with the resolver's
   one Error: line;
3. the disclosure line is the final line of every unattended post, in both
   posting modes, exactly one comment, and absent from interactive posts
   (approved text equals posted text);
4. the local unattended issue assessment (ci.py finish --run-kind
   local-unattended) appends the same line, and CI can never carry the run kind.
"""

import copy
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "review/core/scripts/reply.py"
CI_SCRIPT = ROOT / "review/core/scripts/ci.py"
FIXTURES = ROOT / "tests/fixtures/reply"
REPLY_MD = ROOT / "review/core/commands/reply.md"
DISCLOSURE = "_Source: cc-review unattended run_"

# The fake answers named operations from a fixture file and logs every argv.
# It never reaches the network; anything unexpected fails loudly.
FAKE_GH = r'''#!/usr/bin/env python3
import json, os, re, sys
from pathlib import Path
args = sys.argv[1:]
with open(os.environ["REPLY_TEST_LOG"], "a") as log:
    log.write(json.dumps(args) + "\n")
fixture = json.loads(Path(os.environ["REPLY_TEST_FIXTURE"]).read_text())
def emit(value, code=0):
    sys.stdout.write(json.dumps(value) + "\n")
    for error in value.get("errors") or []:
        if code:
            print("gh: " + error.get("message", "error"), file=sys.stderr)
    sys.exit(code)
def fail(message, code=1):
    print(message, file=sys.stderr)
    sys.exit(code)
if args[:2] == ["repo", "view"]:
    rest = args[2:]
    target = rest[0] if rest and not rest[0].startswith("-") else None
    repo = fixture["repo"]
    if target is not None and target.lower().split("/")[-2:] != repo["nameWithOwner"].lower().split("/"):
        fail("GraphQL: Could not resolve to a Repository with the name '" + target + "'.")
    emit(repo)
if not (args and args[0] == "api" and "graphql" in args):
    fail("unexpected operation: " + repr(args))
values = {}
for i, a in enumerate(args[:-1]):
    if a in ("-f", "-F"):
        key, value = args[i + 1].split("=", 1)
        values[key] = value
query = values.get("query", "")
match = re.match(r"\s*(query|mutation) (\w+)", query)
if not match:
    fail("only named operations are permitted")
operation = match.group(2)
viewer = fixture.get("viewer", "maint")
threads = fixture.get("threads", {})
if operation == "ReplyResolve":
    number = re.search(r"issueOrPullRequest\(number: (\d+)\)", query).group(1)
    kind = fixture.get("numbers", {}).get(number)
    repository = {"isArchived": fixture.get("archived", False), "issueOrPullRequest": None, "discussion": None}
    errors = []
    def not_found(field, what):
        return {"type": "NOT_FOUND", "path": ["repository", field],
                "message": "Could not resolve to a " + what + " with the number of " + number + "."}
    if kind in ("Issue", "PullRequest"):
        repository["issueOrPullRequest"] = {"__typename": kind}
        errors.append(not_found("discussion", "Discussion"))
    elif kind == "Discussion":
        repository["discussion"] = {"id": "D_" + number}
        errors.append(not_found("issueOrPullRequest", "issue or pull request"))
    else:
        errors.append(not_found("issueOrPullRequest", "issue or pull request"))
        errors.append(not_found("discussion", "Discussion"))
    emit({"data": {"repository": repository}, "errors": errors}, 1)
if operation.startswith("ReplyThread_"):
    kind = operation[len("ReplyThread_"):]
    found = re.search(r"\b(issue|pullRequest|discussion)\(number: (\d+)\)", query)
    node = threads.get(kind)
    if node is None or str(node.get("number")) != found.group(2):
        emit({"data": {"viewer": {"login": viewer}, "repository": {"isArchived": False, found.group(1): None}},
              "errors": [{"type": "NOT_FOUND", "message": "no item"}]}, 1)
    node = dict(node)
    if kind == "discussion":
        node.pop("state", None)
    emit({"data": {"viewer": {"login": viewer}, "repository": {"isArchived": False, found.group(1): node}}})
if operation == "ReplyDuplicateSearch":
    nodes = threads.get("issue", {}).get("comments", {}).get("nodes", [])
    emit({"data": {"node": {"__typename": "Item", "comments": {"nodes": nodes}}}})
if operation == "ReplyComment":
    emit({"data": {"addComment": {"commentEdge": {"node": {
        "url": "https://github.com/acme/widget/issues/210#issuecomment-999"}}}}})
fail("unknown GraphQL operation " + operation)
'''

# The ci.py fake answers the REST endpoints local_assess uses from a state file.
FAKE_GH_CI = r'''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
path = Path(os.environ['CI_TEST_STATE'])
state = json.loads(path.read_text())
args = sys.argv[1:]
method = args[args.index('--method') + 1]
endpoint = args[args.index('--method') + 2]
payload = json.load(sys.stdin) if '--input' in args else None
if method == 'GET' and endpoint.endswith('/issues/7'):
    out = {'number': 7, 'title': 'Need', 'body': 'A concrete need', 'state': 'open'}
elif method == 'GET' and '/issues/7/comments?' in endpoint:
    out = state['comments']
elif method == 'POST' and endpoint.endswith('/issues/7/comments'):
    out = {'id': len(state['comments']) + 1, 'body': payload['body'], 'user': {'login': 'github-actions[bot]'}}
    state['comments'].append(out)
elif method == 'PATCH' and '/issues/comments/' in endpoint:
    cid = int(endpoint.split('/')[-1])
    for c in state['comments']:
        if c['id'] == cid: c['body'] = payload['body']
    out = {}
elif method == 'POST' and endpoint.endswith('/labels'):
    state['labels'] = payload['labels']; out = {}
elif method == 'POST' and endpoint == 'graphql':
    out = {'data': {'repository': {'viewerPermission': 'WRITE'}}}
else:
    print('Unexpected test API endpoint: ' + endpoint, file=sys.stderr); sys.exit(1)
path.write_text(json.dumps(state))
print(json.dumps(out))
'''

ASSESSMENT = {
    'kind': 'feature', 'use_case': 'Maintainers want to see which guidance shaped a CI reply.',
    'why': 'They cannot tell a model problem from a missing checkout.', 'concrete_example': True,
    'check': {'result': 'real_need', 'note': 'The reporter hit this while validating v1.6.1.'},
    'severity': 'low', 'severity_reason': 'It slows debugging but blocks nothing.',
    'alternatives': ['Print the commit in the step summary.'], 'fit': 'Yes. `docs/CI.md` documents status.',
    'recommendation': 'pursue', 'recommendation_reason': 'Small and bounded.', 'limits': '',
    'summary': 'A small, real need.',
}


def assess_proposal(body='Thanks for the example.', **changes):
    value = copy.deepcopy(ASSESSMENT)
    value.update(changes)
    return {'status': 'completed', 'reason': '', 'body': body, 'assessment': value}


def load_fixture():
    """resolve.json plus the issue thread fixture, as one mutable fake-gh fixture."""
    value = json.loads((FIXTURES / "resolve.json").read_text())
    value["threads"] = {"issue": json.loads((FIXTURES / "issue-210.json").read_text())}
    return value


class UnattendedReplyTestCase(unittest.TestCase):
    """Runs the real reply.py CLI with a fake gh first on PATH and a controlled HOME."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.home = self.base / "home"
        (self.home / ".cc-review").mkdir(parents=True)
        self.bin = self.base / "bin"
        self.bin.mkdir()
        fake = self.bin / "gh"
        fake.write_text(FAKE_GH)
        fake.chmod(0o755)
        self.fixture_path = self.base / "fixture.json"
        self.log = self.base / "calls.jsonl"
        self.log.write_text("")
        self.project = self.base / "project"
        self.project.mkdir()
        self.tmpdir = self.base / "tmp"
        self.tmpdir.mkdir()
        self.fixture = load_fixture()
        self.saved_record_env = os.environ.get("CC_REVIEW_RECORD_FILE")
        os.environ["CC_REVIEW_RECORD_FILE"] = str(self.base / "record.json")

        def restore_record_env():
            if self.saved_record_env is None:
                os.environ.pop("CC_REVIEW_RECORD_FILE", None)
            else:
                os.environ["CC_REVIEW_RECORD_FILE"] = self.saved_record_env
        self.addCleanup(restore_record_env)

    def write_user_config(self, text):
        (self.home / ".cc-review" / "config.yml").write_text(text)

    def run_cli(self, *args, fixture=None):
        self.fixture_path.write_text(json.dumps(self.fixture if fixture is None else fixture))
        self.log.write_text("")
        env = dict(os.environ, REPLY_TEST_FIXTURE=str(self.fixture_path), REPLY_TEST_LOG=str(self.log),
                   PATH=str(self.bin) + os.pathsep + os.environ["PATH"],
                   PYTHONDONTWRITEBYTECODE="1", TMPDIR=str(self.tmpdir), HOME=str(self.home))
        env.pop("GITHUB_ACTIONS", None)
        return subprocess.run([sys.executable, "-B", str(SCRIPT), *args], cwd=self.project,
                              env=env, capture_output=True, text=True, timeout=30)

    def calls(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def graphql_calls(self):
        found = []
        for argv in self.calls():
            if not argv or argv[0] != "api":
                continue
            fields = {}
            for i, value in enumerate(argv[:-1]):
                if value in ("-f", "-F"):
                    key, text = argv[i + 1].split("=", 1)
                    fields[key] = text
            query = fields.pop("query", "")
            name = re.match(r"\s*(?:query|mutation) (\w+)", query)
            found.append({"operation": name.group(1) if name else None, "query": query,
                          "vars": fields, "argv": argv})
        return found

    def mutations(self):
        return [c for c in self.graphql_calls() if c["operation"] == "ReplyComment"]

    def run_json(self, *args, code=0):
        result = self.run_cli(*args)
        self.assertEqual(code, result.returncode, result.stdout + result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(1, len(lines), result.stdout)
        return json.loads(lines[0])

    def collect_unattended(self, *extra):
        summary = self.run_json("collect", "https://github.com/acme/widget/issues/210", "--unattended", *extra)
        run_dir = Path(summary["run_dir"])
        return summary, run_dir

    def write_body(self, run_dir, body):
        body_file = Path(run_dir) / "reply.md"
        body_file.write_text(body)
        return body_file

    def post(self, run_dir, body="Thanks, the fix is in the next release.\n"):
        return self.run_json("post", "--run-dir", str(run_dir),
                             "--body-file", str(self.write_body(run_dir, body)))

    def seed_foreign_attempt(self, body="Another run's differently worded answer."):
        """An overlapping run's open attempt on the same item, with a different body."""
        sys.path.insert(0, str(SCRIPT.parent))
        try:
            import local_record
        finally:
            sys.path.pop(0)
        record = local_record.open_record("github.com", "acme/widget", "maint")
        record.begin("issue/210", "issue-comment", body,
                     command="reply", run_id="other-run", mode="marker-free")


class ArgumentExclusions(UnattendedReplyTestCase):
    def test_unattended_with_draft_file_is_refused_before_any_read(self):
        draft = self.base / "draft.md"
        draft.write_text("handed over\n")
        result = self.run_cli("collect", "https://github.com/acme/widget/issues/210",
                              "--unattended", "--draft-file", str(draft))
        self.assertEqual(2, result.returncode)
        self.assertIn("exclude each other", result.stderr)
        self.assertEqual([], self.calls())

    def test_unattended_with_intent_is_refused_by_the_command_file(self):
        # --intent never reaches the script; the command file refuses the combination.
        body = REPLY_MD.read_text()
        self.assertIn("refuse it together with `--intent`", body)

    def test_fail_closed_conditions_are_documented(self):
        body = REPLY_MD.read_text()
        self.assertIn("**Fail-closed conditions**", body)
        self.assertIn("locked or archived target", body)
        self.assertIn("never becomes a guess", body)
        self.assertIn("write no `reply.md`", body)

    def test_outcome_vocabulary_is_documented(self):
        body = REPLY_MD.read_text()
        self.assertIn("`posted` and the link to the new comment", body)
        self.assertIn("`needs_attention` and a one-line reason", body)
        self.assertIn("`failed` and the operational error", body)


class KillSwitch(UnattendedReplyTestCase):
    def test_refuses_a_url_target_before_any_read(self):
        self.write_user_config("automation:\n  repositories:\n    acme/widget:\n      unattended: never\n")
        result = self.run_cli("collect", "https://github.com/acme/widget/issues/210", "--unattended")
        self.assertEqual(1, result.returncode)
        self.assertEqual([], self.calls())
        summary = json.loads(result.stdout)
        self.assertEqual("error", summary["status"])
        self.assertEqual("Error: unattended posting is disabled for acme/widget"
                         " (automation.repositories.acme/widget.unattended in ~/.cc-review/config.yml).",
                         summary["message"])

    def test_refuses_a_typed_target_with_repo_before_any_read(self):
        self.write_user_config("automation:\n  repositories:\n    acme/widget:\n      unattended: never\n")
        result = self.run_cli("collect", "issue#210", "--repo", "acme/widget", "--unattended")
        self.assertEqual(1, result.returncode)
        self.assertEqual([], self.calls())
        self.assertIn("unattended posting is disabled", result.stdout)

    def test_a_config_error_stops_the_run(self):
        self.write_user_config("automation:\n  repositories:\n    acme/widget:\n      unattended: always\n")
        result = self.run_cli("collect", "https://github.com/acme/widget/issues/210", "--unattended")
        self.assertEqual(1, result.returncode)
        self.assertEqual([], self.calls())
        self.assertIn("unattended must be never", result.stdout)

    def test_refuses_a_typed_target_without_repo_before_any_thread_read(self):
        # The ordinary direct invocation from inside a checkout: the gate runs on the
        # repository the gh context resolves, before any thread read.
        self.write_user_config("automation:\n  repositories:\n    acme/widget:\n      unattended: never\n")
        result = self.run_cli("collect", "issue#210", "--unattended")
        self.assertEqual(1, result.returncode)
        calls = self.calls()
        self.assertEqual(1, len(calls))
        self.assertEqual(["repo", "view"], calls[0][:2])
        self.assertIn("unattended posting is disabled", result.stdout)

    def test_an_allowed_repository_collects(self):
        self.write_user_config("automation:\n  repositories:\n    other/repo:\n      unattended: never\n")
        summary, _ = self.collect_unattended()
        self.assertEqual("collected", summary["status"])
        self.assertTrue(summary["run_dir"])


class DisclosureLine(UnattendedReplyTestCase):
    """SC-003: every local unattended post carries the Source line, in both modes."""

    def test_the_disclosure_line_is_the_final_line_of_an_unattended_post(self):
        _, run_dir = self.collect_unattended()
        posted = self.post(run_dir)
        self.assertEqual("posted", posted["status"])
        posted_bodies = [call["vars"]["body"] for call in self.mutations()]
        self.assertEqual(1, len(posted_bodies))
        self.assertTrue(posted_bodies[0].endswith("\n\n" + DISCLOSURE),
                        "posted body does not end with the disclosure line: " + repr(posted_bodies[0][-80:]))

    def test_exactly_one_comment(self):
        _, run_dir = self.collect_unattended()
        self.post(run_dir)
        self.assertEqual(1, len(self.mutations()))
        again = self.post(run_dir)
        self.assertEqual("already-posted", again["status"])
        # The second post returns before any gh call: exactly one comment exists.
        self.assertEqual([], self.calls())

    def test_markers_mode_still_carries_the_disclosure_line(self):
        _, run_dir = self.collect_unattended("--markers")
        self.post(run_dir)
        posted_bodies = [call["vars"]["body"] for call in self.mutations()]
        self.assertEqual(1, len(posted_bodies))
        self.assertTrue(posted_bodies[0].endswith("\n\n" + DISCLOSURE))
        self.assertNotIn("<!-- cc-review", posted_bodies[0])

    def test_interactive_posts_carry_no_disclosure_line(self):
        summary = self.run_json("collect", "https://github.com/acme/widget/issues/210")
        run_dir = Path(summary["run_dir"])
        self.post(run_dir)
        posted_bodies = [call["vars"]["body"] for call in self.mutations()]
        self.assertEqual(1, len(posted_bodies))
        self.assertNotIn("_Source:", posted_bodies[0])

    def test_the_draft_never_carries_the_line(self):
        # The line is appended by the posting step, so the body file stays without it.
        _, run_dir = self.collect_unattended()
        body_file = Path(run_dir) / "reply.md"
        body_file.write_text("Thanks, the fix is in the next release.\n")
        posted = self.post(run_dir, "Thanks, the fix is in the next release.\n")
        self.assertEqual("posted", posted["status"])
        self.assertNotIn("_Source:", body_file.read_text())
        posted_file = Path(posted["posted_file"])
        self.assertTrue(posted_file.read_text().endswith("\n\n" + DISCLOSURE))

    def test_refresh_keeps_the_disclosure(self):
        # A Revise-equivalent refresh carries the run mode into the new snapshot,
        # so a refreshed unattended post still discloses.
        _, run_dir = self.collect_unattended()
        refreshed = self.run_json("refresh", "--run-dir", str(run_dir))
        snapshot = json.loads(Path(refreshed["snapshot"]).read_text())
        self.assertTrue(snapshot["unattended"])
        self.post(run_dir)
        posted_bodies = [call["vars"]["body"] for call in self.mutations()]
        self.assertEqual(1, len(posted_bodies))
        self.assertTrue(posted_bodies[0].endswith("\n\n" + DISCLOSURE))

    def test_an_unclosed_code_fence_fails_closed(self):
        # The appended line would render inside the fence: no post at all.
        _, run_dir = self.collect_unattended()
        result = self.run_cli("post", "--run-dir", str(run_dir),
                              "--body-file", str(self.write_body(run_dir, "The config goes here:\n\n```\nkey: value\n")))
        self.assertEqual(1, result.returncode)
        summary = json.loads(result.stdout)
        self.assertEqual("error", summary["status"])
        self.assertIn("disclosure line", summary["message"])
        self.assertEqual([], self.calls())

    def test_an_unbalanced_html_comment_fails_closed(self):
        # The appended line would vanish inside the comment: no post at all.
        _, run_dir = self.collect_unattended()
        result = self.run_cli("post", "--run-dir", str(run_dir),
                              "--body-file", str(self.write_body(run_dir, "See below\n<!-- an aside that never ends\n")))
        self.assertEqual(1, result.returncode)
        summary = json.loads(result.stdout)
        self.assertEqual("error", summary["status"])
        self.assertIn("disclosure line", summary["message"])
        self.assertEqual([], self.calls())

    def test_an_overlapping_run_never_posts_a_second_reply(self):
        # A foreign open attempt on the same item (any body text) makes this run
        # settle-or-refuse: needs attention, never a second answer.
        self.seed_foreign_attempt()
        _, run_dir = self.collect_unattended()
        summary = self.run_json("post", "--run-dir", str(run_dir),
                                "--body-file", str(self.write_body(run_dir, "Thanks, fixed.\n")), code=4)
        self.assertEqual("unsettled", summary["status"])
        self.assertIn("Another cc-review run", summary["message"])
        self.assertEqual([], self.mutations())

    def test_a_body_posted_interactively_is_not_reposted_unattended(self):
        # Cross-mode dedup: the interactive record has no disclosure line, and the
        # unattended post of the same text must recognize it instead of posting twice.
        interactive = self.run_json("collect", "https://github.com/acme/widget/issues/210")
        self.post(Path(interactive["run_dir"]), "Identical answer text.\n")
        first_post_mutations = len(self.mutations())
        self.assertEqual(1, first_post_mutations)
        _, run_dir = self.collect_unattended()
        summary = self.run_json("post", "--run-dir", str(run_dir),
                                "--body-file", str(self.write_body(run_dir, "Identical answer text.\n")))
        self.assertEqual("already-posted", summary["status"])
        self.assertEqual([], self.calls())

    def test_a_body_posted_unattended_is_not_reposted_interactively(self):
        # The other direction: the interactive post recognizes the disclosed form.
        _, run_dir = self.collect_unattended()
        self.post(run_dir, "Identical answer text.\n")
        interactive = self.run_json("collect", "https://github.com/acme/widget/issues/210")
        summary = self.run_json("post", "--run-dir", str(interactive["run_dir"]),
                                "--body-file", str(self.write_body(interactive["run_dir"],
                                                                   "Identical answer text.\n")))
        self.assertEqual("already-posted", summary["status"])
        self.assertEqual([], self.calls())

    def test_a_successful_unattended_post_closes_its_record_attempt(self):
        # The record's own attempt must finish and a posts entry must exist, so a
        # later differently-worded unattended reply is judged on its own merits
        # instead of tripping the overlap protection.
        _, run_dir = self.collect_unattended()
        self.post(run_dir)
        sys.path.insert(0, str(SCRIPT.parent))
        try:
            import local_record
        finally:
            sys.path.pop(0)
        record = local_record.open_record("github.com", "acme/widget", "maint")
        self.assertEqual([], record.open_attempts("issue/210", "issue-comment"))
        self.assertIsNotNone(record.posted("issue/210", "issue-comment",
                                           "Thanks, the fix is in the next release.\n\n" + DISCLOSURE))


class LocalAssessRunKind(unittest.TestCase):
    """The ci.py run-kind gate: only local-unattended appends the disclosure line."""

    def setUp(self):
        spec = importlib.util.spec_from_file_location("cc_ci_test_module", CI_SCRIPT)
        self.ci = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.ci)
        self.config = self.ci.load_config(ROOT / "review/config/ci.yml")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.state = self.base / "state.json"
        self.state.write_text(json.dumps({"comments": [], "labels": []}))
        gh = self.base / "gh"
        gh.write_text(FAKE_GH_CI)
        gh.chmod(0o755)
        self.state_home = self.base / "state-home"
        self.home = self.base / "home"
        self.home.mkdir()
        self.saved = {key: os.environ.get(key) for key in
                      ("GITHUB_ACTIONS", "GITHUB_STEP_SUMMARY", "XDG_STATE_HOME", "PATH", "CI_TEST_STATE", "HOME")}
        os.environ.update(PATH=str(self.base) + os.pathsep + os.environ["PATH"],
                          CI_TEST_STATE=str(self.state), XDG_STATE_HOME=str(self.state_home),
                          HOME=str(self.home))
        os.environ.pop("GITHUB_ACTIONS", None)
        os.environ.pop("GITHUB_STEP_SUMMARY", None)

        def restore():
            for key, value in self.saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        self.addCleanup(restore)

    def worker(self, mode="marker-free", run_kind=""):
        return self.ci.Coordinator(self.ci.GitHub(), "acme/widget", self.config, "local",
                                   "https://github.com/acme/widget/actions/runs/local",
                                   mode=mode, run_kind=run_kind)

    def request(self):
        return {"number": 7, "operation": "assess", "source": "dispatch", "actor": "",
                "permission": "none", "repository": "acme/widget"}

    def stored_body(self):
        return self.stored()["comments"][0]["body"]

    def stored(self):
        return json.loads(self.state.read_text())

    def test_local_unattended_appends_the_disclosure_line(self):
        worker = self.worker(run_kind="local-unattended")
        context = worker.prepare(self.request())
        result = worker.finish(context, assess_proposal(body="Thank you. This need fits."))
        self.assertEqual("completed", result["state"])
        self.assertTrue(self.stored_body().rstrip().endswith("\n\n" + DISCLOSURE),
                        repr(self.stored_body()[-80:]))

    def test_without_the_run_kind_local_assess_refuses(self):
        # FR-012: the disclosure can never depend on the model remembering the flag;
        # a local finish without the run kind posts nothing.
        worker = self.worker()
        context = worker.prepare(self.request())
        result = worker.finish(context, assess_proposal(body="Thank you. This need fits."))
        self.assertEqual("needs_attention", result["state"])
        self.assertIn("--run-kind local-unattended", result["reason"])
        self.assertEqual([], self.stored()["comments"])

    def test_the_kill_switch_refuses_local_assess(self):
        (self.home / ".cc-review").mkdir()
        (self.home / ".cc-review" / "config.yml").write_text(
            "automation:\n  repositories:\n    acme/widget:\n      unattended: never\n")
        worker = self.worker(run_kind="local-unattended")
        context = worker.prepare(self.request())
        result = worker.finish(context, assess_proposal(body="Thank you. This need fits."))
        self.assertEqual("needs_attention", result["state"])
        self.assertIn("unattended posting is disabled for acme/widget", result["reason"])
        self.assertEqual([], self.stored()["comments"])

    def test_ci_never_carries_the_run_kind(self):
        # Even a wrongly passed --run-kind cannot reach CI output (FR-013): the
        # coordinator clears it under GITHUB_ACTIONS, and local_assess (the only
        # path that appends the line) never runs in CI.
        os.environ["GITHUB_ACTIONS"] = "true"
        worker = self.worker(run_kind="local-unattended")
        self.assertEqual("", worker.run_kind)
        self.assertTrue(worker.ci)

    def test_markers_mode_still_carries_the_disclosure_line(self):
        worker = self.worker(mode="markers", run_kind="local-unattended")
        context = worker.prepare(self.request())
        result = worker.finish(context, assess_proposal(body="Thank you. This need fits."))
        self.assertEqual("completed", result["state"])
        body = self.stored_body()
        self.assertTrue(body.rstrip().endswith("\n\n" + DISCLOSURE), repr(body[-120:]))
        self.assertIn("<!-- cc-review:assessment -->", body)

    def test_the_run_kind_is_a_finish_flag(self):
        finish_help = subprocess.run([sys.executable, "-B", str(CI_SCRIPT), "--help"],
                                     capture_output=True, text=True,
                                     env={name: value for name, value in os.environ.items()
                                          if name != "GITHUB_ACTIONS"})
        self.assertIn("--run-kind", finish_help.stdout)


if __name__ == "__main__":
    unittest.main()
