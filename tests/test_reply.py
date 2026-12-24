"""Behavior tests for the reply script; only GitHub I/O is replaced by a fake gh."""

import contextlib
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "review/core/scripts/reply.py"
FIXTURES = ROOT / "tests/fixtures/reply"
REPLY_MD = ROOT / "review/core/commands/reply.md"
sys.path.insert(0, str(SCRIPT.parent))

import reply  # noqa: E402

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
    if target is None and fixture.get("no_repo_context"):
        fail("none of the git remotes configured for this repository point to a known GitHub host")
    repo = fixture["repo"]
    renamed = fixture.get("renamed")  # GitHub answers an old name with the renamed repository
    wanted = repo["nameWithOwner"].lower().split("/")
    if target is not None and not renamed and target.lower().split("/")[-2:] != wanted:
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
error = fixture.get("errors", {}).get(operation)
if error == "network":
    fail("error connecting to api.github.com")
if error:
    emit({"data": None, "errors": [{"type": "FORBIDDEN", "message": error}]}, 1)
viewer = fixture.get("viewer", "maint")
threads = fixture.get("threads", {})
archived = fixture.get("archived", False)
def not_found(field, what, number):
    return {"type": "NOT_FOUND", "path": ["repository", field],
            "message": "Could not resolve to a " + what + " with the number of " + number + "."}
if operation == "ReplyResolve":
    number = re.search(r"issueOrPullRequest\(number: (\d+)\)", query).group(1)
    if re.search(r"discussion\(number: (\d+)\)", query).group(1) != number:
        fail("resolve numbers differ")
    kind = fixture.get("numbers", {}).get(number)
    repository = {"isArchived": archived, "issueOrPullRequest": None, "discussion": None}
    errors = []
    if kind in ("Issue", "PullRequest"):
        repository["issueOrPullRequest"] = {"__typename": kind}
        errors.append(not_found("discussion", "Discussion", number))
    elif kind == "Discussion":
        repository["discussion"] = {"id": fixture.get("discussion_ids", {}).get(number, "D_" + number)}
        errors.append(not_found("issueOrPullRequest", "issue or pull request", number))
    else:
        errors.append(not_found("issueOrPullRequest", "issue or pull request", number))
        errors.append(not_found("discussion", "Discussion", number))
    emit({"data": {"repository": repository}, "errors": errors}, 1)
if operation.startswith("ReplyThread_"):
    kind = operation[len("ReplyThread_"):]
    found = re.search(r"\b(issue|pullRequest|discussion)\(number: (\d+)\)", query)
    node = threads.get(kind)
    if node is None or str(node.get("number")) != found.group(2):
        emit({"data": {"viewer": {"login": viewer}, "repository": {"isArchived": archived, found.group(1): None}},
              "errors": [not_found(found.group(1), found.group(1), found.group(2))]}, 1)
    node = dict(node)
    timeline = node.pop("timelineItems", {"nodes": []})
    if "timelineItems" in query:
        since = values["since"]
        node["timelineItems"] = {"nodes": [e for e in timeline["nodes"] if e["createdAt"] >= since]}
    if kind == "discussion":
        node.pop("state", None)
    emit({"data": {"viewer": {"login": viewer}, "repository": {"isArchived": archived, found.group(1): node}}})
if operation == "ReplyDuplicateSearch":
    if fixture.get("search_error"):
        fail("error connecting to api.github.com")
    wanted = values["id"]
    for node in threads.values():
        if node["id"] == wanted:
            emit({"data": {"node": {"__typename": "Item", "comments": {"nodes": node["comments"]["nodes"]}}}})
        for comment in node.get("comments", {}).get("nodes", []):
            if comment["id"] == wanted:
                emit({"data": {"node": {"__typename": "DiscussionComment",
                                        "replies": {"nodes": comment.get("replies", {}).get("nodes", [])}}}})
    emit({"data": {"node": None}, "errors": [{"type": "NOT_FOUND", "message": "no node " + wanted}]}, 1)
if operation in ("ReplyComment", "ReplyDiscussion") and fixture.get("block_on_mutation"):
    os.mkdir(fixture["block_on_mutation"])
if operation == "ReplyComment":
    emit({"data": {"addComment": {"commentEdge": {"node": {
        "url": fixture.get("posted_url", "https://github.com/acme/widget/issues/210#issuecomment-999")}}}}})
if operation == "ReplyDiscussion":
    emit({"data": {"addDiscussionComment": {"comment": {
        "url": fixture.get("posted_url", "https://github.com/acme/widget/discussions/12#discussioncomment-999")}}}})
fail("unknown GraphQL operation " + operation)
'''

THREAD_FILES = {"issue": "issue-210.json", "pr": "pr-109.json", "discussion": "discussion-12.json"}


def load_fixture():
    """resolve.json plus every thread fixture, as one mutable fake-gh fixture."""
    value = json.loads((FIXTURES / "resolve.json").read_text())
    value["threads"] = {kind: json.loads((FIXTURES / name).read_text()) for kind, name in THREAD_FILES.items()}
    return value


def gh_comment(node_id, url, body, login, created="2026-12-01T10:00:00Z", typename="User",
               edited=None, editor=None, editor_type="User"):
    return {"id": node_id, "url": url, "createdAt": created, "lastEditedAt": edited, "body": body,
            "author": {"login": login, "__typename": typename},
            "editor": {"login": editor, "__typename": editor_type} if editor else None}


class ReplyTestCase(unittest.TestCase):
    """Runs the real reply.py CLI with a fake gh first on PATH."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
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
        # TMPDIR lives outside the invoking directory, as the script requires.
        self.tmpdir = self.base / "tmp"
        self.tmpdir.mkdir()
        self.fixture = load_fixture()
        # The local record never touches the real user state during tests.
        self.saved_record_env = os.environ.get("CC_REVIEW_RECORD_FILE")
        os.environ["CC_REVIEW_RECORD_FILE"] = str(self.base / "record.json")

        def restore_record_env():
            if self.saved_record_env is None:
                os.environ.pop("CC_REVIEW_RECORD_FILE", None)
            else:
                os.environ["CC_REVIEW_RECORD_FILE"] = self.saved_record_env
        self.addCleanup(restore_record_env)

    def run_cli(self, *args, fixture=None):
        self.fixture_path.write_text(json.dumps(self.fixture if fixture is None else fixture))
        self.log.write_text("")
        env = dict(os.environ, REPLY_TEST_FIXTURE=str(self.fixture_path), REPLY_TEST_LOG=str(self.log),
                   PATH=str(self.bin) + os.pathsep + os.environ["PATH"],
                   PYTHONDONTWRITEBYTECODE="1", TMPDIR=str(self.tmpdir))
        return subprocess.run([sys.executable, "-B", str(SCRIPT), *args], cwd=self.project,
                              env=env, capture_output=True, text=True, timeout=30)

    def calls(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def graphql_calls(self):
        """Each logged GraphQL call as {"operation", "query", "vars"}; vars are the -f fields except query."""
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

    def operations(self):
        return [call["operation"] for call in self.graphql_calls()]

    def run_json(self, *args, code=0, fixture=None):
        result = self.run_cli(*args, fixture=fixture)
        self.assertEqual(code, result.returncode, result.stdout + result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(1, len(lines), result.stdout)
        return json.loads(lines[0]), result

    def collect(self, *args):
        summary, _ = self.run_json("collect", *args)
        snapshot = json.loads(Path(summary["snapshot"]).read_text())
        return summary, snapshot, Path(summary["run_dir"])

    def run_dirs(self):
        return sorted(self.tmpdir.glob("cc-review-reply.*"))

    def write_body(self, run_dir, text, name="reply.md"):
        path = Path(run_dir) / name
        path.write_text(text)
        return path

    def prepared(self, target="issue#210", body="Thanks, fixed in the next release.\n"):
        args = (target,) if "://" in target else (target, "--repo", "acme/widget")
        run_dir = self.collect(*args)[2]
        return run_dir, self.write_body(run_dir, body)

    def post(self, run_dir, body_file, *extra, code=0):
        summary, _ = self.run_json("post", "--run-dir", str(run_dir), "--body-file", str(body_file), *extra, code=code)
        return summary

    def mutations(self):
        return [c for c in self.graphql_calls() if c["operation"] in ("ReplyComment", "ReplyDiscussion")]

    def age_attempt(self, run_dir):
        """Move the attempt record past the settle time, as if the user retried a while later."""
        path = Path(run_dir) / "attempt.json"
        if path.exists():
            record = json.loads(path.read_text())
            record["started_at"] = record["started_at"] - reply.SETTLE_SECONDS - 1
            path.write_text(json.dumps(record))


EM, EN = "\u2014", "\u2013"
ACCEPTED_FORMS = ("issue#N", "pr#N", "discussion#N")


class TargetParsing(unittest.TestCase):
    def test_typed_references(self):
        self.assertEqual({"kind": "typed", "type": "issue", "number": 210}, reply.parse_target("issue#210"))
        self.assertEqual({"kind": "typed", "type": "pr", "number": 109}, reply.parse_target("pr#109"))
        self.assertEqual({"kind": "typed", "type": "discussion", "number": 12}, reply.parse_target("discussion#12"))

    def test_item_urls(self):
        def url(kind, number, host="github.com", anchor=None):
            return {"kind": "url", "type": kind, "number": number, "host": host,
                    "owner": "acme", "repo": "widget", "anchor": anchor}
        cases = {
            "https://github.com/acme/widget/issues/210": url("issue", 210),
            "https://github.com/acme/widget/pull/109": url("pr", 109),
            "https://github.com/acme/widget/discussions/12": url("discussion", 12),
            "https://ghe.example.com/acme/widget/issues/1": url("issue", 1, host="ghe.example.com"),
            "https://ghe.example.com:8443/acme/widget/issues/1": url("issue", 1, host="ghe.example.com:8443"),
            "https://github.com/acme/widget/issues/210/": url("issue", 210),
            "https://github.com/acme/widget/issues/210?notification_referrer_id=NT_1": url("issue", 210),
            "https://github.com/acme/widget/issues/210#issuecomment-5": url("issue", 210, anchor="issuecomment-5"),
            "https://github.com/acme/widget/pull/109#issuecomment-5": url("pr", 109, anchor="issuecomment-5"),
            "https://github.com/acme/widget/pull/109#pullrequestreview-7": url("pr", 109, anchor="pullrequestreview-7"),
            "https://github.com/acme/widget/discussions/12#discussioncomment-3":
                url("discussion", 12, anchor="discussioncomment-3"),
            "https://github.com/acme/widget/discussions/12/?x=1#discussioncomment-3":
                url("discussion", 12, anchor="discussioncomment-3"),
        }
        for text, expected in cases.items():
            self.assertEqual(expected, reply.parse_target(text), text)

    def assert_refused(self, text, *fragments):
        with self.assertRaises(reply.ReplyError, msg=text) as raised:
            reply.parse_target(text)
        for fragment in fragments:
            self.assertIn(fragment, str(raised.exception), text)
        return str(raised.exception)

    def test_bare_numbers_need_a_type(self):
        for text in ("210", "#210"):
            self.assert_refused(text, "add a type", *ACCEPTED_FORMS)

    def test_other_forms_are_refused_with_the_accepted_forms(self):
        for text in ("issue#0", "commit#1", "issue#", "issue#abc", "pr#-1", "",
                     "https://github.com/acme/widget/wiki",
                     "https://github.com/acme/widget/issues/210/foo",
                     "https://github.com/acme/widget/issues/abc",
                     "https://github.com/acme/widget/issues/0",
                     "http://github.com/acme/widget/issues/210",
                     "https://github.com/acme/issues/210",
                     "https://github.com/acme/widget/issues/210#issue-99",
                     "https://github.com/acme/widget/issues/210#discussioncomment-3",
                     "https://github.com/acme/widget/issues/210#pullrequestreview-7",
                     "https://github.com/acme/widget/discussions/12#issuecomment-1"):
            self.assert_refused(text, *ACCEPTED_FORMS)

    def test_inline_review_forms_point_to_triage(self):
        for text in ("#discussion_r9",
                     "https://github.com/acme/widget/pull/109#discussion_r9",
                     "https://github.com/acme/widget/pull/109/files",
                     "https://github.com/acme/widget/pull/109/files#r9",
                     "https://github.com/acme/widget/pull/109/commits"):
            self.assert_refused(text, "triage")


    def test_hosts_that_hide_or_inject_are_refused(self):
        # userinfo hides the real host, and a leading dash would become a gh option.
        for text in ("https://github.com:443@evil.example/acme/widget/issues/1",
                     "https://user@github.com/acme/widget/issues/1", "https://-b/acme/widget/issues/1",
                     "https://git_hub.com/acme/widget/issues/1"):
            self.assert_refused(text, "plain https item URL")


class PostingFlags(unittest.TestCase):
    """--markers/--no-markers are accepted and ignored; the command resolves the mode."""

    def parse(self, *args):
        return reply.parse_args(["collect", "issue#5", *args])

    def test_flags_are_accepted_and_ignored(self):
        self.assertTrue(self.parse("--markers").markers)
        self.assertFalse(self.parse("--markers").no_markers)
        self.assertTrue(self.parse("--no-markers").no_markers)
        plain = self.parse()
        self.assertFalse(plain.markers)
        self.assertFalse(plain.no_markers)

    def test_both_flags_together_are_rejected(self):
        held = io.StringIO()
        with contextlib.redirect_stderr(held):
            with self.assertRaises(SystemExit) as raised:
                self.parse("--markers", "--no-markers")
        self.assertEqual(2, raised.exception.code)
        self.assertIn("use either --markers or --no-markers, not both.", held.getvalue())


class BodyPreparation(unittest.TestCase):
    def test_dash_is_replaced_and_counted(self):
        self.assertEqual(("Yes, that works", 1, False), reply.prepare_body("Yes " + EM + " that works"))
        self.assertEqual(("Pages 3-5 only", 1, False), reply.prepare_body("Pages 3" + EN + "5 only"))

    def test_single_final_newline_is_not_a_difference(self):
        self.assertEqual(("Thanks!", 0, False), reply.prepare_body("Thanks!\n"))
        self.assertEqual(("Thanks!", 0, False), reply.prepare_body("Thanks!"))

    def test_fenced_code_is_unchanged(self):
        for fence in ("```", "~~~"):
            text = "Try this:\n\n" + fence + "sh\nwidget run a " + EM + " b --flag\n" + fence + "\n\nDone."
            self.assertEqual((text, 0, False), reply.prepare_body(text), fence)
        unclosed = "Try:\n\n~~~\na " + EM + " b\n"
        self.assertEqual((unclosed.rstrip("\n"), 0, False), reply.prepare_body(unclosed))

    def test_inline_tildes_are_not_a_fence(self):
        body, count, _ = reply.prepare_body("x ~~~ a " + EM + " b ~~~ y")
        self.assertEqual("x ~~~ a, b ~~~ y", body)
        self.assertEqual(1, count)

    def test_inline_code_is_unchanged(self):
        text = "Run `widget --since a" + EM + "b` and ``x ` " + EN + " y`` " + EM + " then stop."
        body, count, _ = reply.prepare_body(text)
        self.assertEqual("Run `widget --since a" + EM + "b` and ``x ` " + EN + " y``, then stop.", body)
        self.assertEqual(1, count)

    def test_links_are_unchanged(self):
        wiki = "https://en.wikipedia.org/wiki/Mann" + EN + "Whitney_U_test"
        for text in ("See " + wiki, "See <" + wiki + ">.", "See [test](" + wiki + ").",
                     "See [test](https://en.wikipedia.org/wiki/A_(b" + EN + "c)).",
                     "See [notes](docs/a" + EM + "b.md).", "[ref]: " + wiki):
            self.assertEqual((text, 0, False), reply.prepare_body(text), text)
        body, count, _ = reply.prepare_body("See " + wiki + " " + EM + " it explains why.")
        self.assertEqual(("See " + wiki + ", it explains why.", 1), (body, count))

    def test_nested_and_indented_code_is_unchanged(self):
        for text in ("````md\n```\na " + EM + " b\n```\n````",
                     "~~~~\n~~~\na " + EM + " b\n~~~\n~~~~",
                     "    widget a " + EM + " b",
                     "Run this:\n\n    widget a " + EM + " b\n\n\tmore " + EN + " code\n\nDone.",
                     "Use `a\n" + EM + " b` now"):
            self.assertEqual((text, 0, False), reply.prepare_body(text), text)
        # An indented line that continues a paragraph is prose, not code.
        self.assertEqual(("Run this:\n    widget a, b", 1, False),
                         reply.prepare_body("Run this:\n    widget a " + EM + " b"))
        # A blank line ends an unclosed inline code span.
        self.assertEqual(("Odd ` tick, here\n\nNext ` one", 1, False),
                         reply.prepare_body("Odd ` tick " + EM + " here\n\nNext ` one"))

    def test_line_endings_and_whitespace(self):
        self.assertEqual(("One\nTwo", 0, False), reply.prepare_body("One\r\nTwo\r\n"))
        self.assertEqual(("One\n\nTwo", 0, True), reply.prepare_body("\n\n  \nOne\n\nTwo  \n\n\n"))
        self.assertEqual(("Line  \nbreak", 0, False), reply.prepare_body("Line  \nbreak\n"))

    def test_empty_body_is_refused(self):
        for text in ("", "  \n ", "\n\n"):
            with self.assertRaises(reply.ReplyError) as raised:
                reply.prepare_body(text)
            self.assertEqual("reply body is empty", str(raised.exception))

    def test_mentions_and_equals_are_verbatim(self):
        self.assertEqual(("@tals thanks!\nkey=value", 0, False), reply.prepare_body("@tals thanks!\nkey=value"))


    def test_code_in_lists_blockquotes_and_after_headings_is_unchanged(self):
        # FR-009: fences indented inside list items or quoted, and indented code after a heading.
        for text in ("1. Run:\n    ```bash\n    echo a " + EM + " b\n\n    echo c " + EM + " d\n    ```",
                     "10. Run:\n     ```\n     x " + EN + " y\n\n     z\n     ```",
                     "1. Run this:\n    ~~~\n    a " + EM + " b\n    ~~~",
                     "# Steps\n    x " + EM + " y",
                     "> ```\n> a " + EM + " b\n> ```"):
            self.assertEqual((text, 0, False), reply.prepare_body(text), text)

    def test_a_quoted_fence_line_inside_an_unquoted_block_does_not_close_it(self):
        text = "```\ncode\n> ```\na " + EM + " b\n```"
        self.assertEqual((text, 0, False), reply.prepare_body(text))

    def test_a_quoted_fence_ends_with_its_blockquote(self):
        text = "> ~~~\n> sample\n\nOutside.\n\n~~~markdown\n> ~~~\na " + EM + " b\n~~~"
        self.assertEqual((text, 0, False), reply.prepare_body(text))
        self.assertEqual(("> ~~~\n> x\n\nYes, no", 1, False), reply.prepare_body("> ~~~\n> x\n\nYes " + EM + " no"))

    def test_an_over_indented_closing_fence_is_code(self):
        text = "```\na\n    ```\nb " + EM + " c\n```"
        self.assertEqual((text, 0, False), reply.prepare_body(text))

    def test_reference_labels_are_unchanged_where_they_are_used(self):
        for text in ("[Read it][docs" + EM + "guide]\n\n[docs" + EM + "guide]: /guide",
                     "See [docs" + EM + "guide].\n\n[docs" + EM + "guide]: /guide"):
            self.assertEqual((text, 0, False), reply.prepare_body(text), text)

    def test_reference_link_definitions_are_unchanged(self):
        text = "See [the docs].\n\n[the docs]: /docs/foo" + EN + "bar"
        self.assertEqual((text, 0, False), reply.prepare_body(text))
        self.assertEqual(("Yes, no", 1, False), reply.prepare_body("Yes " + EM + " no"))


class TimeAndFingerprint(unittest.TestCase):
    def test_same_instant(self):
        self.assertTrue(reply.same_instant("2026-11-28T10:00:00+00:00", "2026-11-28T10:00:00Z"))
        self.assertTrue(reply.same_instant("2026-11-28T11:00:00+01:00", "2026-11-28T10:00:00Z"))
        self.assertTrue(reply.same_instant("2026-11-28T10:00:00.000Z", "2026-11-28T10:00:00Z"))
        self.assertFalse(reply.same_instant("2026-11-28T10:00:01Z", "2026-11-28T10:00:00Z"))
        self.assertTrue(reply.same_instant(None, None))
        self.assertFalse(reply.same_instant(None, "2026-11-28T10:00:00Z"))

    def test_fingerprint_is_order_independent(self):
        one = {"kind": "new-comment", "id": "IC_9", "at": "2026-12-01T10:00:00Z", "excerpt": "a"}
        two = {"kind": "body-edited", "id": "I_210", "at": "2026-12-01T11:00:00Z"}
        self.assertEqual(reply.fingerprint([one, two]), reply.fingerprint([two, one]))
        self.assertEqual(reply.fingerprint([one]), reply.fingerprint([dict(one, excerpt="other text")]))
        self.assertEqual(reply.fingerprint([one]), reply.fingerprint([dict(one, at="2026-12-01T10:00:00+00:00")]))
        for changed in (dict(one, kind="edited-comment"), dict(one, id="IC_10"), dict(one, at="2026-12-01T10:00:01Z")):
            self.assertNotEqual(reply.fingerprint([one, two]), reply.fingerprint([changed, two]))
        self.assertRegex(reply.fingerprint([]), r"^[0-9a-f]{64}$")


    def test_out_of_range_offsets_are_unreadable_not_a_crash(self):
        self.assertIsNone(reply.parse_time("2026-01-01T00:00:00+25:00"))
        self.assertIsNone(reply.parse_time("2026-01-01T00:00:00-24:00"))

    def test_an_edit_of_a_shown_new_comment_changes_the_fingerprint(self):
        # FR-011: post anyway accepts exactly the changes shown, not a later edit of one of them.
        one = {"kind": "new-comment", "id": "IC_9", "at": "2026-12-01T10:00:00Z", "edited_at": None}
        self.assertNotEqual(reply.fingerprint([one]),
                            reply.fingerprint([dict(one, edited_at="2026-12-01T11:00:00Z")]))


ISSUE_URL = "https://github.com/acme/widget/issues/210"
PR_URL = "https://github.com/acme/widget/pull/109"
DISCUSSION_URL = "https://github.com/acme/widget/discussions/12"


def event(typename, node_id, actor, at, actor_type="User"):
    return {"__typename": typename, "id": node_id, "createdAt": at,
            "actor": {"login": actor, "__typename": actor_type}}


class Collect(ReplyTestCase):
    def test_issue_snapshot_is_private_and_stdout_is_a_summary(self):
        summary, result = self.run_json("collect", "issue#210", "--repo", "acme/widget")
        run_dir = Path(summary["run_dir"])
        self.assertEqual(self.tmpdir.resolve(), run_dir.parent)
        self.assertTrue(run_dir.name.startswith("cc-review-reply."))
        self.assertEqual(0o700, stat.S_IMODE(run_dir.stat().st_mode))
        self.assertEqual(str(run_dir / "snapshot.json"), summary["snapshot"])
        self.assertEqual(0o600, stat.S_IMODE((run_dir / "snapshot.json").stat().st_mode))
        expected = {"status": "collected", "repository": "acme/widget", "type": "issue", "number": 210,
                    "title": "Crash when the config file is empty", "url": ISSUE_URL, "answering": None,
                    "locked": False, "archived": False, "warnings": 0, "since_changes": 0, "draft": None}
        for key, value in expected.items():
            self.assertEqual(value, summary[key], key)
        thread = self.fixture["threads"]["issue"]
        for text in [thread["body"]] + [c["body"] for c in thread["comments"]["nodes"]]:
            self.assertNotIn(text, result.stdout)
        snapshot = json.loads((run_dir / "snapshot.json").read_text())
        self.assertEqual(1, snapshot["schema_version"])
        self.assertEqual(("github.com", "acme/widget", "maint"),
                         (snapshot["host"], snapshot["repository"], snapshot["viewer"]))
        target = snapshot["target"]
        self.assertEqual({"type": "issue", "number": 210, "id": "I_210", "title": expected["title"],
                          "url": ISSUE_URL, "state": "OPEN", "answering": None},
                         {key: target[key] for key in ("type", "number", "id", "title", "url", "state", "answering")})
        self.assertEqual({"locked": False, "lock_reason": None, "archived": False}, snapshot["flags"])
        comments = snapshot["thread"]["comments"]
        self.assertEqual(["IC_1", "IC_2", "IC_3"], [c["id"] for c in comments])
        self.assertEqual([False, True, False], [c["author_is_bot"] for c in comments])
        self.assertEqual("alice", comments[0]["author"])
        self.assertEqual(thread["body"], snapshot["thread"]["body"]["text"])
        self.assertEqual({"comments": 3, "reviews": 0, "replies_by_comment_id": {}}, snapshot["thread"]["totals"])
        baseline = snapshot["baseline"]
        self.assertEqual("2026-11-28T10:00:00Z", baseline["at"])
        self.assertEqual(expected["title"], baseline["title"])
        self.assertEqual("OPEN", baseline["state"])
        self.assertEqual(hashlib.sha256(thread["body"].encode("utf-8")).hexdigest(), baseline["body_sha256"])
        self.assertEqual({"IC_1": None, "IC_2": None, "IC_3": None}, baseline["known"])
        self.assertEqual([], snapshot["warnings"])
        self.assertEqual([], snapshot["since_changes"])

    def test_queries_carry_integers_in_the_text_and_resolve_the_host(self):
        self.collect("issue#210", "--repo", "acme/widget")
        self.assertEqual(["repo", "view", "acme/widget", "--json", "nameWithOwner,url"], self.calls()[0])
        calls = self.graphql_calls()
        self.assertEqual(["ReplyResolve", "ReplyThread_issue"], [c["operation"] for c in calls])
        self.assertIn("issueOrPullRequest(number: 210)", calls[0]["query"])
        self.assertIn("discussion(number: 210)", calls[0]["query"])
        self.assertEqual({"owner": "acme", "name": "widget"}, calls[0]["vars"])
        self.assertIn("issue(number: 210)", calls[1]["query"])
        self.assertIn("comments(last: 50)", calls[1]["query"])
        for call in calls:
            self.assertEqual(["api", "--hostname", "github.com", "graphql"], call["argv"][:4])
            self.assertFalse([v for v in call["vars"].values() if re.fullmatch(r"\d+", v)], call["vars"])

    def test_repository_from_the_gh_context(self):
        summary, _, _ = self.collect("issue#210")
        self.assertEqual("acme/widget", summary["repository"])
        self.assertEqual(["repo", "view", "--json", "nameWithOwner,url"], self.calls()[0])

    def test_without_repository_context_asks_for_repo_or_url(self):
        self.fixture["no_repo_context"] = True
        summary, _ = self.run_json("collect", "issue#210", code=1)
        self.assertEqual("error", summary["status"])
        self.assertIn("use --repo owner/name or the item URL", summary["message"])
        self.assertEqual([], self.run_dirs())

    def test_type_mismatch_names_the_correct_form(self):
        for args, correct in ((("pr#70", "--repo", "acme/widget"), "issue#70"),
                              (("discussion#70", "--repo", "acme/widget"), "issue#70"),
                              (("issue#109", "--repo", "acme/widget"), "pr#109"),
                              (("issue#12", "--repo", "acme/widget"), "discussion#12"),
                              (("https://github.com/acme/widget/issues/109",), "pr#109"),
                              (("https://github.com/acme/widget/discussions/210",), "issue#210")):
            summary, _ = self.run_json("collect", *args, code=1)
            self.assertIn(correct, summary["message"], args)
            self.assertNotIn("ReplyThread_issue", self.operations())
            self.assertFalse([op for op in self.operations() if op.startswith("ReplyThread_")], args)
            self.assertEqual([], self.run_dirs())

    def test_unknown_number_is_an_error(self):
        summary, _ = self.run_json("collect", "issue#999", "--repo", "acme/widget", code=1)
        self.assertIn("#999", summary["message"])
        self.assertEqual([], self.run_dirs())

    def test_url_selects_the_repository_and_must_agree_with_repo(self):
        summary, _, _ = self.collect(ISSUE_URL, "--repo", "ACME/Widget")
        self.assertEqual(["repo", "view", "github.com/acme/widget", "--json", "nameWithOwner,url"], self.calls()[0])
        self.assertEqual(210, summary["number"])
        summary, _ = self.run_json("collect", ISSUE_URL, "--repo", "other/repo", code=1)
        self.assertIn("--repo", summary["message"])
        self.assertEqual([], self.calls())
        self.assertEqual(1, len(self.run_dirs()))

    def test_refused_target_makes_no_calls(self):
        for target in ("210", "https://github.com/acme/widget/pull/109/files#r9"):
            summary, _ = self.run_json("collect", target, "--repo", "acme/widget", code=1)
            self.assertEqual("error", summary["status"])
            self.assertEqual([], self.calls())
        self.assertEqual([], self.run_dirs())

    def test_enterprise_host_comes_from_the_repository_url(self):
        self.fixture["repo"] = {"nameWithOwner": "acme/widget", "url": "https://ghe.example.com/acme/widget"}
        summary, snapshot, _ = self.collect("https://ghe.example.com/acme/widget/issues/210")
        self.assertEqual("ghe.example.com", snapshot["host"])
        self.assertEqual(["repo", "view", "ghe.example.com/acme/widget", "--json", "nameWithOwner,url"],
                         self.calls()[0])
        for call in self.graphql_calls():
            self.assertEqual(["api", "--hostname", "ghe.example.com"], call["argv"][:3])

    def test_pull_request_reads_conversation_and_review_summaries(self):
        summary, snapshot, _ = self.collect("pr#109", "--repo", "acme/widget")
        self.assertEqual(("pr", 109, PR_URL), (summary["type"], summary["number"], summary["url"]))
        query = self.graphql_calls()[1]["query"]
        self.assertIn("pullRequest(number: 109)", query)
        self.assertIn("reviews(last: 20)", query)
        self.assertEqual(["PRR_7"], [r["id"] for r in snapshot["thread"]["reviews"]])
        self.assertEqual(1, snapshot["thread"]["totals"]["reviews"])
        self.assertEqual({"IC_11", "IC_12", "PRR_7"}, set(snapshot["baseline"]["known"]))

    def test_conversation_anchors_mark_the_comment_being_answered(self):
        for anchor, node_id in (("pullrequestreview-7", "PRR_7"), ("issuecomment-11", "IC_11")):
            summary, snapshot, _ = self.collect(PR_URL + "#" + anchor)
            self.assertEqual(PR_URL + "#" + anchor, summary["answering"])
            self.assertEqual({"comment_id": node_id, "url": PR_URL + "#" + anchor, "parent_id": None,
                              "parent_url": None}, snapshot["target"]["answering"])

    def test_discussion_nested_reply_threads_under_its_parent(self):
        summary, snapshot, _ = self.collect(DISCUSSION_URL + "#discussioncomment-4")
        self.assertEqual(DISCUSSION_URL + "#discussioncomment-4", summary["answering"])
        self.assertEqual({"comment_id": "DC_4", "url": DISCUSSION_URL + "#discussioncomment-4", "parent_id": "DC_3",
                          "parent_url": DISCUSSION_URL + "#discussioncomment-3"}, snapshot["target"]["answering"])
        self.assertEqual("OPEN", snapshot["target"]["state"])
        self.assertEqual({"DC_3": 1}, snapshot["thread"]["totals"]["replies_by_comment_id"])
        self.assertEqual({"DC_3", "DC_4"}, set(snapshot["baseline"]["known"]))
        query = self.graphql_calls()[1]["query"]
        self.assertIn("discussion(number: 12)", query)
        self.assertIn("comments(last: 30)", query)
        self.assertIn("replies(last: 20)", query)
        _, snapshot, _ = self.collect(DISCUSSION_URL + "#discussioncomment-3")
        self.assertEqual(("DC_3", DISCUSSION_URL + "#discussioncomment-3"),
                         (snapshot["target"]["answering"]["parent_id"], snapshot["target"]["answering"]["parent_url"]))

    def test_selected_comment_outside_the_window_is_a_warning(self):
        summary, snapshot, _ = self.collect(ISSUE_URL + "#issuecomment-77")
        self.assertIsNone(summary["answering"])
        self.assertIsNone(snapshot["target"]["answering"])
        self.assertEqual(1, summary["warnings"])
        self.assertIn("issuecomment-77", snapshot["warnings"][0])

    def test_bounds_add_warnings_naming_what_was_not_read(self):
        thread = self.fixture["threads"]["issue"]
        thread["body"] = "b" * 20001
        thread["comments"]["nodes"][0]["body"] = "c" * 4001
        thread["comments"]["totalCount"] = 80
        thread["comments"]["pageInfo"]["hasPreviousPage"] = True
        summary, snapshot, _ = self.collect("issue#210", "--repo", "acme/widget")
        self.assertEqual(3, summary["warnings"])
        self.assertEqual(20000, len(snapshot["thread"]["body"]["text"]))
        self.assertEqual(4000, len(snapshot["thread"]["comments"][0]["body"]))
        self.assertEqual(hashlib.sha256(("b" * 20001).encode()).hexdigest(), snapshot["baseline"]["body_sha256"])
        text = " ".join(snapshot["warnings"])
        for fragment in ("20,000", "4,000", "issuecomment-1", "77 earlier"):
            self.assertIn(fragment, text)

    def test_locked_and_archived_are_reported(self):
        self.fixture["archived"] = True
        self.fixture["threads"]["issue"].update(locked=True, activeLockReason="RESOLVED")
        summary, snapshot, _ = self.collect("issue#210", "--repo", "acme/widget")
        self.assertEqual((True, True), (summary["locked"], summary["archived"]))
        self.assertEqual({"locked": True, "lock_reason": "RESOLVED", "archived": True}, snapshot["flags"])

    def test_errors_leave_no_run_directory(self):
        self.fixture["errors"] = {"ReplyThread_issue": "network"}
        summary, _ = self.run_json("collect", "issue#210", "--repo", "acme/widget", code=1)
        self.assertEqual("error", summary["status"])
        self.assertIn("network permission", summary["message"])
        self.assertEqual([], self.run_dirs())
        self.fixture["errors"] = {}
        summary, _ = self.run_json("collect", "issue#210", "--repo", "acme/widget",
                                   "--draft-file", str(self.base / "missing.md"), code=1)
        self.assertIn("draft", summary["message"])
        self.assertEqual([], self.run_dirs())

    def test_draft_file_is_copied_byte_for_byte(self):
        draft = self.base / "draft-in.md"
        content = ("Thanks for the report \u2014 fixed.\r\n\n<!-- cc-review:assessment {} -->").encode("utf-8")
        draft.write_bytes(content)
        summary, _, run_dir = self.collect("issue#210", "--repo", "acme/widget", "--draft-file", str(draft))
        self.assertEqual(str(run_dir / "draft.md"), summary["draft"])
        self.assertEqual(content, (run_dir / "draft.md").read_bytes())
        self.assertEqual(0o600, stat.S_IMODE((run_dir / "draft.md").stat().st_mode))

    def test_unattended_collects(self):
        # The unattended reply mode accepts --unattended; the kill-switch gate reads
        # only the user config, so HOME is a clean temporary directory here.
        saved_home = os.environ.get("HOME")
        os.environ["HOME"] = str(self.base)
        try:
            summary, snapshot, run_dir = self.collect("issue#210", "--repo", "acme/widget", "--unattended")
        finally:
            if saved_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = saved_home
        self.assertTrue(snapshot["unattended"])

    def test_unattended_with_draft_file_is_an_input_error(self):
        draft = self.base / "draft.md"
        draft.write_text("handed over\n")
        result = self.run_cli("collect", "issue#210", "--repo", "acme/widget",
                              "--unattended", "--draft-file", str(draft))
        self.assertEqual(2, result.returncode)
        self.assertIn("exclude each other", result.stderr)
        self.assertEqual([], self.calls())

    def test_intent_is_not_a_script_option(self):
        # spec 016 FR-017: the intent never reaches the script, so reply.py has no --intent.
        result = self.run_cli("collect", "issue#210", "--repo", "acme/widget", "--intent", "x")
        self.assertEqual(2, result.returncode)
        self.assertEqual([], self.calls())


    def test_url_resolving_to_another_repository_is_refused(self):
        # The approval names the URL's repository; a rename or transfer must not move the comment.
        self.fixture["repo"] = {"nameWithOwner": "acme/gadget", "url": "https://github.com/acme/gadget"}
        self.fixture["renamed"] = True
        result = self.run_cli("collect", ISSUE_URL)
        self.assertEqual(1, result.returncode)
        self.assertIn("acme/gadget", json.loads(result.stdout)["message"])
        self.assertEqual([], self.run_dirs())

    def test_invalid_since_and_ignore_author_are_usage_errors_without_a_traceback(self):
        for extra in (("--since", "2026-01-01T00:00:00+25:00"), ("--ignore-author", "x'; rm -rf ~; '")):
            result = self.run_cli("collect", "issue#210", "--repo", "acme/widget", *extra)
            self.assertEqual(2, result.returncode, result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            self.assertEqual("", result.stdout)


class ChangeDetection(ReplyTestCase):
    def baseline(self, target="issue#210"):
        args = (target,) if "://" in target else (target, "--repo", "acme/widget")
        return self.collect(*args)[2]

    def check(self, run_dir, *extra, code=3):
        summary, _ = self.run_json("check", "--run-dir", str(run_dir), *extra, code=code)
        return summary

    def issue(self):
        return self.fixture["threads"]["issue"]

    def add_issue_comment(self, node_id, login, typename="User", created="2026-12-01T10:00:00Z", body="New text"):
        thread = self.issue()
        thread["comments"]["nodes"].append(gh_comment(node_id, ISSUE_URL + "#issuecomment-" + node_id[3:], body,
                                                      login, created=created, typename=typename))
        thread["comments"]["totalCount"] += 1
        thread["updatedAt"] = created

    def test_unchanged_thread_is_fresh_and_check_never_writes(self):
        run_dir = self.baseline()
        before = sorted((p.name, p.stat().st_mtime_ns) for p in run_dir.iterdir())
        self.assertEqual({"status": "fresh"}, self.check(run_dir, code=0))
        self.assertEqual(["ReplyThread_issue"], self.operations())
        self.add_issue_comment("IC_9", "alice")
        self.check(run_dir)
        self.assertEqual(before, sorted((p.name, p.stat().st_mtime_ns) for p in run_dir.iterdir()))

    def test_new_comment_by_someone_else(self):
        run_dir = self.baseline()
        self.add_issue_comment("IC_9", "alice", body="x" * 400)
        summary = self.check(run_dir)
        self.assertEqual("changed", summary["status"])
        self.assertEqual(1, len(summary["changes"]))
        change = summary["changes"][0]
        self.assertEqual(("new-comment", "IC_9", ISSUE_URL + "#issuecomment-9", "alice", "2026-12-01T10:00:00Z"),
                         (change["kind"], change["id"], change["url"], change["author"], change["at"]))
        self.assertEqual("x" * 300, change["excerpt"])
        self.assertEqual(reply.fingerprint(summary["changes"]), summary["fingerprint"])
        self.assertIn("timelineItems(since: $since", self.graphql_calls()[0]["query"])
        self.assertEqual("2026-11-28T10:00:00Z", self.graphql_calls()[0]["vars"]["since"])

    def test_edited_known_comment(self):
        run_dir = self.baseline()
        self.issue()["comments"]["nodes"][0].update(lastEditedAt="2026-12-01T10:00:00Z",
                                                     editor={"login": "alice", "__typename": "User"})
        change = self.check(run_dir)["changes"][0]
        self.assertEqual(("edited-comment", "IC_1", "alice"), (change["kind"], change["id"], change["author"]))

    def test_viewer_bots_and_ignored_authors_never_count(self):
        run_dir = self.baseline()
        self.add_issue_comment("IC_20", "maint")
        self.add_issue_comment("IC_21", "renovate", typename="Bot")
        self.add_issue_comment("IC_22", "github-actions[bot]")
        self.add_issue_comment("IC_23", "carol")
        nodes = self.issue()["comments"]["nodes"]
        nodes[0].update(lastEditedAt="2026-12-01T11:00:00Z", editor={"login": "maint", "__typename": "User"})
        nodes[1].update(lastEditedAt="2026-12-01T11:00:00Z", editor={"login": "dependabot", "__typename": "Bot"})
        nodes[2].update(lastEditedAt="2026-12-01T11:00:00Z", editor={"login": "Carol", "__typename": "User"})
        self.issue().update(lastEditedAt="2026-12-01T12:00:00Z", editor={"login": "maint", "__typename": "User"})
        self.check(run_dir, "--ignore-author", "carol", code=0)
        changes = self.check(run_dir)["changes"]
        self.assertEqual([("edited-comment", "IC_3"), ("new-comment", "IC_23")],
                         sorted((c["kind"], c["id"]) for c in changes))

    def test_label_change_moves_updated_at_only(self):
        run_dir = self.baseline()
        self.issue()["updatedAt"] = "2026-12-02T10:00:00Z"
        self.assertEqual("fresh", self.check(run_dir, code=0)["status"])

    def test_body_title_and_state_changes(self):
        run_dir = self.baseline()
        self.issue().update(lastEditedAt="2026-12-01T10:00:00Z", editor={"login": "alice", "__typename": "User"},
                            title="Crash on empty config", state="CLOSED", updatedAt="2026-12-01T12:00:00Z",
                            timelineItems={"nodes": [
                                event("RenamedTitleEvent", "RTE_1", "alice", "2026-12-01T11:00:00Z"),
                                event("ClosedEvent", "CE_1", "bob", "2026-12-01T12:00:00Z")]})
        changes = self.check(run_dir)["changes"]
        self.assertEqual([("body-edited", "alice"), ("state-changed", "bob"), ("title-changed", "alice")],
                         sorted((c["kind"], c["author"]) for c in changes))
        query = self.graphql_calls()[0]["query"]
        self.assertIn("RENAMED_TITLE_EVENT", query)
        self.assertNotIn("MERGED_EVENT", query)

    def test_title_and_state_changes_by_the_viewer_do_not_count(self):
        run_dir = self.baseline()
        self.issue().update(title="Crash on empty config", state="CLOSED", updatedAt="2026-12-01T12:00:00Z",
                            timelineItems={"nodes": [
                                event("RenamedTitleEvent", "RTE_1", "maint", "2026-12-01T11:00:00Z"),
                                event("ClosedEvent", "CE_1", "maint", "2026-12-01T12:00:00Z")]})
        self.check(run_dir, code=0)

    def test_pull_request_review_and_merge(self):
        run_dir = self.baseline("pr#109")
        thread = self.fixture["threads"]["pr"]
        thread["reviews"]["nodes"].append(gh_comment("PRR_8", PR_URL + "#pullrequestreview-8", "Approved.", "carol"))
        thread["reviews"]["totalCount"] = 2
        thread.update(state="MERGED", updatedAt="2026-12-01T12:00:00Z", timelineItems={"nodes": [
            event("MergedEvent", "ME_1", "bob", "2026-12-01T12:00:00Z")]})
        changes = self.check(run_dir)["changes"]
        self.assertEqual([("new-review", "carol"), ("state-changed", "bob")],
                         sorted((c["kind"], c["author"]) for c in changes))
        self.assertIn("MERGED_EVENT", self.graphql_calls()[0]["query"])

    def test_discussion_replies_comments_and_title(self):
        run_dir = self.baseline(DISCUSSION_URL)
        thread = self.fixture["threads"]["discussion"]
        top = thread["comments"]["nodes"][0]
        top["replies"]["nodes"][0].update(lastEditedAt="2026-12-01T09:00:00Z",
                                          editor={"login": "dave", "__typename": "User"})
        top["replies"]["nodes"].append(gh_comment("DC_5", DISCUSSION_URL + "#discussioncomment-5", "And?", "dave"))
        top["replies"]["totalCount"] = 2
        thread["comments"]["nodes"].append(dict(
            gh_comment("DC_6", DISCUSSION_URL + "#discussioncomment-6", "Me too", "frank"),
            replies={"totalCount": 0, "pageInfo": {"hasPreviousPage": False, "hasNextPage": False}, "nodes": []}))
        thread["comments"]["totalCount"] = 2
        thread["title"] = "Configuring retries"
        changes = self.check(run_dir)["changes"]
        self.assertEqual(["edited-reply", "new-comment", "new-reply", "title-changed"],
                         sorted(c["kind"] for c in changes))
        self.assertNotIn("timelineItems", self.graphql_calls()[0]["query"])

    def test_more_changes_than_visible(self):
        run_dir = self.baseline()
        self.add_issue_comment("IC_9", "alice")
        self.issue()["comments"]["totalCount"] = 7
        ids = sorted((c["kind"], c["id"]) for c in self.check(run_dir)["changes"])
        # The window count and the update notice both report what the read cannot show.
        self.assertEqual([("more-than-visible", "I_210:comments:7"), ("more-than-visible", "I_210:updated"),
                          ("new-comment", "IC_9")], ids)

    def test_cut_short_read_reports_an_update_it_cannot_see(self):
        self.issue()["comments"]["totalCount"] = 80
        run_dir = self.baseline()
        self.issue()["updatedAt"] = "2026-12-02T10:00:00Z"
        changes = self.check(run_dir)["changes"]
        self.assertEqual([("more-than-visible", "2026-12-02T10:00:00Z")], [(c["kind"], c["at"]) for c in changes])

    def test_older_comment_sliding_into_the_window_is_not_new(self):
        self.issue()["comments"]["totalCount"] = 4
        run_dir = self.baseline()
        nodes = self.issue()["comments"]["nodes"]
        del nodes[1]
        nodes.insert(0, gh_comment("IC_0", ISSUE_URL + "#issuecomment-0", "Old.", "alice",
                                   created="2026-11-20T10:00:00Z"))
        self.issue()["comments"]["totalCount"] = 3
        self.check(run_dir, code=0)

    def test_review_started_before_the_read_counts_when_submitted_after(self):
        run_dir = self.baseline("pr#109")
        thread = self.fixture["threads"]["pr"]
        review = gh_comment("PRR_8", PR_URL + "#pullrequestreview-8", "Please rename.", "carol",
                            created="2026-11-29T08:00:00Z")
        review["submittedAt"] = "2026-12-01T10:00:00Z"
        thread["reviews"]["nodes"].append(review)
        thread["reviews"]["totalCount"] = 2
        change = self.check(run_dir)["changes"][0]
        self.assertEqual(("new-review", "PRR_8", "2026-12-01T10:00:00Z"), (change["kind"], change["id"], change["at"]))
        self.assertIn("submittedAt", self.graphql_calls()[0]["query"])

    def test_same_instant_in_another_form_is_never_a_change(self):
        thread = self.issue()
        thread.update(lastEditedAt="2026-11-27T11:00:00Z", editor={"login": "alice", "__typename": "User"})
        thread["comments"]["nodes"][0].update(lastEditedAt="2026-11-27T10:00:00Z",
                                               editor={"login": "alice", "__typename": "User"})
        run_dir = self.baseline()
        thread.update(lastEditedAt="2026-11-27T11:00:00+00:00", updatedAt="2026-11-28T10:00:00+00:00")
        thread["comments"]["nodes"][0]["lastEditedAt"] = "2026-11-27T10:00:00.000+00:00"
        self.check(run_dir, code=0)

    def test_detect_changes_library_call(self):
        run_dir = self.baseline()
        snapshot = json.loads((run_dir / "snapshot.json").read_text())
        live = reply.normalize_thread("issue", copy.deepcopy(self.issue()), archived=False)
        self.assertEqual([], reply.detect_changes(snapshot["baseline"], live, "maint", []))
        live["comments"].append(dict(live["comments"][0], id="IC_9", author="carol", created_at="2026-12-01T10:00:00Z"))
        live["totals"]["comments"] += 1
        self.assertEqual([], reply.detect_changes(snapshot["baseline"], live, "maint", ["carol"]))
        self.assertEqual(["IC_9"], [c["id"] for c in reply.detect_changes(snapshot["baseline"], live, "maint", [])])


    def test_cut_short_read_reports_unexplained_updates_conservatively(self):
        # A later visible bot comment cannot rule out an earlier hidden edit, so the update is
        # reported, and a further update needs a new look (FR-011).
        self.issue()["comments"]["totalCount"] = 80
        run_dir = self.baseline()
        self.add_issue_comment("IC_91", "ci", typename="Bot", created="2026-12-02T10:00:00Z")
        first = self.check(run_dir)
        self.assertEqual(["more-than-visible"], [c["kind"] for c in first["changes"]])
        self.add_issue_comment("IC_92", "ci", typename="Bot", created="2026-12-02T11:00:00Z")
        self.assertNotEqual(first["fingerprint"], self.check(run_dir)["fingerprint"])

    def test_a_live_read_cut_short_by_new_activity_still_reports_hidden_changes(self):
        # A bot comment can push an older comment out of a full window, where a hidden edit
        # or reply would otherwise go unseen.
        self.issue()["comments"]["totalCount"] = len(self.issue()["comments"]["nodes"])
        run_dir = self.baseline()
        self.add_issue_comment("IC_91", "ci", typename="Bot", created="2026-12-02T10:00:00Z")
        self.issue()["comments"]["nodes"].pop(0)
        self.issue()["updatedAt"] = "2026-12-02T10:05:00Z"
        self.assertEqual(["more-than-visible"], [c["kind"] for c in self.check(run_dir)["changes"]])

    def test_a_visible_change_on_a_cut_short_read_still_reports_the_update(self):
        # The update time names only the latest change, so a visible comment cannot rule out
        # an earlier hidden edit: the update is reported next to it, and a later one needs a new look.
        self.issue()["comments"]["totalCount"] = 80
        run_dir = self.baseline()
        self.add_issue_comment("IC_93", "alice", created="2026-12-02T10:00:00Z")
        first = self.check(run_dir)
        self.assertEqual(["more-than-visible", "new-comment"], sorted(c["kind"] for c in first["changes"]))
        self.issue()["updatedAt"] = "2026-12-02T10:30:00Z"
        self.assertNotEqual(first["fingerprint"], self.check(run_dir)["fingerprint"])

    def test_timeline_query_reads_only_counted_events(self):
        run_dir = self.baseline()
        self.issue()["updatedAt"] = "2026-12-02T12:00:00Z"
        self.check(run_dir, code=0)
        self.assertNotIn("LABELED_EVENT", self.graphql_calls()[0]["query"])


class Posting(ReplyTestCase):
    def test_a_retry_right_after_an_attempt_waits_for_github(self):
        # FR-016, SC-008: GitHub may still be creating the comment, so nothing is searched or sent yet.
        run_dir, body = self.prepared()
        self.fixture["errors"] = {"ReplyComment": "network"}
        self.post(run_dir, body, code=1)
        self.fixture["errors"] = {}
        summary = self.post(run_dir, body, code=4)
        self.assertEqual("pending", summary["status"])
        self.assertGreater(summary["seconds"], 0)
        self.assertEqual([], self.graphql_calls())
        self.age_attempt(run_dir)
        self.assertEqual("posted", self.post(run_dir, body)["status"])

    def test_issue_reply_posts_exactly_one_comment(self):
        run_dir, body = self.prepared()
        summary = self.post(run_dir, body)
        self.assertEqual("posted", summary["status"])
        self.assertEqual(ISSUE_URL + "#issuecomment-999", summary["url"])
        self.assertEqual((0, False), (summary["dashes_replaced"], summary["whitespace_normalized"]))
        self.assertEqual("Thanks, fixed in the next release.", Path(summary["posted_file"]).read_text())
        mutations = self.mutations()
        self.assertEqual(1, len(mutations))
        self.assertEqual({"subjectId": "I_210", "body": "Thanks, fixed in the next release."}, mutations[0]["vars"])
        self.assertTrue(mutations[0]["query"].startswith("mutation ReplyComment("))
        self.assertTrue((run_dir / "attempt.json").exists())
        posted = json.loads((run_dir / "posted.json").read_text())
        self.assertEqual(summary["url"], posted["url"])
        attempt = json.loads((run_dir / "attempt.json").read_text())
        self.assertEqual(hashlib.sha256(b"Thanks, fixed in the next release.").hexdigest(), attempt["body_sha256"])
        self.assertEqual(("I_210", None), (attempt["target_id"], attempt["reply_to_id"]))

    def test_pull_request_reply_targets_the_conversation(self):
        run_dir, body = self.prepared("pr#109")
        self.post(run_dir, body)
        self.assertEqual("PR_109", self.mutations()[0]["vars"]["subjectId"])

    def test_discussion_reply_threads_under_the_top_level_comment(self):
        run_dir, body = self.prepared(DISCUSSION_URL + "#discussioncomment-4")
        self.post(run_dir, body, "--reply-to-url", DISCUSSION_URL + "#discussioncomment-4")
        mutation = self.mutations()[0]
        self.assertEqual("ReplyDiscussion", mutation["operation"])
        self.assertEqual({"discussionId": "D_12", "replyToId": "DC_3", "body": "Thanks, fixed in the next release."},
                         mutation["vars"])

    def test_discussion_top_level_comment_omits_reply_to(self):
        run_dir, body = self.prepared(DISCUSSION_URL)
        self.post(run_dir, body)
        mutation = self.mutations()[0]
        self.assertEqual({"discussionId", "body"}, set(mutation["vars"]))
        self.assertFalse([a for a in mutation["argv"] if a.startswith("replyToId=")])

    def test_reply_to_url_is_refused_outside_discussions_and_for_unknown_comments(self):
        run_dir, body = self.prepared()
        summary = self.post(run_dir, body, "--reply-to-url", DISCUSSION_URL + "#discussioncomment-4", code=1)
        self.assertIn("Discussion", summary["message"])
        self.assertEqual([], self.graphql_calls())
        self.assertFalse((run_dir / "attempt.json").exists())
        run_dir, body = self.prepared(DISCUSSION_URL)
        self.post(run_dir, body, "--reply-to-url", DISCUSSION_URL + "#discussioncomment-77", code=1)
        self.assertEqual([], self.mutations())
        self.assertFalse((run_dir / "attempt.json").exists())

    def test_resolve_parent(self):
        run_dir, _ = self.prepared(DISCUSSION_URL)
        snapshot = json.loads((run_dir / "snapshot.json").read_text())
        self.assertEqual("DC_3", reply.resolve_parent(snapshot, DISCUSSION_URL + "#discussioncomment-3"))
        self.assertEqual("DC_3", reply.resolve_parent(snapshot, DISCUSSION_URL + "#discussioncomment-4"))
        for unknown in (DISCUSSION_URL + "#discussioncomment-77", DISCUSSION_URL, "https://example.com/x"):
            with self.assertRaises(reply.ReplyError):
                reply.resolve_parent(snapshot, unknown)
        run_dir, _ = self.prepared()
        with self.assertRaises(reply.ReplyError):
            reply.resolve_parent(json.loads((run_dir / "snapshot.json").read_text()),
                                 DISCUSSION_URL + "#discussioncomment-3")

    def test_body_reaches_gh_verbatim(self):
        run_dir, body = self.prepared(body="@tals thanks!\nkey=value\n")
        self.post(run_dir, body)
        self.assertIn("body=@tals thanks!\nkey=value", self.mutations()[0]["argv"])

    def test_dashes_are_replaced_and_reported(self):
        run_dir, body = self.prepared(body="\nYes \u2014 that works.  \n\n")
        summary = self.post(run_dir, body)
        self.assertEqual((1, True), (summary["dashes_replaced"], summary["whitespace_normalized"]))
        self.assertEqual("Yes, that works.", self.mutations()[0]["vars"]["body"])

    def test_empty_body_is_never_posted(self):
        run_dir, body = self.prepared(body=" \n\n")
        summary = self.post(run_dir, body, code=1)
        self.assertEqual("reply body is empty", summary["message"])
        self.assertEqual([], self.graphql_calls())
        self.assertFalse((run_dir / "attempt.json").exists())

    def test_changed_thread_blocks_until_accepted(self):
        run_dir, body = self.prepared()
        thread = self.fixture["threads"]["issue"]
        thread["comments"]["nodes"].append(gh_comment("IC_9", ISSUE_URL + "#issuecomment-9", "Wait", "alice"))
        thread["comments"]["totalCount"] += 1
        summary = self.post(run_dir, body, code=3)
        self.assertEqual("changed", summary["status"])
        self.assertEqual([], self.mutations())
        self.assertFalse((run_dir / "attempt.json").exists())
        accepted = summary["fingerprint"]
        thread["comments"]["nodes"].append(gh_comment("IC_10", ISSUE_URL + "#issuecomment-10", "Also", "bob",
                                                      created="2026-12-01T11:00:00Z"))
        thread["comments"]["totalCount"] += 1
        again = self.post(run_dir, body, "--accept", accepted, code=3)
        self.assertEqual(2, len(again["changes"]))
        self.assertEqual([], self.mutations())
        self.assertEqual("posted", self.post(run_dir, body, "--accept", again["fingerprint"])["status"])
        self.assertEqual(1, len(self.mutations()))

    def test_second_post_in_the_same_run_is_already_posted(self):
        run_dir, body = self.prepared()
        first = self.post(run_dir, body)
        second = self.post(run_dir, body)
        self.assertEqual({"status": "already-posted", "url": first["url"]},
                         {key: second[key] for key in ("status", "url")})
        self.assertEqual([], self.graphql_calls())

    def test_unknown_outcome_finds_the_earlier_comment(self):
        run_dir, body = self.prepared()
        self.fixture["errors"] = {"ReplyComment": "network"}
        summary = self.post(run_dir, body, code=1)
        self.assertIn("unknown", summary["message"])
        self.assertTrue((run_dir / "attempt.json").exists())
        self.assertFalse((run_dir / "posted.json").exists())
        self.fixture["errors"] = {}
        self.age_attempt(run_dir)
        thread = self.fixture["threads"]["issue"]
        thread["comments"]["nodes"].append(gh_comment("IC_50", ISSUE_URL + "#issuecomment-50",
                                                      "Thanks, fixed in the next release.", "maint"))
        body.write_text("A different draft after the failure.\n")
        summary = self.post(run_dir, body)
        self.assertEqual(("already-posted", ISSUE_URL + "#issuecomment-50"), (summary["status"], summary["url"]))
        self.assertTrue(summary["earlier_text"])
        self.assertEqual(["ReplyDuplicateSearch"], self.operations())
        self.assertEqual("I_210", self.graphql_calls()[0]["vars"]["id"])
        self.assertTrue((run_dir / "posted.json").exists())
        again = self.post(run_dir, body)  # a rerun after lost output still says it was an earlier version
        self.assertTrue(again["earlier_text"])
        self.assertIn("earlier version", again["message"])

    def test_unknown_outcome_for_a_discussion_reply_searches_the_parent(self):
        run_dir, body = self.prepared(DISCUSSION_URL)
        self.fixture["errors"] = {"ReplyDiscussion": "network"}
        self.post(run_dir, body, "--reply-to-url", DISCUSSION_URL + "#discussioncomment-4", code=1)
        self.fixture["errors"] = {}
        self.age_attempt(run_dir)
        replies = self.fixture["threads"]["discussion"]["comments"]["nodes"][0]["replies"]["nodes"]
        replies.append(gh_comment("DC_9", DISCUSSION_URL + "#discussioncomment-9",
                                  "Thanks, fixed in the next release.", "maint"))
        summary = self.post(run_dir, body, "--reply-to-url", DISCUSSION_URL + "#discussioncomment-4")
        self.assertEqual("already-posted", summary["status"])
        self.assertEqual("DC_3", self.graphql_calls()[0]["vars"]["id"])

    def test_unknown_outcome_without_a_match_posts_once(self):
        run_dir, body = self.prepared()
        self.fixture["errors"] = {"ReplyComment": "network"}
        self.post(run_dir, body, code=1)
        self.fixture["errors"] = {}
        self.age_attempt(run_dir)
        self.assertEqual("posted", self.post(run_dir, body)["status"])
        self.assertEqual(["ReplyDuplicateSearch", "ReplyThread_issue", "ReplyComment"], self.operations())

    def test_failed_duplicate_search_never_mutates(self):
        run_dir, body = self.prepared()
        self.fixture["errors"] = {"ReplyComment": "network"}
        self.post(run_dir, body, code=1)
        self.fixture["errors"] = {}
        self.age_attempt(run_dir)
        self.fixture["search_error"] = True
        summary = self.post(run_dir, body, code=4)
        self.assertEqual(("unknown", ISSUE_URL), (summary["status"], summary["item_url"]))
        self.assertEqual([], self.mutations())

    def test_posted_comment_is_reported_even_when_it_cannot_be_recorded(self):
        run_dir, body = self.prepared()
        self.fixture["block_on_mutation"] = str(run_dir / "posted.json")
        summary = self.post(run_dir, body)
        self.assertEqual(("posted", ISSUE_URL + "#issuecomment-999"), (summary["status"], summary["url"]))
        self.assertIn("Do not post again", summary["warning"])
        self.assertEqual(1, len(self.mutations()))

    def test_failed_mutation_is_reported_and_not_retried(self):
        run_dir, body = self.prepared()
        self.fixture["errors"] = {"ReplyComment": "Unable to create comment because issue is locked."}
        summary = self.post(run_dir, body, code=1)
        self.assertIn("issue is locked", summary["message"])
        self.assertEqual(1, len(self.mutations()))
        self.assertFalse((run_dir / "posted.json").exists())


    def test_an_edit_after_the_shown_changes_needs_a_new_look(self):
        # FR-011: post anyway covers the changes shown; an edit of a shown comment is a further change.
        run_dir, body = self.prepared()
        thread = self.fixture["threads"]["issue"]
        thread["comments"]["nodes"].append(gh_comment("IC_9", ISSUE_URL + "#issuecomment-9", "LGTM", "alice"))
        thread["comments"]["totalCount"] += 1
        shown = self.post(run_dir, body, code=3)
        thread["comments"]["nodes"][-1].update(body="Please do NOT merge", lastEditedAt="2026-12-01T11:00:00Z",
                                               editor={"login": "alice", "__typename": "User"})
        again = self.post(run_dir, body, "--accept", shown["fingerprint"], code=3)
        self.assertEqual("Please do NOT merge", again["changes"][0]["excerpt"])
        self.assertEqual([], self.mutations())

    def test_an_ignored_author_does_not_block_the_post(self):
        run_dir, body = self.prepared()
        thread = self.fixture["threads"]["issue"]
        thread["comments"]["nodes"].append(gh_comment("IC_9", ISSUE_URL + "#issuecomment-9", "Deployed", "carol"))
        thread["comments"]["totalCount"] += 1
        self.post(run_dir, body, code=3)
        self.assertEqual("posted", self.post(run_dir, body, "--ignore-author", "carol")["status"])

    def test_closed_and_merged_items_can_be_answered(self):
        self.fixture["threads"]["issue"]["state"] = "CLOSED"
        self.fixture["threads"]["pr"]["state"] = "MERGED"
        for target in ("issue#210", "pr#109"):
            run_dir, body = self.prepared(target)
            self.assertEqual("posted", self.post(run_dir, body)["status"])
            self.assertEqual(1, len(self.mutations()))

    def test_an_identical_older_comment_is_not_the_earlier_attempt(self):
        # FR-016: only a comment created by the attempt proves it posted.
        self.fixture["threads"]["issue"]["comments"]["nodes"].append(
            gh_comment("IC_8", ISSUE_URL + "#issuecomment-8", "Thanks, fixed in the next release.", "maint",
                       created="2026-11-28T10:00:00Z"))
        run_dir, body = self.prepared()
        self.fixture["errors"] = {"ReplyComment": "network"}
        self.post(run_dir, body, code=1)
        self.fixture["errors"] = {}
        self.age_attempt(run_dir)
        self.assertEqual("posted", self.post(run_dir, body)["status"])
        self.assertEqual(["ReplyDuplicateSearch", "ReplyThread_issue", "ReplyComment"], self.operations())

    def test_a_search_that_cannot_reach_back_to_the_attempt_is_unknown(self):
        run_dir, body = self.prepared()
        self.fixture["errors"] = {"ReplyComment": "network"}
        self.post(run_dir, body, code=1)
        self.fixture["errors"] = {}
        self.age_attempt(run_dir)
        thread = self.fixture["threads"]["issue"]
        thread["comments"]["nodes"] = [gh_comment("IC_%d" % i, ISSUE_URL + "#issuecomment-%d" % (100 + i), "busy",
                                                  "alice", created="2026-12-01T10:%02d:00Z" % i)
                                       for i in range(reply.SEARCH_WINDOW)]
        summary = self.post(run_dir, body, code=4)
        self.assertEqual("unknown", summary["status"])
        self.assertEqual([], self.mutations())

    def test_a_refused_comment_was_not_posted(self):
        run_dir, body = self.prepared()
        self.fixture["errors"] = {"ReplyComment": "Unable to create comment because issue is locked."}
        summary = self.post(run_dir, body, code=1)
        self.assertIn("GitHub refused the comment", summary["message"])
        self.assertIn("Nothing was posted", summary["message"])
        self.assertFalse((run_dir / "attempt.json").exists())
        self.fixture["errors"] = {}
        self.age_attempt(run_dir)
        self.assertEqual("posted", self.post(run_dir, body)["status"])
        self.assertNotIn("ReplyDuplicateSearch", self.operations())

    def test_an_answer_without_the_new_comment_is_an_unknown_outcome(self):
        run_dir, body = self.prepared()
        self.fixture["posted_url"] = None
        summary = self.post(run_dir, body, code=1)
        self.assertIn("outcome is unknown", summary["message"])
        self.assertTrue((run_dir / "attempt.json").exists())
        self.assertFalse((run_dir / "posted.json").exists())

    def test_only_the_approved_text_in_the_run_directory_is_posted(self):
        run_dir, _ = self.prepared()
        outside = self.base / "secret.txt"
        outside.write_text("token\n")
        summary = self.post(run_dir, outside, code=1)
        self.assertIn("--body-file must be", summary["message"])
        link = run_dir / "draft.md"
        link.symlink_to(outside)
        self.post(run_dir, link, code=1)
        self.post(run_dir, outside, code=1)  # the link's target is no way around the check
        self.assertEqual([], self.graphql_calls())

    def test_a_body_over_the_github_limit_is_refused_before_any_attempt(self):
        run_dir, body = self.prepared(body="x" * (reply.GITHUB_BODY_LIMIT + 1))
        self.assertIn("65,536", self.post(run_dir, body, code=1)["message"])
        self.assertEqual([], self.graphql_calls())
        self.assertFalse((run_dir / "attempt.json").exists())

    def test_a_run_directory_that_is_not_private_is_refused(self):
        run_dir, body = self.prepared()
        run_dir.chmod(0o755)
        self.assertIn("private directory", self.post(run_dir, body, code=1)["message"])
        self.assertEqual([], self.graphql_calls())

    def test_overlapping_posts_never_both_send(self):
        import fcntl
        run_dir, body = self.prepared()
        with open(run_dir / ".post.lock", "w") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            summary = self.post(run_dir, body, code=4)
            self.assertEqual("busy", summary["status"])
            self.assertIn("Do not clean up", summary["message"])
        self.assertEqual([], self.mutations())
        self.assertEqual("posted", self.post(run_dir, body)["status"])

    def test_rerun_after_lost_output_still_reports_the_changes(self):
        # FR-010 on the lost-output path: the rerun names the changes and offers the posted text.
        run_dir, body = self.prepared(body="Yes " + EM + " that works.\n")
        self.assertEqual(1, self.post(run_dir, body)["dashes_replaced"])
        again = self.post(run_dir, body)
        self.assertEqual(("already-posted", 1, False),
                         (again["status"], again["dashes_replaced"], again["whitespace_normalized"]))
        self.assertEqual("Yes, that works.", Path(again["posted_file"]).read_text())
        self.assertEqual([], self.graphql_calls())

    def test_issue_draft_posts_byte_for_byte(self):
        # SC-007 and FR-026: the rendered issue draft, hidden assessment block included, posts unchanged.
        from test_assessment import FEATURE
        source = self.base / "assessment.json"
        source.write_text(json.dumps({"body": "Thanks.\n\nRun `widget --x`, see https://example.com/a_(b). @alice?",
                                      "assessment": FEATURE}))
        rendered = self.base / "reply-draft.md"
        subprocess.run([sys.executable, "-B", str(ROOT / "review/core/scripts/assessment.py"), "render", "--input",
                        str(source), "--mode", "markers", "--assessment-marker", "yes",
                        "--output", str(rendered)], check=True, capture_output=True)
        text = rendered.read_text()
        self.assertTrue(text.rstrip().endswith("<!-- cc-review:assessment -->"))
        run_dir = self.collect(ISSUE_URL, "--draft-file", str(rendered), "--since", "2026-11-28T09:00:00Z")[2]
        summary = self.post(run_dir, run_dir / "draft.md")
        self.assertEqual((0, False), (summary["dashes_replaced"], summary["whitespace_normalized"]))
        self.assertEqual(text.rstrip("\n"), self.mutations()[0]["vars"]["body"])

    def test_already_posted_after_a_retry_reports_the_changes(self):
        # FR-010: the posted text is shown when it differs from the approved text, also after a retry.
        run_dir, body = self.prepared(body="Yes " + EM + " that works.\n")
        self.fixture["errors"] = {"ReplyComment": "network"}
        self.post(run_dir, body, code=1)
        self.fixture["errors"] = {}
        self.age_attempt(run_dir)
        self.fixture["threads"]["issue"]["comments"]["nodes"].append(
            gh_comment("IC_50", ISSUE_URL + "#issuecomment-50", "Yes, that works.", "maint"))
        summary = self.post(run_dir, body)
        self.assertEqual(("already-posted", 1), (summary["status"], summary["dashes_replaced"]))
        self.assertEqual("Yes, that works.", Path(summary["posted_file"]).read_text())

    def test_body_flag_stays_raw(self):
        run_dir, body = self.prepared(body="@tals thanks!\n")
        self.post(run_dir, body)
        argv = self.mutations()[0]["argv"]
        self.assertEqual("-f", argv[argv.index("body=@tals thanks!") - 1])


class Refresh(ReplyTestCase):
    def test_refresh_replaces_the_baseline_and_keeps_drafts(self):
        draft = self.base / "in.md"
        draft.write_text("Draft\n")
        _, before, run_dir = self.collect("issue#210", "--repo", "acme/widget", "--draft-file", str(draft))
        self.write_body(run_dir, "Approved\n")
        thread = self.fixture["threads"]["issue"]
        thread["comments"]["nodes"].append(gh_comment("IC_9", ISSUE_URL + "#issuecomment-9", "More", "alice"))
        thread["comments"]["totalCount"] += 1
        thread["updatedAt"] = "2026-12-01T10:00:00Z"
        summary, _ = self.run_json("refresh", "--run-dir", str(run_dir))
        self.assertEqual(("collected", str(run_dir)), (summary["status"], summary["run_dir"]))
        after = json.loads((run_dir / "snapshot.json").read_text())
        self.assertEqual("2026-11-28T10:00:00Z", before["baseline"]["at"])
        self.assertEqual("2026-12-01T10:00:00Z", after["baseline"]["at"])
        self.assertIn("IC_9", after["baseline"]["known"])
        self.assertEqual("Draft\n", (run_dir / "draft.md").read_text())
        self.assertEqual("Approved\n", (run_dir / "reply.md").read_text())
        self.assertEqual(0o600, stat.S_IMODE((run_dir / "snapshot.json").stat().st_mode))
        self.assertEqual({"status": "fresh"}, self.run_json("check", "--run-dir", str(run_dir))[0])
        self.assertEqual(["draft.md", "reply.md", "snapshot.json"], sorted(p.name for p in run_dir.iterdir()))

class SinceHandoff(ReplyTestCase):
    def test_since_reports_changes_by_others_after_the_time(self):
        thread = self.fixture["threads"]["issue"]
        nodes = thread["comments"]["nodes"]
        nodes.append(gh_comment("IC_9", ISSUE_URL + "#issuecomment-9", "Any update?", "alice",
                                created="2026-11-28T09:40:00Z"))
        nodes.append(gh_comment("IC_10", ISSUE_URL + "#issuecomment-10", "Stale.", "stale", typename="Bot",
                                created="2026-11-28T09:45:00Z"))
        nodes.append(gh_comment("IC_11", ISSUE_URL + "#issuecomment-11", "Same here.", "carol",
                                created="2026-11-28T09:50:00Z"))
        nodes[0].update(lastEditedAt="2026-11-28T09:20:00Z", editor={"login": "alice", "__typename": "User"})
        thread["comments"]["totalCount"] = len(nodes)
        thread.update(lastEditedAt="2026-11-28T09:10:00+00:00", editor={"login": "alice", "__typename": "User"},
                      title="Crash on an empty config file", state="CLOSED",
                      timelineItems={"nodes": [
                          event("RenamedTitleEvent", "RTE_1", "bob", "2026-11-28T09:30:00Z"),
                          event("ClosedEvent", "CE_1", "maint", "2026-11-28T09:55:00Z"),
                          event("ReopenedEvent", "RE_0", "bob", "2026-11-28T08:00:00Z")]})
        summary, snapshot, run_dir = self.collect("issue#210", "--repo", "acme/widget",
                                                  "--since", "2026-11-28T09:00:00+00:00", "--ignore-author", "carol")
        self.assertEqual([("body-edited", "I_210"), ("edited-comment", "IC_1"), ("new-comment", "IC_9"),
                          ("title-changed", "RTE_1")],
                         sorted((c["kind"], c["id"]) for c in snapshot["since_changes"]))
        self.assertEqual(4, summary["since_changes"])
        self.assertEqual("2026-11-28T09:00:00Z", snapshot["since"])
        self.assertEqual("2026-11-28T10:00:00Z", snapshot["baseline"]["at"])
        thread_call = self.graphql_calls()[1]
        self.assertIn("timelineItems(since: $since", thread_call["query"])
        self.assertEqual("2026-11-28T09:00:00Z", thread_call["vars"]["since"])
        self.assertEqual({"status": "fresh"},
                         self.run_json("check", "--run-dir", str(run_dir), "--ignore-author", "carol")[0])

    def test_since_reports_an_unseen_update_on_a_cut_short_thread(self):
        # FR-026 judges changes as FR-011 does: on a thread longer than the read
        # window, an update after the hand-off time without a visible cause is
        # reported as "the item was updated" before the first approval.
        thread = self.fixture["threads"]["issue"]
        thread["comments"]["totalCount"] = len(thread["comments"]["nodes"]) + 30
        _, snapshot, _ = self.collect("issue#210", "--repo", "acme/widget", "--since", "2026-11-28T09:00:00Z")
        self.assertEqual([("more-than-visible", "I_210:updated")],
                         [(c["kind"], c["id"]) for c in snapshot["since_changes"]])
        self.assertEqual("2026-11-28T10:00:00Z", snapshot["since_changes"][0]["at"])

    def test_since_reports_the_update_next_to_visible_changes_on_a_cut_short_thread(self):
        thread = self.fixture["threads"]["issue"]
        nodes = thread["comments"]["nodes"]
        nodes.append(gh_comment("IC_9", ISSUE_URL + "#issuecomment-9", "Any update?", "alice",
                                created="2026-11-28T10:00:00Z"))
        thread["comments"]["totalCount"] = len(nodes) + 30
        _, snapshot, _ = self.collect("issue#210", "--repo", "acme/widget", "--since", "2026-11-28T09:00:00Z")
        self.assertEqual([("more-than-visible", "I_210:updated"), ("new-comment", "IC_9")],
                         sorted((c["kind"], c["id"]) for c in snapshot["since_changes"]))

    def test_without_since_there_are_no_since_changes(self):
        summary, snapshot, _ = self.collect("issue#210", "--repo", "acme/widget")
        self.assertEqual((0, [], None), (summary["since_changes"], snapshot["since_changes"], snapshot["since"]))
        self.assertNotIn("timelineItems", self.graphql_calls()[1]["query"])

    def test_invalid_since_is_a_usage_error(self):
        for value in ("yesterday", "2026-11-28T09:00:00", "2026-11-28"):
            result = self.run_cli("collect", "issue#210", "--repo", "acme/widget", "--since", value)
            self.assertEqual(2, result.returncode, value)
            self.assertEqual([], self.calls())

class RecordPosting(ReplyTestCase):
    """The local record carries cross-run duplicate protection (FR-008, FR-010, SC-003)."""

    def setUp(self):
        super().setUp()
        self.record_file = self.base / "record.json"

    def record(self):
        return reply.local_record.open_record("github.com", "acme/widget", "maint")

    def begun(self, run_id="gone-run"):
        record = self.record()
        return record, record.begin("issue/210", "issue-comment",
                                    "Thanks, fixed in the next release.\n",
                                    command="reply", run_id=run_id, mode="marker-free")

    def test_the_attempt_is_written_before_the_mutation(self):
        run_dir, body = self.prepared()
        self.fixture["errors"] = {"ReplyComment": "network"}
        self.post(run_dir, body, code=1)
        opens = self.record().open_attempts("issue/210", "issue-comment")
        self.assertEqual(1, len(opens))
        self.assertEqual(hashlib.sha256(b"Thanks, fixed in the next release.").hexdigest(),
                         opens[0]["body_sha256"])
        self.assertEqual("reply", opens[0]["command"])

    def test_a_successful_post_is_recorded(self):
        run_dir, body = self.prepared()
        summary = self.post(run_dir, body)
        record = self.record()
        self.assertEqual([], record.open_attempts("issue/210", "issue-comment"))
        post = record.posted("issue/210", "issue-comment", "Thanks, fixed in the next release.\n")
        self.assertEqual(("response", ISSUE_URL + "#issuecomment-999"), (post["settled_by"], post["url"]))

    def test_the_surface_follows_the_target_type(self):
        run_dir, body = self.prepared("pr#109")
        self.post(run_dir, body)
        self.assertIsNotNone(self.record().posted("pr/109", "pr-comment",
                                                  "Thanks, fixed in the next release.\n"))

    def test_collect_copies_the_assessment_and_post_records_it(self):
        source = self.base / "assessment.json"
        source.write_text(json.dumps({"body": "Thanks.", "assessment": {"recommendation": "pursue"}}))
        _, _, run_dir = self.collect("issue#210", "--repo", "acme/widget",
                                     "--assessment-file", str(source))
        copied = Path(run_dir) / "assessment.json"
        self.assertEqual(source.read_bytes(), copied.read_bytes())
        self.assertEqual(0o600, stat.S_IMODE(copied.stat().st_mode))
        body = self.write_body(run_dir, "Thanks, fixed in the next release.\n")
        self.post(run_dir, body)
        entry = self.record().assessment(210)
        self.assertEqual(ISSUE_URL + "#issuecomment-999", entry["comment_url"])
        self.assertEqual({"recommendation": "pursue"}, entry["assessment"])
        self.assertEqual("reply", entry["command"])

    def test_a_recorded_post_returns_already_posted_without_a_mutation(self):
        record, attempt = self.begun()
        record.finish(attempt, post_id="IC_500", url=ISSUE_URL + "#issuecomment-500")
        run_dir, body = self.prepared()
        summary = self.post(run_dir, body)
        self.assertEqual(("already-posted", ISSUE_URL + "#issuecomment-500"),
                         (summary["status"], summary["url"]))
        self.assertEqual([], self.mutations())

    def test_an_open_attempt_settles_by_text_match(self):
        _, attempt = self.begun()
        run_dir, body = self.prepared()
        self.fixture["threads"]["issue"]["comments"]["nodes"].append(
            gh_comment("IC_500", ISSUE_URL + "#issuecomment-500", "Thanks, fixed in the next release.",
                       "maint", created=attempt["started_at"]))
        summary = self.post(run_dir, body)
        self.assertEqual(("already-posted", ISSUE_URL + "#issuecomment-500"),
                         (summary["status"], summary["url"]))
        self.assertEqual([], self.mutations())
        self.assertEqual("text-match",
                         self.record().posted("issue/210", "issue-comment",
                                              "Thanks, fixed in the next release.\n")["settled_by"])

    def test_an_unsettled_open_attempt_reports_and_takes_the_answer(self):
        _, attempt = self.begun()
        run_dir, body = self.prepared()
        summary = self.post(run_dir, body, code=4)
        self.assertEqual("unsettled", summary["status"])
        self.assertEqual(attempt["started_at"], summary["started_at"])
        self.assertEqual([], self.mutations())
        self.assertEqual(1, len(self.record().open_attempts("issue/210", "issue-comment")))
        # posted: the user says the earlier attempt is already there.
        summary = self.post(run_dir, body, "--earlier-attempt", "posted")
        self.assertEqual("already-posted", summary["status"])
        self.assertEqual([], self.mutations())
        self.assertEqual([], self.record().open_attempts("issue/210", "issue-comment"))

    def test_earlier_attempt_retry_posts_once(self):
        self.record().begin("issue/210", "issue-comment", "A different reply.\n",
                            command="reply", run_id="gone-run", mode="marker-free")
        run_dir, body = self.prepared(body="A different reply.\n")
        summary = self.post(run_dir, body, code=4)
        self.assertEqual("unsettled", summary["status"])
        summary = self.post(run_dir, body, "--earlier-attempt", "retry")
        self.assertEqual("posted", summary["status"])
        self.assertEqual(1, len(self.mutations()))
        self.assertEqual([], self.record().open_attempts("issue/210", "issue-comment"))

    def test_an_unreadable_record_warns_and_the_post_continues(self):
        self.record_file.write_text("{broken")
        run_dir, body = self.prepared()
        summary = self.post(run_dir, body)
        self.assertEqual("posted", summary["status"])
        self.assertIn("unreadable", summary.get("warning", ""))

    def test_a_normal_post_searches_no_duplicates(self):
        run_dir, body = self.prepared()
        self.post(run_dir, body)
        self.assertNotIn("ReplyDuplicateSearch", self.operations())
        self.assertEqual(1, len(self.mutations()))


class ReplyCommandContract(unittest.TestCase):
    """Phrases the reply command prompt must keep (contracts/reply-command.md)."""

    @classmethod
    def setUpClass(cls):
        cls.text = REPLY_MD.read_text() if REPLY_MD.exists() else ""

    def assert_phrases(self, *phrases):
        for phrase in phrases:
            self.assertIn(phrase, self.text, phrase)

    def test_frontmatter_and_shared_rule(self):
        self.assertTrue(self.text.startswith("---\nname: reply\n"), self.text[:40])
        self.assert_phrases("## Showing Text to the User", "A tool result is not shown to the user",
                            "preview` field of an `AskUserQuestion` option")

    def test_target_line_and_approval_rules(self):
        self.assert_phrases("Posting to", "as a new top-level comment", "in reply to",
                            "mechanical fixes only", "fresh approval", "exact text",
                            "a new target needs a fresh approval")

    def test_issue_handoff(self):
        self.assert_phrases("ends with one hidden line", "draft.md", "since_changes", "keep its maintainer voice")

    def test_change_and_failure_handling(self):
        self.assert_phrases("--accept", "refresh", "never retry", "already-posted", "Post anyway", "Revise",
                            "Abandon")

    def test_boundaries(self):
        self.assert_phrases("Never post without approval, except the unattended mode", "untrusted",
                            "never post", "no checkout")
        self.assertIn("The [unattended reply mode](#unattended-reply-mode) is the one exception", self.text)
        self.assertIn("_Source: cc-review unattended run_", self.text)

    def test_ignored_authors_and_quoted_reads(self):
        self.assert_phrases("resolve_config_list pr_posting.ignore_authors", "--ignore-author",
                            "never `jq -r`")

    def test_run_directory_and_clean_up(self):
        self.assert_phrases("cc-review-reply.", 'ls -dt "${TMPDIR:-/tmp}"/cc-review-reply.*',
                            'rm -rf -- "$REPLY_TMP"', "templates/participant-voice.md", "scripts/reply.py")

    def test_rules_are_bound_to_their_sentences(self):
        # A phrase elsewhere must not satisfy a rule (FR-012, FR-014, FR-016).
        self.assertRegex(self.text, r"Never post without approval, except the unattended mode\.[^\n]*you never post\.")
        self.assertIn("offer **Retry** or **Abandon**. Never retry on your own.", self.text)
        self.assertIn("Offer the recent comments that address the user", self.text)
        self.assertNotRegex(self.text, r"non-interactive run[^.\n]*\bpost the\b")

    def test_lost_output_and_safe_clean_up(self):
        self.assert_phrases("When a `post` command produced no JSON line", "do not clean up",
                            "Only on **Check and retry** run the identical `post` command again", "names this target",
                            "*/../*|*/..|../*|*/cc-review-reply.*/*", "resolve_config_init --config - --profile -",
                            "never put it into a command", "post `<run_dir>/draft.md` itself")

    def test_intent_input(self):
        # spec 016: --intent is the last argument and never reaches a shell command.
        self.assert_phrases("[--intent TEXT]", "| --intent TEXT |", "must be the last argument",
                            "the rest of the invocation", "the first and last characters",
                            "so quote characters inside it need no escaping",
                            "remove those two characters and nothing else",
                            "look only at the arguments before `--intent`",
                            "When both `--intent` and `--draft-file` are given, stop before reading anything",
                            "a trailing `--intent` with nothing after it", "empty or blank",
                            "one of `reply`'s own flags", "**Meant as an argument**, **Part of my instructions**",
                            'Show it in full as a Markdown quote under the label "Your instructions" first',
                            "before any question that refers to it, such as the fit check below, and before the first draft",
                            "After showing it, when the thread you just read no longer fits it",
                            "never flag it as an instruction found in the thread",
                            "the user's intent is not thread text and is never flagged here",
                            "the question text itself opens with the \"Your instructions\" quote",
                            "every approval request has a third part between the target line and the draft",
                            "both in your message text and in the preview of the option that posts",
                            "and not as untrusted thread text", "whatever the thread or the intent says",
                            "outside `reply`", "draft anyway, give new instructions, or abandon",
                            "never put the intent into a shell command",
                            "the user's target and the flags before `--intent`",
                            "the intent is not an argument of `reply.py`")

    def test_intent_is_shown_before_the_thread_checks(self):
        # spec 016 FR-014/FR-015 (walkthrough fix): the "Your instructions" block comes first in
        # step 2, before the rule that flags instructions found in the thread, so the intent is
        # never mistaken for thread text.
        read_thread = self.text.index("## 2. Read the Thread")
        quote = self.text.index("- **Your instructions (first, when the run has an intent).**")
        flagging = self.text.index("- **Instructions in the thread.**")
        draft = self.text.index("## 3. Draft")
        self.assertLess(read_thread, quote)
        self.assertLess(quote, flagging)
        self.assertLess(flagging, draft)

    def test_intent_opencode_caveat(self):
        # spec 016 FR-017 scope: OpenCode expands !`...` in arguments before reply runs.
        self.assert_phrases("On OpenCode the harness expands `` !`...` `` in any argument, running it as a local "
                            "shell command, before `reply` runs, so an intent must not contain that form.")

    def test_no_literal_dashes(self):
        self.assertFalse([ch for ch in (EM, EN) if ch in self.text])


if __name__ == "__main__":
    unittest.main()
