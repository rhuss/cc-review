"""Tests for the inbox auto modes (spec 019): flags, mapping fixture, kill-switch.

The plan itself is rendered by the prompt in review/core/commands/inbox.md, so
these tests assert the scriptable parts:

1. inbox.py parses --auto/--unattended, resolves both flags to unattended and
   echoes them in its one-line JSON summary;
2. the unattended kill-switch resolver (posting_mode.py unattended-gate) answers
   0/3/2 with the contract's messages;
3. the mapping fixture carries every mapping row's inputs (certainty branches
   including an uncertain: true item, a stale item with close date, an
   acceptance request, a multi-action PR, needs-triage and not-accepted
   issues), and inbox.md documents the mode contracts.
"""

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
INBOX = ROOT / "review/core/scripts/inbox.py"
POSTING_MODE = ROOT / "review/core/scripts/posting_mode.py"
FIXTURE = ROOT / "tests/fixtures/inbox-auto-snapshot.json"
INBOX_MD = ROOT / "review/core/commands/inbox.md"


def load_script(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TempHome(unittest.TestCase):
    """A throwaway HOME so the kill-switch never reads a real user config."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name) / "home"
        (self.home / ".cc-review").mkdir(parents=True)
        self._saved_home = os.environ.get("HOME")
        os.environ["HOME"] = str(self.home)

        def restore():
            if self._saved_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = self._saved_home
        self.addCleanup(restore)

    def write_user_config(self, text):
        (self.home / ".cc-review" / "config.yml").write_text(text)

    def gate(self, *args):
        env = {name: value for name, value in os.environ.items() if name != "GITHUB_ACTIONS"}
        return subprocess.run([sys.executable, "-B", str(POSTING_MODE), "unattended-gate", *args],
                              capture_output=True, text=True, env=env)


class FlagTests(TempHome):
    def setUp(self):
        super().setUp()
        sys.path.insert(0, str(INBOX.parent))
        try:
            self.inbox = load_script(INBOX, "inbox_test_module")
        finally:
            sys.path.pop(0)

    def test_no_flags_is_the_tour(self):
        args = self.inbox.parse_args([])
        self.assertEqual((False, False), (args.auto, args.unattended))

    def test_auto_flag(self):
        args = self.inbox.parse_args(["--auto"])
        self.assertEqual((True, False), (args.auto, args.unattended))

    def test_unattended_flag(self):
        args = self.inbox.parse_args(["--unattended"])
        self.assertEqual((False, True), (args.auto, args.unattended))

    def test_both_flags_behave_as_unattended(self):
        args = self.inbox.parse_args(["--auto", "--unattended"])
        self.assertEqual((False, True), (args.auto, args.unattended))

    def test_unknown_flags_are_refused_as_today(self):
        with self.assertRaises(SystemExit) as caught:
            self.inbox.parse_args(["--frob"])
        self.assertEqual(2, caught.exception.code)

    def test_summary_echoes_both_flags(self):
        def summary(auto, unattended):
            snap = {"repository": "acme/widget", "user": "me",
                    "scope": {"auto": auto, "unattended": unattended,
                              "types": ["pr"], "limit_per_type": 10, "since": None,
                              "discussion_since": None, "pr_issue_state": "open",
                              "discovery_limit_per_reason": 100, "pr_actions": {},
                              "detail_collection_timeout_seconds": 120, "known_limits": [],
                              "detail_bounds": {}},
                    "sources": [], "items": [], "warnings": []}
            return self.inbox.summarize(snap)
        self.assertEqual((False, False), (summary(False, False)["auto"], summary(False, False)["unattended"]))
        self.assertEqual((True, False), (summary(True, False)["auto"], summary(True, False)["unattended"]))
        self.assertEqual((False, True), (summary(False, True)["auto"], summary(False, True)["unattended"]))


class KillSwitchTests(TempHome):
    """The resolver every unattended entry point runs at startup (SC-004)."""

    def test_allows_when_no_config_exists(self):
        result = self.gate("--repo", "acme/widget")
        self.assertEqual(0, result.returncode)
        self.assertEqual("", result.stdout)
        self.assertEqual("", result.stderr)

    def test_allows_when_no_automation_entry_exists(self):
        self.write_user_config("posting:\n  mode: markers\n")
        result = self.gate("--repo", "acme/widget")
        self.assertEqual(0, result.returncode)
        self.assertEqual("", result.stdout)

    def test_refuses_with_the_kill_switch_set(self):
        self.write_user_config("automation:\n  repositories:\n    acme/widget:\n      unattended: never\n")
        result = self.gate("--repo", "acme/widget")
        self.assertEqual(3, result.returncode)
        self.assertEqual("", result.stdout)
        self.assertEqual("Error: unattended posting is disabled for acme/widget"
                         " (automation.repositories.acme/widget.unattended in ~/.cc-review/config.yml).\n",
                         result.stderr)

    def test_matches_the_repository_case_insensitively(self):
        self.write_user_config("automation:\n  repositories:\n    ACME/Widget:\n      unattended: never\n")
        result = self.gate("--repo", "acme/widget")
        self.assertEqual(3, result.returncode)
        self.assertIn("disabled for acme/widget", result.stderr)

    def test_other_repositories_are_unaffected(self):
        self.write_user_config("automation:\n  repositories:\n    other/repo:\n      unattended: never\n")
        result = self.gate("--repo", "acme/widget")
        self.assertEqual(0, result.returncode)

    def test_a_value_other_than_never_is_a_config_error(self):
        self.write_user_config("automation:\n  repositories:\n    acme/widget:\n      unattended: always\n")
        result = self.gate("--repo", "acme/widget")
        self.assertEqual(2, result.returncode)
        self.assertIn("unattended must be never", result.stderr)

    def test_an_invalid_repository_key_is_a_config_error(self):
        self.write_user_config("automation:\n  repositories:\n    not a repo:\n      unattended: never\n")
        result = self.gate("--repo", "acme/widget")
        self.assertEqual(2, result.returncode)
        self.assertIn("is not owner/name", result.stderr)

    def test_an_invalid_repo_argument_is_a_usage_error(self):
        result = self.gate("--repo", "acme")
        self.assertEqual(2, result.returncode)
        self.assertEqual("Error: repository must be owner/name.\n", result.stderr)

    def test_an_unreadable_user_config_is_a_config_error(self):
        # The gate never returns an exit code its callers leave unspecified: an
        # unreadable config (here: invalid YAML) is a config error, exit 2.
        self.write_user_config("automation: [broken\n")
        result = self.gate("--repo", "acme/widget")
        self.assertEqual(2, result.returncode)
        self.assertIn("cannot read ~/.cc-review/config.yml", result.stderr)


class DisclosureSafe(unittest.TestCase):
    """posting_mode.disclosure_safe: the unattended line must render visibly."""

    def setUp(self):
        self.pm = load_script(POSTING_MODE, "posting_mode_test_module")

    def test_a_plain_body_is_safe(self):
        self.assertTrue(self.pm.disclosure_safe("Thanks, fixed in the next release."))

    def test_a_closed_code_fence_is_safe(self):
        self.assertTrue(self.pm.disclosure_safe("Config:\n\n```\nkey: value\n```\n"))

    def test_an_unclosed_code_fence_is_not_safe(self):
        self.assertFalse(self.pm.disclosure_safe("Config:\n\n```\nkey: value\n"))

    def test_an_unbalanced_html_comment_is_not_safe(self):
        self.assertFalse(self.pm.disclosure_safe("See below\n<!-- an aside that never ends\n"))

    def test_a_balanced_html_comment_is_safe(self):
        self.assertTrue(self.pm.disclosure_safe("See below\n<!-- an aside -->\nDone."))

    def test_a_fence_hides_a_comment_from_the_balance_check(self):
        # A literal <!-- inside a closed code fence is code, not a comment.
        self.assertTrue(self.pm.disclosure_safe("Example:\n\n```\n<!-- not a comment\n```\n"))

    def test_inline_code_hides_a_comment_marker_from_the_balance_check(self):
        # A literal <!-- inside an inline code span is code, not a comment; the
        # reply explaining comment syntax must not be refused.
        self.assertTrue(self.pm.disclosure_safe("Use `<!--` to start a comment and `-->` to end one."))

    def test_a_lookalike_line_does_not_close_a_fence(self):
        # A single backtick line is content, not a closing fence; the fence stays
        # open and would swallow the appended line.
        self.assertFalse(self.pm.disclosure_safe("```\ncode\n`inline`\nstill code"))

    def test_a_closer_with_trailing_text_is_content(self):
        self.assertFalse(self.pm.disclosure_safe("```\ncode\n``` end\nstill code"))

    def test_a_longer_opener_needs_a_longer_closer(self):
        self.assertFalse(self.pm.disclosure_safe("````\ncode\n```\nstill code"))
        self.assertTrue(self.pm.disclosure_safe("````\ncode\n````\ndone"))

    def test_tilde_fences(self):
        self.assertTrue(self.pm.disclosure_safe("~~~\ncode\n~~~\ndone"))
        self.assertFalse(self.pm.disclosure_safe("~~~\ncode"))

    def test_non_text_is_not_safe(self):
        self.assertFalse(self.pm.disclosure_safe(None))


class MappingFixture(unittest.TestCase):
    """The fixture carries every mapping row's inputs (research R-007, T010)."""

    def setUp(self):
        self.snap = json.loads(FIXTURE.read_text())
        self.by_number = {item["number"]: item for item in self.snap["items"]}

    def test_scope_carries_the_mode_flags(self):
        for key in ("auto", "unattended"):
            self.assertIn(key, self.snap["scope"], f"scope lacks {key}")
            self.assertIn(self.snap["scope"][key], (True, False))

    def test_review_request_row(self):
        review = self.by_number[201]["assessment"]["review"]
        self.assertTrue(review["eligible"])
        self.assertFalse(review["uncertain"])

    def test_own_pr_feedback_row(self):
        triage = self.by_number[202]["assessment"]["triage"]
        self.assertTrue(triage["eligible"])
        self.assertFalse(triage["uncertain"])

    def test_multi_action_item(self):
        assessment = self.by_number[203]["assessment"]
        self.assertTrue(assessment["review"]["eligible"])
        self.assertTrue(assessment["triage"]["eligible"])

    def test_uncertain_certainty_branch_exists(self):
        # The known fixture gap (research R-007): an uncertain: true assessment.
        self.assertTrue(self.by_number[204]["assessment"]["review"]["uncertain"])
        self.assertFalse(self.by_number[204]["assessment"]["review"]["complete"])

    def test_acceptance_request_row(self):
        # Inferred: no write access, an acceptance step in the label set, and an
        # open linked issue in the same repository lacking the acceptance label.
        pr = self.by_number[205]
        self.assertEqual("me", pr["author"])
        self.assertEqual("READ", self.snap["repository_context"]["viewer_permission"])
        label_names = [label["name"] for label in self.snap["repository_context"]["labels"]]
        self.assertIn("accepted", label_names)
        linked = pr["linked_issues"]
        self.assertTrue(pr["linked_issues_complete"])
        self.assertEqual(1, len(linked))
        self.assertEqual("OPEN", linked[0]["state"])
        self.assertTrue(linked[0]["same_repository"])
        self.assertEqual([], linked[0]["labels"])
        self.assertTrue(linked[0]["labels_complete"])

    def test_explicit_direct_question_row(self):
        item = self.by_number[210]
        comments = item["detail"]["comments"]["nodes"]
        self.assertEqual(1, len(comments))
        self.assertIn("@me", comments[0]["body"])

    def test_stale_item_with_close_date(self):
        item = self.by_number[211]
        label = item["labels"][0]
        comment = item["detail"]["comments"]["nodes"][0]
        self.assertEqual("inactive", label["name"])
        self.assertEqual("stale-bot", label["added_by"])
        self.assertEqual("stale-bot", comment["author"]["login"])
        self.assertIn("closed in 14 days", comment["body"])

    def test_needs_triage_state_exists(self):
        labels = [label["name"] for label in self.by_number[212]["labels"]]
        self.assertIn("needs-triage", labels)

    def test_not_accepted_state_exists(self):
        # No labels at all on an authored issue in a run with an acceptance step.
        item = self.by_number[213]
        self.assertEqual([], item["labels"])
        self.assertTrue(item["labels_complete"])

    def test_uncertain_issue_exists(self):
        item = self.by_number[214]
        self.assertFalse(item["context_complete"])
        self.assertIsNone(item["detail"])

    def test_incomplete_decisive_text_row(self):
        # Spec 022: a direct question that would be an Explicit reply, if the user's own
        # latest comment were not missing; and an eligible review with unread threads.
        item = self.by_number[215]
        self.assertIn("@me", item["detail"]["comments"]["nodes"][0]["body"])
        self.assertTrue(self.by_number[204]["assessment"]["review"]["eligible"])
        for number in (204, 214, 215):
            self.assertIs(False, self.by_number[number]["decisive_complete"])
            self.assertTrue(self.by_number[number]["decisive_missing"])

    def test_every_item_states_decisive_completeness(self):
        for item in self.snap["items"]:
            self.assertEqual(not item["decisive_missing"], item["decisive_complete"], item["number"])

    def test_discussion_comment_target_row(self):
        item = self.by_number[230]
        comments = item["detail"]["comments"]["nodes"]
        self.assertEqual(1, len(comments))
        self.assertTrue(comments[0]["url"].startswith(item["url"] + "#discussioncomment-"))

    def test_every_item_has_identity_link_and_reasons(self):
        for item in self.snap["items"]:
            self.assertTrue(item["url"])
            self.assertTrue(item["reasons"])


class CommandContract(unittest.TestCase):
    """inbox.md documents the mode contracts the fixture cannot express."""

    def setUp(self):
        self.body = INBOX_MD.read_text()

    def test_mode_first_line_for_all_three_invocations(self):
        self.assertIn('`Mode: auto (--auto for this run)`', self.body)
        self.assertIn('`Mode: unattended (--unattended for this run)`', self.body)
        self.assertIn("The no-flag tour prints no mode line", self.body)

    def test_mode_comes_from_the_summary_flags(self):
        self.assertIn('boolean `auto` and `unattended` fields of its summary line', self.body)
        self.assertIn("both flags behaves as `--unattended`", self.body)

    def test_steps_one_to_four_are_identical_in_all_modes(self):
        self.assertIn("identical in all three modes", self.body)

    def test_inbox_runs_the_kill_switch_before_the_collector(self):
        self.assertIn("unattended-gate --repo", self.body)
        self.assertIn("before any collection or read", self.body)

    def test_one_plan_line_per_attention_item_in_report_order(self):
        self.assertIn("one line per attention item, in report order", self.body)
        self.assertIn("Skip (uncertain: check context)", self.body)

    def test_confirmation_options(self):
        self.assertIn("**Run these**", self.body)
        self.assertIn("**Change a choice**", self.body)
        self.assertIn("**Cancel**", self.body)
        self.assertIn("preview of the **Run these** option", self.body)

    def test_no_checkout_restriction(self):
        self.assertIn("records only Reply or Skip", self.body)

    def test_outcomes_vocabulary(self):
        self.assertIn("`posted`, `needs attention`, `skipped`", self.body)
        self.assertIn("**Outcomes**", self.body)
        self.assertIn("A plan line recorded as Skip therefore becomes an outcome of needs attention", self.body)

    def test_empty_attention_group_ends_as_today(self):
        self.assertIn("An empty attention group builds no plan", self.body)

    def test_acceptance_request_splits_by_mode(self):
        self.assertIn("Reply in `--auto`; needs attention in `--unattended`", self.body)

    def test_triage_row_covers_both_roles(self):
        self.assertIn("The shared assessment says the PR is triage-eligible", self.body)

    def test_the_confirmation_honors_the_opencode_note_guard(self):
        self.assertIn("while any Reply note contains that form, offer only **Change a choice** and **Cancel**",
                      self.body)

    def test_the_collector_runs_the_gate_itself(self):
        self.assertIn("The collector runs the same gate itself", self.body)

    def test_certainty_gates_the_auto_posted_reply(self):
        self.assertIn("Only `Explicit` items may receive an auto-posted reply", self.body)

    def test_stale_items_never_get_a_reply(self):
        self.assertIn("A stale item is never auto-replied", self.body)

    def test_assess_maps_in_auto_only(self):
        self.assertIn("Assess in `--auto`; needs attention in `--unattended`", self.body)
        self.assertIn("no issue ever records Assess in `--unattended`", self.body)

    def test_non_interactive_auto_points_at_unattended(self):
        self.assertIn("pointing the user at `--unattended`", self.body)

    def test_triage_gate_reason_is_fixed(self):
        self.assertIn('"triage replies carry no visible disclosure yet"', self.body)

    def test_incomplete_decisive_text_is_the_first_mapping_row(self):
        # Spec 022 FR-013: no reply in either mode, and the reason names what is missing.
        section = self.body.split("### 7a. Mapping rules", 1)[1].split("### 7b.", 1)[0]
        rows = [line for line in section.splitlines() if line.startswith("|")][2:]
        self.assertIn("`decisive_complete` is false", rows[0])
        self.assertIn("no other row applies", rows[0])
        self.assertIn("no reply, review, triage or assessment is recorded for it in either mode", section)
        self.assertIn("`Skip (decisive text incomplete: <what is missing>)`", section)
        self.assertIn("lists it as `needs attention` with the same reason", section)

    def test_outcomes_name_the_missing_decisive_text(self):
        outcomes = self.body.split("### 7g.", 1)[1]
        self.assertIn("needs attention (decisive text incomplete: ", outcomes)
        self.assertIn("incomplete decisive text with what is missing", outcomes)


if __name__ == "__main__":
    unittest.main()
