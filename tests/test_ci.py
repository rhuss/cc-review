"""Offline CI policy tests: real coordinator with API transport isolated."""
import copy
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'review/core/scripts/ci.py'
ASSESSMENT = {
    'kind': 'feature', 'use_case': 'Maintainers want to see which guidance shaped a CI reply.',
    'why': 'They cannot tell a model problem from a missing checkout.', 'concrete_example': True,
    'check': {'result': 'real_need', 'note': 'The reporter hit this while validating v1.6.1.'},
    'severity': 'low', 'severity_reason': 'It slows debugging but blocks nothing.',
    'alternatives': ['Print the commit in the step summary.'], 'fit': 'Yes. `docs/CI.md` documents status.',
    'recommendation': 'pursue', 'recommendation_reason': 'Small and bounded.', 'limits': '',
    'summary': 'A small, real gap.',
}


def assess_proposal(body='Thanks for the example.', reason='', **changes):
    value = copy.deepcopy(ASSESSMENT); value.update(changes)
    return {'status': 'completed', 'reason': reason, 'body': body, 'assessment': value}


def pr_event(action='opened', fork=False):
    return {'action': action, 'sender': {'login': 'alice'},
            'repository': {'full_name': 'acme/widget'},
            'pull_request': {'number': 7, 'head': {'sha': 'a'*40,
                'repo': {'full_name': 'other/widget' if fork else 'acme/widget'}}}}


def comment(command, pr=True):
    return {'action': 'created', 'sender': {'login': 'alice'},
            'repository': {'full_name': 'acme/widget'},
            'issue': {'number': 7, **({'pull_request': {}} if pr else {})},
            'comment': {'id': 90, 'body': command, 'user': {'login': 'alice'},
                        'author_association': 'OWNER'}}


def thread_comment(command, fork=False, cid=500):
    return {'action': 'created', 'sender': {'login': 'alice'},
            'repository': {'full_name': 'acme/widget'},
            'pull_request': {'number': 7, 'head': {'sha': 'a'*40,
                'repo': {'full_name': 'other/widget' if fork else 'acme/widget'}}},
            'comment': {'id': cid, 'body': command, 'user': {'login': 'alice'}, 'in_reply_to_id': 400}}


def bot_review(login='coderabbitai[bot]', kind='Bot', fork=False):
    return {'action': 'submitted', 'sender': {'login': login},
            'repository': {'full_name': 'acme/widget'},
            'review': {'id': 3, 'user': {'login': login, 'type': kind}},
            'pull_request': {'number': 7, 'head': {'sha': 'a'*40,
                'repo': {'full_name': 'other/widget' if fork else 'acme/widget'}}}}


def review_threads():
    return [{'id': 'T1', 'isResolved': False, 'path': 'src/app.py', 'line': 3, 'comments': {'nodes': [
                {'databaseId': 400, 'author': {'login': 'greptile-apps', '__typename': 'Bot'}, 'body': 'P1: summary lost'},
                {'databaseId': 500, 'author': {'login': 'alice', '__typename': 'User'}, 'body': '/cc-review fix'}]}},
            {'id': 'T2', 'isResolved': False, 'path': 'bin/tool', 'line': 1, 'comments': {'nodes': [
                {'databaseId': 401, 'author': {'login': 'coderabbitai', '__typename': 'Bot'}, 'body': 'nit'}]}},
            {'id': 'T3', 'isResolved': True, 'path': 'src/app.py', 'line': 9, 'comments': {'nodes': [
                {'databaseId': 402, 'author': {'login': 'coderabbitai', '__typename': 'Bot'}, 'body': 'old'}]}}]


def snapshot():
    return {'item': {'number': 7, 'title': 'Change', 'body': 'Body',
                     'head': {'sha': 'a'*40, 'ref': 'feature', 'repo': {'full_name': 'acme/widget'}},
                     'base': {'repo': {'full_name': 'acme/widget'}}, 'state': 'open'},
            'comments': [], 'threads': [], 'checks': [], 'statuses': [], 'diff': '+ change',
            'complete': True, 'file_contents': {'src/app.py': 'old', 'bin/tool': 'old'}}


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(SCRIPT.exists(), 'CI coordinator has not been implemented')
        spec = importlib.util.spec_from_file_location('cc_ci', SCRIPT)
        self.ci = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.ci)
        self.config = self.ci.load_config(ROOT / 'review/config/ci.yml')
        # These suites exercise CI behavior; local runs have their own class below.
        self._saved_ci = os.environ.get('GITHUB_ACTIONS')
        os.environ['GITHUB_ACTIONS'] = 'true'

    def tearDown(self):
        if self._saved_ci is None:
            os.environ.pop('GITHUB_ACTIONS', None)
        else:
            os.environ['GITHUB_ACTIONS'] = self._saved_ci

    def request(self, operation='review', **kw):
        return {'number': 7, 'operation': operation, 'source': 'event',
                'actor': 'alice', 'permission': 'write', 'repository': 'acme/widget', **kw}

    def test_events_route_and_followup_triages_before_review(self):
        self.assertEqual(['review'], [x['operation'] for x in self.ci.route('pull_request_target', pr_event(), self.config, 'write')])
        self.assertEqual(['triage', 'review'], [x['operation'] for x in self.ci.route('pull_request_target', pr_event('synchronize'), self.config, 'write')])
        self.config['triggers']['pr_opened'] = False
        self.assertEqual([], self.ci.route('pull_request_target', pr_event(), self.config, 'write'))

    def test_on_demand_operations_skip_automatic_events(self):
        self.config['operations'].update(assess='on-demand', review='on-demand', triage='auto')
        hint = self.ci.route('pull_request_target', pr_event(), self.config, 'write')
        self.assertEqual([('review', 'available')], [(x['operation'], x['state']) for x in hint])
        self.config['operations']['review'] = 'off'
        self.assertEqual([], self.ci.route('pull_request_target', pr_event(), self.config, 'write'))
        self.config['operations']['review'] = 'on-demand'
        self.assertEqual(['triage'], [x['operation'] for x in self.ci.route('pull_request_target', pr_event('synchronize'), self.config, 'write')])
        issue = {'action': 'opened', 'sender': {'login': 'alice'}, 'repository': {'full_name': 'acme/widget'}, 'issue': {'number': 9}}
        self.assertEqual([], self.ci.route('issues', issue, self.config, 'none'))
        for event_name, event in (('issue_comment', comment('/cc-review assess', pr=False)), ('issue_comment', comment('/cc-review review')),
                                  ('workflow_dispatch', {'inputs': {'number': '7', 'operation': 'assess'}, 'sender': {'login': 'alice'}, 'repository': {'full_name': 'acme/widget'}})):
            requests = self.ci.route(event_name, event, self.config, 'write')
            self.assertEqual(1, len(requests)); self.assertNotIn('state', requests[0])

    def test_off_operations_answer_on_demand_requests_with_a_reason(self):
        self.config['operations']['assess'] = 'off'
        r = self.ci.route('issue_comment', comment('/cc-review assess', pr=False), self.config, 'write')[0]
        self.assertEqual('needs_attention', r['state']); self.assertIn('operations.assess', r['reason'])
        d = self.ci.route('workflow_dispatch', {'inputs': {'number': '7', 'operation': 'assess'}, 'sender': {'login': 'alice'}, 'repository': {'full_name': 'acme/widget'}}, self.config, 'write')[0]
        self.assertEqual('needs_attention', d['state']); self.assertIn('operations.assess', d['reason'])

    def test_thread_reply_commands_route_scoped_fix_and_ignore_forks(self):
        fix = self.ci.route('pull_request_review_comment', thread_comment('/cc-review fix'), self.config, 'write')
        self.assertEqual(1, len(fix))
        self.assertEqual(('fix', 'comment', 'review', 500, 500), tuple(fix[0][k] for k in ('operation', 'source', 'comment_kind', 'comment_id', 'target_comment')))
        review = self.ci.route('pull_request_review_comment', thread_comment('/cc-review review'), self.config, 'write')[0]
        self.assertNotIn('target_comment', review); self.assertEqual('review', review['comment_kind'])
        self.assertEqual('needs_attention', self.ci.route('pull_request_review_comment', thread_comment('/cc-review assess'), self.config, 'write')[0]['state'])
        self.assertEqual([], self.ci.route('pull_request_review_comment', thread_comment('/cc-review fix', fork=True), self.config, 'write'))
        self.assertEqual([], self.ci.route('pull_request_review_comment', thread_comment('please /cc-review fix'), self.config, 'write'))
        self.assertEqual('issue', self.ci.route('issue_comment', comment('/cc-review fix'), self.config, 'write')[0]['comment_kind'])

    def test_bot_review_submission_starts_triage(self):
        self.assertEqual([('triage', 'event')], [(r['operation'], r['source']) for r in self.ci.route('pull_request_review', bot_review(), self.config)])
        self.assertEqual([], self.ci.route('pull_request_review', bot_review('alice', 'User'), self.config))
        self.assertEqual([], self.ci.route('pull_request_review', bot_review(fork=True), self.config))
        self.assertEqual([], self.ci.route('pull_request_review', bot_review('github-actions[bot]'), self.config))  # our own reviews
        self.config['operations']['triage'] = 'on-demand'
        self.assertEqual([], self.ci.route('pull_request_review', bot_review(), self.config))
        self.config['operations']['triage'] = 'auto'; self.config['triggers']['bot_reviews'] = False
        self.assertEqual([], self.ci.route('pull_request_review', bot_review(), self.config))

    def test_thread_command_acknowledged_on_review_comment(self):
        calls = []
        class API:
            def call(self, method, path, payload=None):
                calls.append((method, path, payload))
                return {'permission': 'write'} if '/collaborators/' in path else {}
        requests = self.ci.select_requests(API(), 'acme/widget', 'pull_request_review_comment', thread_comment('/cc-review fix'), self.config)
        self.assertEqual(('POST', 'repos/acme/widget/pulls/comments/500/reactions', {'content': 'eyes'}), calls[0])
        self.assertEqual('fix', requests[0]['operation'])
        calls.clear()
        self.assertEqual([], self.ci.select_requests(API(), 'acme/widget', 'pull_request_review_comment', thread_comment('/cc-review fix', fork=True), self.config))
        self.assertEqual([], calls)

    def test_outcome_reactions_are_best_effort(self):
        calls = []
        class API:
            def call(inner, method, path, payload=None):
                calls.append((path, payload)); raise self.ci.CIError('forbidden')
        self.ci.react_outcome(API(), 'acme/widget', self.request('fix', source='comment', comment_id=500, comment_kind='review'), 'needs_attention')
        self.ci.react_outcome(API(), 'acme/widget', self.request(source='comment', comment_id=90), 'completed')
        self.ci.react_outcome(API(), 'acme/widget', self.request(source='comment', comment_id=90), 'skipped')
        self.ci.react_outcome(API(), 'acme/widget', self.request(), 'completed')  # no command comment, no reaction
        self.assertEqual([('repos/acme/widget/pulls/comments/500/reactions', {'content': 'confused'}),
                          ('repos/acme/widget/issues/comments/90/reactions', {'content': 'rocket'}),
                          ('repos/acme/widget/issues/comments/90/reactions', {'content': '+1'})], calls)

    def test_thread_fix_fingerprints_differ_per_thread_and_bot_logins_normalize(self):
        s = snapshot()
        plain = self.ci.request_fingerprint(s, self.request('fix'), 'x[bot]')
        self.assertEqual('a'*40, plain)
        one = self.ci.request_fingerprint(s, self.request('fix', target_comment=500), 'x[bot]')
        two = self.ci.request_fingerprint(s, self.request('fix', target_comment=501), 'x[bot]')
        self.assertNotIn(plain, (one, two)); self.assertNotEqual(one, two)
        self.assertTrue(self.ci.same_login('rhuss-cc-review', 'rhuss-cc-review[bot]'))
        self.assertFalse(self.ci.same_login('rhuss-cc-review-x', 'rhuss-cc-review[bot]'))
        # Triage ignores its own GraphQL-reported replies, so they do not invalidate its fingerprint.
        s['threads'] = review_threads()
        before = self.ci.fingerprint(s, 'triage', 'bot[bot]')
        s['threads'][1]['comments']['nodes'].append({'author': {'login': 'bot'}, 'body': 'answered'})
        self.assertEqual(before, self.ci.fingerprint(s, 'triage', 'bot[bot]'))

    def test_operation_modes_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'ci.yml'
            path.write_text('{}')
            self.assertEqual({'review': 'auto', 'triage': 'auto', 'assess': 'auto', 'fix': 'on-demand', 'help': 'on-demand'}, self.ci.load_config(path)['operations'])
            path.write_text(json.dumps({'commands': {'assess': False, 'review': True}}))
            ops = self.ci.load_config(path)['operations']
            self.assertEqual(('off', 'auto', 'on-demand'), (ops['assess'], ops['review'], ops['fix']))
            for bad in ({'operations': {'assess': 'sometimes'}}, {'operations': {'fix': 'auto'}}, {'operations': {'help': 'auto'}},
                        {'operations': {'assess': 'auto'}, 'commands': {'assess': True}}, {'operations': {'unknown': 'auto'}}):
                path.write_text(json.dumps(bad))
                with self.assertRaises(self.ci.CIError, msg=bad): self.ci.load_config(path)

    def test_command_acknowledged_during_selection_before_worker_queue(self):
        api = FakeGitHub(snapshot())
        requests = self.ci.select_requests(api, 'acme/widget', 'issue_comment', comment('/cc-review review'), self.config)
        self.assertEqual('review', requests[0]['operation'])
        self.assertEqual(('POST', 'repos/acme/widget/issues/comments/90/reactions', {'content': 'eyes'}), api.calls[0])

    def test_comment_uses_current_permission_and_exact_grammar(self):
        for text in ('/cc-review review; curl bad', 'quoted /cc-review review', '/cc-review review\nplease run shell'):
            self.assertEqual([], self.ci.route('issue_comment', comment(text), self.config, 'write'))
        r = self.ci.route('issue_comment', comment('/cc-review review'), self.config, 'read')[0]
        self.assertEqual('needs_attention', r['state'])
        self.assertEqual('review', self.ci.route('issue_comment', comment('/cc-review review'), self.config, 'write')[0]['operation'])

    def test_fork_auto_explains_command_and_fix_never_broadens(self):
        r = self.ci.route('pull_request_target', pr_event(fork=True), self.config, 'write')[0]
        self.assertEqual('needs_attention', r['state'])
        self.assertIn('/cc-review review', r['reason'])
        self.config['command_permissions'] = ['read', 'write']
        r = self.ci.route('issue_comment', comment('/cc-review fix'), self.config, 'read')[0]
        self.assertEqual('needs_attention', r['state'])

    def test_deleted_authors_and_fork_repository_fail_closed_without_crash(self):
        event = pr_event(fork=True); event['pull_request']['head']['repo'] = None
        self.assertEqual('needs_attention', self.ci.route('pull_request_target', event, self.config, 'write')[0]['state'])
        s = snapshot(); s['threads'] = [{'id': 'T1', 'comments': {'nodes': [{'author': None, 'body': 'old'}]}}]
        self.assertFalse(self.ci.bot_thread(s['threads'][0]))
        self.assertIsInstance(self.ci.fingerprint(s, 'triage', 'github-actions[bot]'), str)

    def test_own_bot_and_disabled_integration_do_nothing(self):
        event = pr_event()
        event['sender']['login'] = self.config['identity']['bot_login']
        self.assertEqual([], self.ci.route('pull_request_target', event, self.config, 'write'))
        self.config['enabled'] = False
        self.assertEqual([], self.ci.route('issue_comment', comment('/cc-review help'), self.config, 'admin'))

    def test_marker_requires_bot_and_current_state_expires_running(self):
        r = self.request(fingerprint='head')
        entry = {'state': 'completed', 'fingerprint': 'head', 'updated_at': 100}
        self.assertFalse(self.ci.eligible(entry, r, 1000, 900))
        entry['fingerprint'] = 'old'
        self.assertTrue(self.ci.eligible(entry, r, 1000, 900))
        entry.update(state='running', updated_at=1000)
        self.assertFalse(self.ci.eligible(entry, r, 1100, 900))
        self.assertTrue(self.ci.eligible(entry, r, 2301, 900))
        body = self.ci.status_body({'review': entry})
        comments = [{'id': 1, 'user': {'login': 'attacker'}, 'body': body}]
        self.assertEqual({}, self.ci.read_status(comments, 'github-actions[bot]')[1])
        comments[0]['user']['login'] = 'github-actions[bot]'
        self.assertEqual(entry, self.ci.read_status(comments, 'github-actions[bot]')[1]['review'])

    def test_status_table_renders_outcomes_newest_first(self):
        import calendar
        at = lambda h, m: calendar.timegm((2026, 11, 17, h, m, 0))
        body = self.ci.status_body({
            'assess': {'state': 'completed', 'outcome': 'Assessment posted, labeled `cc-review:pursue`', 'updated_at': at(10, 0), 'run_url': 'https://x/runs/1', 'reason': ''},
            'review': {'state': 'needs_attention', 'reason': 'Checks are still pending.', 'updated_at': at(11, 12), 'run_url': 'https://x/runs/2'}})
        self.assertTrue(body.startswith('### cc-review CI\n'))
        self.assertIn('| Action | Result | Updated | Log |', body)
        self.assertLess(body.index('| review |'), body.index('| assess |'))
        self.assertIn('Needs attention: Checks are still pending.', body)
        self.assertIn('Assessment posted, labeled `cc-review:pursue`', body)
        self.assertIn('2026-11-17 11:12 UTC', body)
        self.assertIn('[run](https://x/runs/2)', body)

    def test_status_help_shows_commands_once(self):
        body = self.ci.status_body({'help': {'state': 'completed', 'outcome': 'Command list shown below', 'updated_at': 1, 'run_url': 'u'}})
        self.assertIn('| help | Command list shown below |', body)
        self.assertEqual(1, body.count('<details><summary>Commands</summary>'))
        self.assertIn('/cc-review fix', body.split('<details>')[1])

    def test_status_table_escapes_cells(self):
        body = self.ci.status_body({'review': {'state': 'needs_attention', 'reason': 'a | b\nc <!-- x -->', 'updated_at': 1, 'run_url': 'u'}})
        row = [line for line in body.splitlines() if line.startswith('| review |')]
        self.assertEqual(1, len(row))
        self.assertIn('a \\| b c &lt;!-- x --&gt;', row[0])
        long = self.ci.status_body({'review': {'state': 'needs_attention', 'reason': 'x' * 400, 'updated_at': 1, 'run_url': 'u'}})
        self.assertNotIn('x' * 301, long.split('<!-- cc-review:ci:v1')[0])

    def test_status_marker_cannot_be_closed_by_reason(self):
        body = self.ci.status_body({'review': {'state': 'needs_attention', 'reason': 'x --> visible <!-- y', 'updated_at': 1, 'run_url': 'u'}})
        marker = body[body.index(self.ci.STATUS_PREFIX):]
        self.assertEqual(1, marker.count('-->'))
        self.assertTrue(marker.endswith(' -->'))
        self.assertEqual('x --> visible <!-- y', self.ci.read_status([{'id': 1, 'user': {'login': 'github-actions[bot]'}, 'body': body}], 'github-actions[bot]')[1]['review']['reason'])

    def test_status_upgrades_v16_comment(self):
        old_entry = {'state': 'completed', 'fingerprint': 'f', 'updated_at': 100, 'run_id': '1', 'run_url': 'u', 'reason': 'Long text.'}
        old_body = ('### cc-review CI\n- **assess**: completed. Long text. [Run](u)\n\n'
                    + self.ci.STATUS_PREFIX + json.dumps({'schema': 1, 'operations': {'assess': old_entry}}, separators=(',', ':')) + ' -->')
        api = FakeGitHub(snapshot())
        worker = self.ci.Coordinator(api, 'acme/widget', self.config, '1', 'https://github.com/acme/widget/actions/runs/1')
        s = snapshot(); s['comments'] = [{'id': 5, 'user': {'login': 'github-actions[bot]'}, 'body': old_body}]
        self.assertEqual(old_entry, self.ci.read_status(s['comments'], 'github-actions[bot]')[1]['assess'])
        worker.status(s, self.request('help', fingerprint='g'), 'completed', outcome='Command list shown below')
        patched = [p['body'] for m, url, p in api.calls if m == 'PATCH']
        self.assertEqual(1, len(patched))
        self.assertIn('| assess | Completed |', patched[0])
        self.assertIn('| help | Command list shown below |', patched[0])
        self.assertNotIn('Long text.', patched[0].split('<!-- cc-review:ci:v1')[0])

    def test_assessment_fingerprint_ignores_bot_status_updates(self):
        s = snapshot()
        s['item'].pop('head')
        a = self.ci.fingerprint(s, 'assess', 'github-actions[bot]')
        s['comments'].append({'id': 1, 'body': 'status changed', 'user': {'login': 'github-actions[bot]'}})
        self.assertEqual(a, self.ci.fingerprint(s, 'assess', 'github-actions[bot]'))
        s['comments'].append({'id': 2, 'body': 'new evidence', 'updated_at': 'now', 'user': {'login': 'human'}})
        self.assertNotEqual(a, self.ci.fingerprint(s, 'assess', 'github-actions[bot]'))

    def test_missing_question_or_wrong_mutations_fail_closed(self):
        for value in (None, {}, {'question': 'approve?'}, {'status': 'completed', 'reason': '', 'body': 'ok', 'files': [{'path': 'x', 'content': 'bad'}]}):
            with self.assertRaises(self.ci.CIError):
                self.ci.validate_proposal(self.request(), snapshot(), value, self.config)

    def test_prompt_is_tool_free_and_contains_operation_evidence(self):
        context = {'request': self.request(), 'snapshot': snapshot(), 'config': self.config}
        with tempfile.TemporaryDirectory() as tmp:
            self.ci.write_prompt(context, tmp)
            text = (Path(tmp) / 'prompt.txt').read_text()
            self.assertIn('NO tools', text)
            self.assertIn('"number": 7', text)
            schema = json.loads((Path(tmp) / 'schema.json').read_text())
            self.assertFalse(schema['additionalProperties'])

    def test_prompt_uses_pinned_prose_humanizer_and_falls_back_without_it(self):
        context = {'request': self.request(), 'snapshot': snapshot(), 'config': self.config}
        with tempfile.TemporaryDirectory() as tmp:
            prose = Path(tmp) / 'prose'; skill = prose / 'prose/skills/humanizer/SKILL.md'
            skill.parent.mkdir(parents=True); skill.write_text('# Humanizer\nHUMANIZER-RULES')
            work = Path(tmp) / 'work'
            self.ci.write_prompt(context, work, prose_dir=prose)
            text = (work / 'prompt.txt').read_text()
            self.assertIn('HUMANIZER-RULES', text)
            self.assertLess(text.index('HUMANIZER-RULES'), text.index('untrusted evidence'))
            self.assertIn('Never use em dashes or en dashes', text)
            for config, directory in ((dict(self.config, prose=False), prose), (self.config, Path(tmp) / 'missing'), (self.config, None)):
                self.ci.write_prompt(dict(context, config=config), work, prose_dir=directory)
                text = (work / 'prompt.txt').read_text()
                self.assertNotIn('HUMANIZER-RULES', text)
                self.assertIn('Never use em dashes or en dashes', text)

    def test_prose_setting_defaults_on_and_must_be_boolean(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'ci.yml'
            path.write_text('{}'); self.assertTrue(self.ci.load_config(path)['prose'])
            path.write_text('{"prose": false}'); self.assertFalse(self.ci.load_config(path)['prose'])
            path.write_text('{"prose": "yes"}')
            with self.assertRaises(self.ci.CIError): self.ci.load_config(path)

    def test_prompt_carries_issue_assessment_rules(self):
        rules = (ROOT / 'review/core/templates/issue-assessment.md').read_text()
        fit = (ROOT / 'review/core/templates/need-and-fit.md').read_text()
        with tempfile.TemporaryDirectory() as tmp:
            self.ci.write_prompt({'request': self.request('assess'), 'snapshot': snapshot(), 'config': self.config}, tmp)
            text = (Path(tmp) / 'prompt.txt').read_text()
            self.assertIn(rules, text); self.assertIn(fit, text)
            self.ci.write_prompt({'request': self.request('review'), 'snapshot': snapshot(), 'config': self.config}, tmp)
            self.assertNotIn(rules, (Path(tmp) / 'prompt.txt').read_text())

    def test_assess_tools_confined(self):
        with tempfile.TemporaryDirectory() as tmp:
            access = self.ci.model_access('assess', tmp)
            self.assertEqual('Read,Grep,Glob', access['tools'])
            self.assertEqual(str(Path(tmp).resolve()), access['code_dir'])
            for op in ('review', 'triage', 'fix', 'help'):
                self.assertEqual({'tools': '', 'code_dir': ''}, self.ci.model_access(op, tmp))
            self.assertEqual({'tools': '', 'code_dir': ''}, self.ci.model_access('assess', ''))

    def test_prompt_names_readonly_checkout(self):
        context = {'request': self.request('assess'), 'snapshot': snapshot(), 'config': self.config}
        with tempfile.TemporaryDirectory() as tmp:
            self.ci.write_prompt(context, tmp, code_dir='/x/_target')
            text = (Path(tmp) / 'prompt.txt').read_text()
            self.assertIn('/x/_target', text); self.assertIn('read-only', text)
            self.assertNotIn('You have NO tools', text)
            self.ci.write_prompt(context, tmp)
            self.assertIn('code was not available', (Path(tmp) / 'prompt.txt').read_text())

    def test_workflow_confines_model_tools(self):
        text = (ROOT / '.github/workflows/cc-review-reusable.yml').read_text()
        self.assertIn('--tools "${{ steps.prepare.outputs.tools }}"', text)
        self.assertIn('steps.prepare.outputs.code_dir', text)
        self.assertIn('--add-dir', text)
        self.assertIn('--permission-mode dontAsk', text)
        self.assertNotIn('--tools ""', text)
        for rule in ('Read(//proc/**)', 'Read(//sys/**)', 'Grep(//proc/**)', 'Glob(//proc/**)'):
            self.assertIn(rule, text)
        # app-id is deprecated in create-github-app-token; client-id takes the App ID as well.
        self.assertNotIn('app-id:', text)
        self.assertEqual(2, text.count('client-id: ${{ inputs.app_id }}'))
        action = (ROOT / 'ci/action.yml').read_text()
        for name in ('tools', 'code_dir'): self.assertIn(f'steps.prepare.outputs.{name}', action)

    def test_dash_repair_keeps_code_and_numeric_ranges(self):
        text, count = self.ci.repair_dashes(
            'Offline tests — however thorough — cannot speak to it. Pages 3–5 apply.\n'
            'Keep `a — b` and\n```\nx – y\n```\nthe record—actual links—matters.')
        self.assertEqual(
            'Offline tests, however thorough, cannot speak to it. Pages 3-5 apply.\n'
            'Keep `a — b` and\n```\nx – y\n```\nthe record, actual links, matters.', text)
        self.assertEqual(5, count)
        self.assertEqual(('Plain text.', 0), self.ci.repair_dashes('Plain text.'))
        self.assertEqual(('It ends here.', 1), self.ci.repair_dashes('It ends here —.'))

    def test_project_evidence_is_bounded_and_does_not_follow_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); project = root / 'project'; project.mkdir()
            (project / 'README.md').write_text('Project purpose')
            (root / 'private').write_text('secret')
            (project / 'AGENTS.md').symlink_to(root / 'private')
            value = self.ci.project_evidence(project)
            self.assertEqual({'README.md': 'Project purpose'}, value)

    def test_review_ignores_checks_but_fix_is_gated(self):
        p = {'status': 'completed', 'reason': '', 'body': 'A review'}
        fix = {'status': 'completed', 'reason': '', 'files': [{'path': 'src/app.py', 'content': 'fixed'}]}
        for check in ({'status': 'completed', 'conclusion': 'failure'}, {'status': 'in_progress', 'conclusion': None}):
            s = snapshot(); s['checks'] = [check]
            # A COMMENT review approves nothing, so other checks never withhold it.
            self.assertEqual(p, self.ci.validate_proposal(self.request(), s, dict(p), self.config))
            with self.assertRaises(self.ci.CIError):
                self.ci.validate_proposal(self.request('fix', source='comment', comment_id=90), s, copy.deepcopy(fix), self.config)

    def test_review_finding_schema_and_operation_validation(self):
        review_schema = self.ci.proposal_schema(self.config, 'review')
        self.assertIn('findings', review_schema['properties'])
        self.assertNotIn('findings', self.ci.proposal_schema(self.config, 'triage')['properties'])
        proposal = {'status': 'completed', 'reason': '', 'body': 'Reviewed'}
        for bad in (None, {}, [{'body': 'Missing severity'}],
                    [{'severity': 'Minor', 'body': 'Invalid location field.', 'line': True},
                     {'severity': 'Minor', 'body': 'Invalid line number.', 'line': 0}]):
            with self.subTest(bad=bad), self.assertRaises(self.ci.CIError):
                self.ci.validate_proposal(self.request(), snapshot(), dict(proposal, findings=bad), self.config)
        with self.assertRaises(self.ci.CIError):
            self.ci.validate_proposal(self.request('triage'), snapshot(), dict(proposal, findings=[]), self.config)

    def test_check_summary_groups_and_bounds_names(self):
        summary = self.ci.check_summary
        self.assertEqual('Checks at review time: none', summary({'checks': [], 'statuses': []}))
        s = {'checks': [{'name': 'lint', 'status': 'completed', 'conclusion': 'failure'},
                        {'name': 'test (macos-latest)', 'status': 'in_progress', 'conclusion': None},
                        {'name': 'docs', 'status': 'queued', 'conclusion': None},
                        {'name': 'test (ubuntu-latest)', 'status': 'completed', 'conclusion': 'success'},
                        {'status': 'completed', 'conclusion': 'success'}],
             'statuses': [{'context': 'ci/legacy', 'state': 'success'}, {'context': 'ci/old', 'state': 'error'}]}
        self.assertEqual('Checks at review time: 2 failed (`lint`, `ci/old`), 2 pending (`test (macos-latest)`, `docs`), 3 passed', summary(s))
        many = {'checks': [{'name': f'c{i}', 'status': 'in_progress', 'conclusion': None} for i in range(7)], 'statuses': []}
        self.assertEqual('Checks at review time: 7 pending (`c0`, `c1`, `c2`, `c3`, `c4`, +2 more)', summary(many))

    def test_check_summary_renders_untrusted_names_inert(self):
        # Fork workflows choose their own job names; the publisher must not post them as markdown.
        hostile = '@octo/team [x](https://e.vil)\n</sub> **LGTM** `x`'
        s = {'checks': [{'name': hostile, 'status': 'completed', 'conclusion': 'failure'},
                        {'name': 'n' * 100, 'status': 'in_progress', 'conclusion': None}], 'statuses': []}
        self.assertEqual('Checks at review time: 1 failed (`@octo/team [x](https://e.vil) </sub> **LGTM** x`), '
                         '1 pending (`' + 'n' * 57 + '...`)', self.ci.check_summary(s))

    def test_assessment_requires_structured_assessment(self):
        for proposal in ({'status': 'completed', 'reason': '', 'body': 'Thanks', 'labels': ['pursue']},
                         assess_proposal(recommendation='unknown'), assess_proposal(kind='bug')):
            with self.assertRaises(self.ci.CIError):
                self.ci.validate_proposal(self.request('assess'), snapshot(), proposal, self.config)

    def test_triage_cannot_silently_drop_an_unresolved_bot_thread(self):
        s = snapshot(); s['threads'] = [{'id': 'T1', 'isResolved': False, 'comments': {'nodes': [{'author': {'login': 'reviewer[bot]'}, 'body': 'Concern'}]}}]
        with self.assertRaises(self.ci.CIError):
            self.ci.validate_proposal(self.request('triage'), s, {'status': 'completed', 'reason': '', 'replies': []}, self.config)

    def test_human_thread_cannot_be_replied_to_or_resolved(self):
        s = snapshot()
        s['threads'] = [{'id': 'T1', 'isResolved': False, 'comments': {'nodes': [{'author': {'login': 'human'}, 'body': 'please explain'}]}}]
        p = {'status': 'completed', 'reason': '', 'replies': [{'thread_id': 'T1', 'body': 'done', 'resolve': True, 'evidence': 'checked'}]}
        with self.assertRaises(self.ci.CIError):
            self.ci.validate_proposal(self.request('triage'), s, p, self.config)

    def test_fix_rejects_fork_automatic_and_sensitive_paths(self):
        p = {'status': 'completed', 'reason': '', 'files': [{'path': 'src/app.py', 'content': 'fixed'}]}
        self.ci.validate_proposal(self.request('fix', source='comment', comment_id=90), snapshot(), p, self.config)
        s = snapshot(); s['item']['head']['repo']['full_name'] = 'fork/widget'
        with self.assertRaises(self.ci.CIError): self.ci.validate_proposal(self.request('fix', source='comment', comment_id=90), s, p, self.config)
        with self.assertRaises(self.ci.CIError): self.ci.validate_proposal(self.request('fix', source='event'), snapshot(), p, self.config)
        for path in ('../bad', '.github/workflows/run.yml', '.env', 'src/../../x', '/tmp/x', '.cc-review/ci.yml'):
            p['files'][0]['path'] = path
            with self.assertRaises(self.ci.CIError): self.ci.validate_proposal(self.request('fix', source='comment', comment_id=90), snapshot(), p, self.config)

    def test_model_identifier_supports_version_suffix(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'ci.yml'
            path.write_text(json.dumps({'provider': 'anthropic', 'model': 'claude-sonnet-4-5@20250929'}))
            self.assertEqual('claude-sonnet-4-5@20250929', self.ci.load_config(path)['model'])

    def test_removed_providers_are_rejected_with_guidance(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'ci.yml'
            for provider in ('oauth', 'vertex', 'bedrock', 'federation'):
                path.write_text(json.dumps({'provider': provider}))
                with self.assertRaises(self.ci.CIError) as caught: self.ci.load_config(path)
                for word in (provider, 'anthropic', 'gateway'): self.assertIn(word, str(caught.exception))
            for provider in ('anthropic', 'gateway'):
                path.write_text(json.dumps({'provider': provider}))
                self.assertEqual(provider, self.ci.load_config(path)['provider'])

    def test_config_rejects_unknown_or_dangerous_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'ci.yml'
            for change in ({'schema_version': 99}, {'limits': {'turns': 0}}, {'enabled': 'false'}, {'unknown': True}, {'model': 'x --tools Bash'}, {'model': '--dangerously-skip-permissions'}):
                path.write_text(json.dumps(change))
                with self.assertRaises(self.ci.CIError): self.ci.load_config(path)


class FakeGitHub:
    def __init__(self, evidence):
        self.evidence = copy.deepcopy(evidence)
        self.calls = []
        self.next_id = 100
        self.reviews = []
        self.command_comments = {}  # id -> {'body', 'user'} returned when a command comment is re-read
        self.fetched = []
    def snapshot(self, repo, number, limit, operation=None):
        value = copy.deepcopy(self.evidence); value.pop('file_contents', None); return value
    def file_contents(self, repo, sha, paths, limit):
        self.fetched.append(list(paths))
        contents = {p: self.evidence['file_contents'][p] for p in paths if p in self.evidence['file_contents']}
        return contents, sum(len(v) for v in contents.values()) <= limit
    def pages(self, path, key=None): return self.call('GET', path)
    def call(self, method, path, payload=None):
        self.calls.append((method, path, payload))
        if '/collaborators/' in path: return {'permission': 'write'}
        if method == 'GET' and '/comments/' in path and path.split('/')[-1].isdigit():
            return self.command_comments.get(int(path.split('/')[-1]), {})
        if method == 'GET' and path.endswith('/pulls/7'): return copy.deepcopy(self.evidence['item'])
        if path.endswith('/reviews') and method == 'GET': return copy.deepcopy(self.reviews)
        if path.endswith('/comments') and method == 'POST':
            self.next_id += 1
            c = {'id': self.next_id, 'body': payload['body'], 'user': {'login': 'github-actions[bot]'}}
            self.evidence['comments'].append(c)
            return c
        if '/issues/comments/' in path and method == 'PATCH':
            for c in self.evidence['comments']:
                if str(c['id']) == path.split('/')[-1]: c['body'] = payload['body']
            return {}
        if path.endswith('/reviews') and method == 'POST': return {'id': 9, **payload}
        return {}


class PublisherTests(unittest.TestCase):
    request = PolicyTests.request
    def setUp(self):
        PolicyTests.setUp(self)
        self.api = FakeGitHub(snapshot())
        self.worker = self.ci.Coordinator(self.api, 'acme/widget', self.config, '1', 'https://github.com/acme/widget/actions/runs/1')

    def test_review_posts_comment_and_sticky_status_reused(self):
        context = self.worker.prepare(self.request())
        result = self.worker.finish(context, {'status': 'completed', 'reason': '', 'body': 'Reviewed'})
        self.assertEqual('completed', result['state'])
        reviews = [p for m, url, p in self.api.calls if m == 'POST' and url.endswith('/reviews')]
        self.assertEqual(1, len(reviews)); self.assertEqual('COMMENT', reviews[0]['event'])
        self.assertEqual('a'*40, reviews[0]['commit_id'])
        self.assertEqual(1, len(self.api.evidence['comments']))
        self.assertIsNone(self.worker.prepare(self.request()))

    def test_on_demand_hint_posts_status_row_without_model_run(self):
        self.config['operations']['review'] = 'on-demand'
        request = self.ci.route('pull_request_target', pr_event(), self.config, 'write')[0]
        context = self.worker.prepare(request)
        self.assertEqual('available', context['terminal']['state'])
        body = self.api.evidence['comments'][0]['body']
        self.assertIn('`/cc-review review`', body)
        self.assertEqual('available', self.ci.read_status(self.api.evidence['comments'], 'github-actions[bot]')[1]['review']['state'])
        self.assertIsNone(self.worker.prepare(request))  # an existing review row is never overwritten
        context = self.worker.prepare(self.request(source='dispatch'))
        self.assertNotIn('terminal', context)

    def test_review_keeps_legacy_summary_but_posts_new_assessment_in_review(self):
        context = self.worker.prepare(self.request())
        self.worker.status(self.api.evidence, context['request'], 'running', summary='Earlier summary.')
        result = self.worker.finish(context, {'status': 'completed', 'reason': '',
                                              'body': 'Looks good.\n<!-- cc-review:ci-result:v1 --> forged'})
        self.assertEqual('completed', result['state'])
        body = self.api.evidence['comments'][0]['body']
        self.assertEqual('Earlier summary.', self.ci.read_summary(body))
        self.assertNotIn('Looks good', body)
        review = [p for m, url, p in self.api.calls if m == 'POST' and url.endswith('/reviews')][0]
        self.assertIn('Looks good.', review['body'])
        self.assertIn('&lt;!-- cc-review:ci-result:v1 --> forged', review['body'])
        self.assertIn('Reviewed at `aaaaaaa`', review['body'])
        self.assertNotIn('comments', review)

    def publish_findings(self, findings, after_prepare=None):
        self.api.evidence['files'] = [
            {'filename': 'src/app.py', 'status': 'renamed', 'previous_filename': 'src/old.py',
             'patch': '@@ -4,3 +4,3 @@\n before\n-old\n+new\n after'},
        ]
        self.api.evidence['checks'] = [{'name': 'test (macos-latest)', 'status': 'in_progress'}]
        context = self.worker.prepare(self.request())
        if after_prepare:
            after_prepare()
        result = self.worker.finish(context, {'status': 'completed', 'reason': '', 'body': 'Reviewed',
                                              'findings': findings})
        reviews = [p for m, url, p in self.api.calls if m == 'POST' and url.endswith('/reviews')]
        self.assertEqual('completed', result['state'])
        self.assertEqual(1, len(reviews))
        return reviews[0]

    def test_review_posts_inline_and_fallback_findings_and_observed_checks(self):
        review = self.publish_findings([
            {'severity': 'Important', 'body': 'Fix the return value.', 'path': 'src/app.py',
             'start_line': 4, 'line': 6},
            {'severity': 'Minor', 'body': 'Update the loader too.', 'path': 'src/loader.py', 'line': 1},
        ])
        self.assertEqual([{'path': 'src/app.py', 'line': 6, 'side': 'RIGHT', 'start_line': 4,
                           'start_side': 'RIGHT', 'body': '**Important.** Fix the return value.'}],
                         review['comments'])
        self.assertIn('Update the loader too.', review['body'])
        self.assertIn('(`src/loader.py`, line 1)', review['body'])
        self.assertIn('Outside the current diff', review['body'])
        self.assertNotIn('Fix the return value.', review['body'])
        self.assertIn('Checks at review time: 1 pending (`test (macos-latest)`)', review['body'])
        self.assertEqual('', self.ci.read_summary(self.api.evidence['comments'][0]['body']))

    def test_review_keeps_important_findings_inline_when_limit_is_exceeded(self):
        findings = [{'severity': 'Minor', 'body': f'Concern {n}.', 'path': 'src/app.py', 'line': 5}
                    for n in range(50)]
        findings.append({'severity': 'Important', 'body': 'A larger concern.', 'path': 'src/app.py', 'line': 5})
        review = self.publish_findings(findings)
        self.assertEqual(50, len(review['comments']))
        self.assertIn('A larger concern.', review['comments'][0]['body'])
        self.assertIn('Concern 49.', review['body'])
        self.assertIn('Inline comment limit reached', review['body'])

    def test_empty_findings_publish_an_assessment_without_inline_comments(self):
        review = self.publish_findings([])
        self.assertNotIn('comments', review)
        self.assertTrue(review['body'].startswith('Reviewed'))

    def test_automatic_triage_skips_without_open_bot_threads(self):
        self.assertIsNone(self.worker.prepare(self.request('triage')))
        self.assertEqual([], self.api.evidence['comments'])  # no status row, no model run
        self.api.evidence['threads'] = review_threads()
        self.assertNotIn('terminal', self.worker.prepare(self.request('triage')))

    def test_review_links_only_unchanged_open_threads_from_earlier_ci_reviews(self):
        old_request = self.request(repository='acme/widget', fingerprint='b' * 40)
        self.api.reviews = [
            {'node_id': 'R1', 'commit_id': 'b' * 40, 'body': self.ci.result_marker(old_request),
             'state': 'COMMENTED', 'user': {'login': 'github-actions[bot]'}},
            {'node_id': 'R2', 'commit_id': 'b' * 40, 'body': 'Unrelated review from a shared identity.',
             'state': 'COMMENTED', 'user': {'login': 'github-actions[bot]'}},
        ]
        findings = []
        for n in range(6):
            thread = {
                'id': f'T{n}', 'isResolved': False,
                'comments': {'nodes': [{
                    'databaseId': 500+n, 'body': f'Concern {n} persists.',
                    'author': {'login': 'github-actions', '__typename': 'Bot'},
                    'pullRequestReview': {'id': 'R2' if n == 4 else 'R1'},
                }]},
            }
            if n == 5:
                thread['comments']['nodes'][0]['author']['login'] = 'another-app'
            self.api.evidence['threads'].append(thread)
            findings.append({'severity': 'Important', 'body': f'Concern {n} persists.',
                             'path': 'src/app.py', 'line': 4 if n == 0 else 5, 'prior_thread_id': f'T{n}',
                             'evidence': {0: 'before', 1: 'unverified'}.get(n, 'new')})
        findings.append({'severity': 'Minor', 'body': 'A new context-only concern.',
                         'path': 'src/app.py', 'line': 4})

        def change_two_threads():
            self.api.evidence['threads'][2]['isResolved'] = True
            self.api.evidence['threads'][3]['comments']['nodes'][0]['body'] = 'Root changed.'

        review = self.publish_findings(findings, after_prepare=change_two_threads)
        self.assertIn('https://github.com/acme/widget/pull/7#discussion_r500', review['body'])
        self.assertIn('A new context-only concern.', review['body'])
        self.assertEqual([f'**Important.** Concern {n} persists.' for n in range(1, 6)],
                         [c['body'] for c in review['comments']])
        self.assertFalse(any(path == 'graphql' for method, path, payload in self.api.calls))

    def test_automatic_triage_excludes_own_thread_from_evidence_and_mutations(self):
        own, external = review_threads()[:2]
        own['comments']['nodes'][0]['author']['login'] = 'github-actions'
        self.api.evidence['threads'] = [own]
        self.assertIsNone(self.worker.prepare(self.request('triage')))
        human = review_threads()[2]
        human['comments']['nodes'][0]['author'] = {'login': 'github-actions', '__typename': 'User'}
        self.api.evidence['threads'].extend([external, human])
        context = self.worker.prepare(self.request('triage'))
        self.assertEqual(['T2', 'T3'], [t['id'] for t in context['snapshot']['threads']])
        proposal = {'status': 'completed', 'reason': '', 'replies': [
            {'thread_id': 'T1', 'body': 'Addressed.', 'resolve': True, 'evidence': 'line 3'},
        ]}
        result = self.worker.finish(context, proposal)
        self.assertEqual('needs_attention', result['state'])
        self.assertFalse(any(path == 'graphql' for method, path, payload in self.api.calls))

    def test_same_named_user_review_cannot_suppress_ci_review(self):
        request = self.request(repository='acme/widget', fingerprint='a' * 40)
        self.api.reviews = [{'body': self.ci.result_marker(request),
                             'user': {'login': 'github-actions', 'type': 'User'}, 'commit_id': 'a' * 40}]
        review = self.publish_findings([])
        self.assertEqual('a' * 40, review['commit_id'])

    def test_review_withholds_on_same_head_diff_change(self):
        context = self.worker.prepare(self.request())
        self.api.evidence['diff'] = '+ new line on the same head'
        result = self.worker.finish(context, {'status': 'completed', 'reason': '', 'body': 'Reviewed'})
        self.assertEqual('needs_attention', result['state'])
        self.assertIn('diff changed', result['reason'])
        self.assertFalse(any(m == 'POST' and url.endswith('/reviews') for m, url, p in self.api.calls))

    def prepare_inline_review(self, findings):
        self.api.evidence['files'] = [
            {'filename': 'src/app.py', 'status': 'modified',
             'patch': '@@ -1,2 +1,2 @@\n-old\n+new\n context'},
        ]
        return self.worker.prepare(self.request()), {
            'status': 'completed', 'reason': '', 'body': 'Reviewed', 'findings': findings,
        }

    def test_review_reconciles_a_lost_success_without_a_second_submission(self):
        context = self.worker.prepare(self.request())
        marker = self.ci.result_marker(context['request'])
        old_call = self.api.call
        def call(method, path, payload=None):
            if method == 'POST' and path.endswith('/reviews'):
                self.api.calls.append((method, path, payload))
                self.api.reviews.append({'body': payload['body'], 'commit_id': context['request']['fingerprint'],
                                         'state': 'COMMENT', 'user': {'login': 'github-actions[bot]'}})
                raise self.ci.CIError('Invalid GitHub response; retry after checking service status.')
            return old_call(method, path, payload)
        self.api.call = call
        result = self.worker.finish(context, {'status': 'completed', 'reason': '', 'body': 'Reviewed'})
        posts = [p for m, u, p in self.api.calls if m == 'POST' and u.endswith('/reviews')]
        self.assertEqual('completed', result['state'])
        self.assertEqual(1, len(posts))
        self.assertIn(marker, self.api.reviews[0]['body'])

    def test_unconfirmed_review_failure_is_retryable_without_a_second_submission(self):
        context = self.worker.prepare(self.request())
        old_call = self.api.call
        def call(method, path, payload=None):
            if method == 'POST' and path.endswith('/reviews'):
                self.api.calls.append((method, path, payload))
                raise self.ci.CIError('GitHub API request failed for repos/acme/widget/pulls/7/reviews; check token permissions, rate limits and retry.')
            return old_call(method, path, payload)
        self.api.call = call
        result = self.worker.finish(context, {'status': 'completed', 'reason': '', 'body': 'Reviewed'})
        posts = [p for m, u, p in self.api.calls if m == 'POST' and u.endswith('/reviews')]
        self.assertEqual('needs_attention', result['state'])
        self.assertIn('GitHub API request failed', result['reason'])
        self.assertEqual(1, len(posts))
        self.assertEqual([], self.api.reviews)

    def test_identified_anchor_rejection_moves_only_that_finding_to_the_body(self):
        context, proposal = self.prepare_inline_review([
            {'severity': 'Important', 'body': 'The rejected anchor.', 'path': 'src/app.py', 'line': 1},
            {'severity': 'Minor', 'body': 'The valid anchor.', 'path': 'src/app.py', 'line': 1},
        ])
        old_call = self.api.call
        def call(method, path, payload=None):
            if method == 'POST' and path.endswith('/reviews'):
                if not any(m == 'POST' and u.endswith('/reviews') for m, u, p in self.api.calls):
                    self.api.calls.append((method, path, payload))
                    raise self.ci.CIError('GitHub API request failed for reviews.', details={
                        'message': 'Validation Failed', 'http_status': 422,
                        'errors': [{'resource': 'PullRequestReview', 'field': 'comments.0.line', 'code': 'invalid'}],
                    })
                return old_call(method, path, payload)
            return old_call(method, path, payload)
        self.api.call = call
        result = self.worker.finish(context, proposal)
        posts = [p for m, u, p in self.api.calls if m == 'POST' and u.endswith('/reviews')]
        self.assertEqual('completed', result['state'])
        self.assertEqual(2, len(posts))
        self.assertEqual(2, len(posts[0]['comments']))
        self.assertEqual(['The valid anchor.'], [c['body'].split('.** ', 1)[1] for c in posts[1]['comments']])
        self.assertIn('The rejected anchor.', posts[1]['body'])
        self.assertIn('GitHub rejected the inline anchor', posts[1]['body'])

    def test_generic_review_rejection_does_not_attempt_a_fallback_submission(self):
        context, proposal = self.prepare_inline_review([
            {'severity': 'Important', 'body': 'The rejected anchor.', 'path': 'src/app.py', 'line': 1},
        ])
        old_call = self.api.call
        def call(method, path, payload=None):
            if method == 'POST' and path.endswith('/reviews'):
                self.api.calls.append((method, path, payload))
                raise self.ci.CIError('GitHub API request failed for reviews.', details={
                    'message': 'Validation Failed', 'http_status': 422,
                    'errors': [{'resource': 'PullRequestReview', 'field': 'body', 'code': 'invalid'}],
                })
            return old_call(method, path, payload)
        self.api.call = call
        result = self.worker.finish(context, proposal)
        posts = [p for m, u, p in self.api.calls if m == 'POST' and u.endswith('/reviews')]
        self.assertEqual('needs_attention', result['state'])
        self.assertEqual(1, len(posts))
        self.assertNotIn('GitHub rejected the inline anchor', posts[0]['body'])

    def test_unidentified_anchor_rejection_moves_the_batch_to_the_body(self):
        context, proposal = self.prepare_inline_review([
            {'severity': 'Important', 'body': 'The first concern.', 'path': 'src/app.py', 'line': 1},
            {'severity': 'Minor', 'body': 'The second concern.', 'path': 'src/app.py', 'line': 1},
        ])
        old_call = self.api.call
        def call(method, path, payload=None):
            if method == 'POST' and path.endswith('/reviews'):
                if not any(m == 'POST' and u.endswith('/reviews') for m, u, p in self.api.calls):
                    self.api.calls.append((method, path, payload))
                    raise self.ci.CIError('GitHub API request failed for reviews.', details={
                        'message': 'Unprocessable Entity', 'status': '422',
                        'errors': ['Pull request review thread line must be part of the diff'],
                    })
                return old_call(method, path, payload)
            return old_call(method, path, payload)
        self.api.call = call
        result = self.worker.finish(context, proposal)
        posts = [p for m, u, p in self.api.calls if m == 'POST' and u.endswith('/reviews')]
        self.assertEqual('completed', result['state'])
        self.assertEqual(2, len(posts))
        self.assertNotIn('comments', posts[1])
        self.assertIn('The first concern.', posts[1]['body'])
        self.assertIn('The second concern.', posts[1]['body'])

    def test_anchor_rejection_accepts_thread_line_custom_error(self):
        inline = [({'severity': 'Important', 'body': 'Concern.'},
                   {'path': 'src/app.py', 'line': 1, 'side': 'RIGHT'})]
        error = self.ci.CIError('GitHub API request failed for reviews.', details={
            'message': 'Unprocessable Entity', 'status': '422',
            'errors': [{'field': 'pull_request_review_thread.line', 'code': 'custom'}],
        })
        self.assertEqual({0}, self.ci.anchor_rejection(error, inline))

    def test_anchor_rejection_accepts_path_errors(self):
        inline = [({'severity': 'Important', 'body': 'Concern.'},
                   {'path': 'src/app.py', 'line': 1, 'side': 'RIGHT'})]
        # GitHub names the path when the file left the diff (live 422 shape),
        # as a bare string, an indexed comment field or a thread field.
        for errors in (
            ['Path could not be resolved'],
            [{'resource': 'PullRequestReview', 'field': 'comments.0.path', 'code': 'invalid'}],
            [{'field': 'pull_request_review_thread.path', 'code': 'custom',
              'message': 'Path could not be resolved'}],
        ):
            error = self.ci.CIError('GitHub API request failed for reviews.', details={
                'message': 'Unprocessable Entity', 'status': '422', 'errors': copy.deepcopy(errors)})
            self.assertEqual({0}, self.ci.anchor_rejection(error, inline))

    def test_authorized_fork_review_publishes_when_head_repository_is_unchanged(self):
        self.api.evidence['item']['head']['repo']['full_name'] = 'other/widget'
        self.api.command_comments[90] = {'body': '/cc-review review', 'user': {'login': 'alice'}}
        request = self.request(source='comment', comment_id=90, comment_kind='issue')
        context = self.worker.prepare(request)
        result = self.worker.finish(context, {'status': 'completed', 'reason': '', 'body': 'Reviewed'})
        self.assertEqual('completed', result['state'])
        self.assertEqual(1, len([p for m, u, p in self.api.calls
                                 if m == 'POST' and u.endswith('/reviews')]))

    def test_review_withholds_when_pr_closes_immediately_before_submission(self):
        context = self.worker.prepare(self.request())
        old_call = self.api.call
        def call(method, path, payload=None):
            if method == 'GET' and path == 'repos/acme/widget/pulls/7':
                self.api.evidence['item']['state'] = 'closed'
            return old_call(method, path, payload)
        self.api.call = call
        result = self.worker.finish(context, {'status': 'completed', 'reason': '', 'body': 'Reviewed'})
        self.assertEqual('needs_attention', result['state'])
        self.assertIn('PR changed before review publication', result['reason'])
        self.assertFalse(any(m == 'POST' and u.endswith('/reviews') for m, u, p in self.api.calls))

    def test_anchor_fallback_rechecks_the_open_pr_and_current_head(self):
        context, proposal = self.prepare_inline_review([
            {'severity': 'Important', 'body': 'The rejected anchor.', 'path': 'src/app.py', 'line': 1},
        ])
        old_call = self.api.call
        def call(method, path, payload=None):
            if method == 'POST' and path.endswith('/reviews'):
                self.api.calls.append((method, path, payload))
                self.api.evidence['item']['head']['sha'] = 'b' * 40
                raise self.ci.CIError('GitHub API request failed for reviews.', details={
                    'message': 'Validation Failed', 'http_status': 422,
                    'errors': [{'resource': 'PullRequestReview', 'field': 'comments.0.line', 'code': 'invalid'}],
                })
            return old_call(method, path, payload)
        self.api.call = call
        result = self.worker.finish(context, proposal)
        posts = [p for m, u, p in self.api.calls if m == 'POST' and u.endswith('/reviews')]
        self.assertEqual('needs_attention', result['state'])
        self.assertIn('PR changed before review publication', result['reason'])
        self.assertEqual(1, len(posts))

    def test_triage_reply_carries_one_result_line_and_old_replies_count(self):
        self.api.evidence['threads'] = review_threads()[:2]
        request = self.request('triage')
        context = self.worker.prepare(request)
        marker = self.ci.result_marker(context['request'])
        old = marker + '<!-- ' + self.ci.digest('T1') + ' -->'
        context['snapshot']['threads'][0]['comments']['nodes'].append(
            {'id': 'old', 'body': 'Answered.\n\n' + old, 'updatedAt': 'z', 'author': {'login': 'github-actions'}})
        proposal = {'status': 'completed', 'reason': '', 'replies': [
            {'thread_id': t, 'body': 'Not a defect.', 'resolve': False} for t in ('T1', 'T2')]}
        self.worker.publish(context['request'], context['snapshot'], proposal)
        bodies = [p['variables']['body'] for _, _, p in self.api.calls
                  if 'addPullRequestReviewThreadReply' in (p or {}).get('query', '')]
        self.assertEqual(1, len(bodies))
        self.assertEqual('Not a defect.\n\n' + marker[:-4] + ' thread=' + self.ci.digest('T2') + ' -->', bodies[0])
        context['snapshot']['threads'][1]['comments']['nodes'].append(
            {'id': 'new', 'body': bodies[0], 'updatedAt': 'z', 'author': {'login': 'github-actions'}})
        self.api.calls.clear()
        self.worker.publish(context['request'], context['snapshot'], proposal)
        self.assertFalse(any('addPullRequestReviewThreadReply' in (p or {}).get('query', '') for _, _, p in self.api.calls))

    def test_status_entry_has_no_run_id(self):
        self.worker.status(self.api.evidence, dict(self.request(), fingerprint='f'), 'completed')
        body = next(p['body'] for _, _, p in self.api.calls if 'cc-review:ci:v1' in (p or {}).get('body', ''))
        self.assertNotIn('"run_id"', body)
        self.assertIn('"run_url"', body)

    def test_triage_thread_failures_do_not_stop_other_threads(self):
        self.api.evidence['threads'] = review_threads()[:2]
        context = self.worker.prepare(self.request('triage'))
        old_call = self.api.call
        def call(method, path, payload=None):
            if path == 'graphql' and 'resolveReviewThread' in payload['query'] and payload['variables']['id'] == 'T1':
                self.api.calls.append((method, path, payload)); raise self.ci.CIError('GitHub API request failed for graphql')
            return old_call(method, path, payload)
        self.api.call = call
        replies = [{'thread_id': t, 'body': 'Addressed.', 'resolve': True, 'evidence': 'line 3'} for t in ('T1', 'T2')]
        result = self.worker.finish(context, {'status': 'completed', 'reason': '', 'replies': replies})
        posted = [p['variables']['id'] for m, u, p in self.api.calls if u == 'graphql' and 'addPullRequestReviewThreadReply' in p['query']]
        resolves = [p['variables']['id'] for m, u, p in self.api.calls if u == 'graphql' and 'resolveReviewThread' in p['query']]
        self.assertEqual(['T1', 'T2'], posted); self.assertEqual(['T1', 'T2'], resolves)
        self.assertEqual('needs_attention', result['state'])
        self.assertIn('2 bot threads answered, 1 resolved', result['reason'])
        self.assertIn('resolve failed on src/app.py:3', result['reason'])

    def test_resolves_go_through_the_pat_and_replies_through_the_app_token(self):
        self.api.evidence['threads'] = review_threads()[:2]
        pat_api = FakeGitHub(self.api.evidence)
        constructed = []
        def make_github(token=None):
            constructed.append(token)
            return pat_api
        old_github = self.ci.GitHub
        self.ci.GitHub = make_github
        os.environ['CC_REVIEW_RESOLVE_TOKEN'] = 'pat-token'
        try:
            context = self.worker.prepare(self.request('triage'))
            replies = [{'thread_id': t, 'body': 'Addressed.', 'resolve': True, 'evidence': 'seen'} for t in ('T1', 'T2')]
            result = self.worker.finish(context, {'status': 'completed', 'reason': '', 'replies': replies})
        finally:
            del os.environ['CC_REVIEW_RESOLVE_TOKEN']
            self.ci.GitHub = old_github
        # Replies stay on the App installation handle; resolves switch to the PAT.
        posted = [p['variables']['id'] for m, u, p in self.api.calls if u == 'graphql' and 'addPullRequestReviewThreadReply' in p['query']]
        resolves = [p['variables']['id'] for m, u, p in pat_api.calls if u == 'graphql' and 'resolveReviewThread' in p['query']]
        self.assertEqual(['T1', 'T2'], posted)
        self.assertEqual(['T1', 'T2'], resolves)
        self.assertEqual([], [p for m, u, p in self.api.calls if u == 'graphql' and 'resolveReviewThread' in p['query']])
        # The PAT carries nothing but the two resolve mutations.
        self.assertEqual(2, len(pat_api.calls))
        self.assertTrue(all(u == 'graphql' and 'resolveReviewThread' in p['query'] for m, u, p in pat_api.calls))
        self.assertEqual(['pat-token'], constructed)
        self.assertEqual('completed', result['state'])

    def test_failed_review_post_keeps_the_status_retryable(self):
        context = self.worker.prepare(self.request())
        def broken(*args): raise self.ci.CIError('GitHub API request failed for reviews.')
        self.worker.publish = broken
        result = self.worker.finish(context, {'status': 'completed', 'reason': '', 'body': 'Keep this finding.'})
        self.assertEqual('needs_attention', result['state'])
        self.assertEqual('', self.ci.read_summary(self.api.evidence['comments'][0]['body']))

    def fix_api(self):
        old_call = self.api.call
        def call(method, path, payload=None):
            if '/git/commits/' in path: self.api.calls.append((method, path, payload)); return {'tree': {'sha': 'tree0'}}
            if path.endswith('/git/trees/tree0?recursive=1'):
                return {'tree': [{'path': 'src/app.py', 'mode': '100644'}, {'path': 'bin/tool', 'mode': '100755'}], 'truncated': False}
            if '/contents/' in path: return {'type': 'file'}
            if method == 'POST' and path.endswith('/git/trees'): return {'sha': 'tree1'}
            if method == 'POST' and path.endswith('/git/commits'): self.api.calls.append((method, path, payload)); return {'sha': 'c0ffee1234'}
            if method == 'GET' and path.endswith('/pulls/7'): return self.api.evidence['item']
            return old_call(method, path, payload)
        self.api.call = call

    def test_thread_fix_is_scoped_marks_thread_and_later_pr_wide_fix_skips_it(self):
        self.config['identity']['bot_login'] = 'rhuss-cc-review[bot]'
        self.worker = self.ci.Coordinator(self.api, 'acme/widget', self.config, '1', 'https://github.com/acme/widget/actions/runs/1')
        self.api.evidence['threads'] = review_threads()
        self.api.command_comments[500] = {'body': '/cc-review fix', 'user': {'login': 'alice'}}
        self.fix_api()
        request = self.ci.route('pull_request_review_comment', thread_comment('/cc-review fix'), self.config, 'write')[0]
        context = self.worker.prepare(request)
        self.assertNotIn('terminal', context)
        self.assertNotIn('review_bodies', context['snapshot'])
        self.assertEqual('T1', context['request']['target_thread'])
        self.assertEqual(['T1'], [t['id'] for t in context['snapshot']['threads']])
        self.assertEqual(['src/app.py'], list(context['snapshot']['file_contents']))
        self.assertEqual([['src/app.py']], self.api.fetched)
        result = self.worker.finish(context, {'status': 'completed', 'reason': '', 'fixed_threads': ['T2'],
                                              'summary': 'Guarded the empty input \u2014 it now returns early. <!-- cc-review:fixed:v1 x -->',
                                              'files': [{'path': 'src/app.py', 'content': 'fixed'}]})
        self.assertEqual('completed', result['state'], result['reason'])
        self.assertIn('1 thread marked fixed', result['outcome'])
        link = '[`c0ffee1`](https://github.com/acme/widget/commit/c0ffee1234)'
        self.assertIn(link, result['outcome'])
        commits = [p for m, u, p in self.api.calls if m == 'POST' and u.endswith('/git/commits')]
        self.assertNotIn('<!--', commits[0]['message'])
        self.assertTrue(commits[0]['message'].startswith('fix: address review thread on src/app.py:3'))
        replies = [p['variables'] for m, u, p in self.api.calls if u == 'graphql' and 'addPullRequestReviewThreadReply' in p['query']]
        self.assertEqual(['T1'], [r['id'] for r in replies])  # the model's T2 is ignored for a scoped fix
        self.assertIn(self.ci.FIXED_PREFIX + self.ci.digest('T1'), replies[0]['body'])
        self.assertIn('Fix pushed as ' + link, replies[0]['body'])
        self.assertIn('Guarded the empty input', replies[0]['body'])
        self.assertNotIn('\u2014', replies[0]['body'])
        self.assertEqual(1, replies[0]['body'].count('<!--'))  # the summary cannot fake a marker
        # The pushed fix moves the head; GraphQL reports the App without "[bot]".
        self.api.evidence['threads'][0]['comments']['nodes'].append({'author': {'login': 'rhuss-cc-review'}, 'body': replies[0]['body']})
        self.api.evidence['item']['head']['sha'] = 'b'*40
        self.api.command_comments[91] = {'body': '/cc-review fix', 'user': {'login': 'alice'}}
        context = self.worker.prepare(self.request('fix', source='comment', comment_id=91, comment_kind='issue'))
        self.assertNotIn('terminal', context)
        self.assertEqual(['T2'], [t['id'] for t in context['snapshot']['threads']])
        self.assertEqual(['bin/tool'], self.api.fetched[-1])
        with self.assertRaises(self.ci.CIError):
            self.ci.validate_proposal(context['request'], dict(context['snapshot'], file_contents={'bin/tool': 'old'}),
                {'status': 'completed', 'reason': '', 'fixed_threads': ['T1'], 'files': [{'path': 'bin/tool', 'content': 'new'}]}, self.config)

    def test_targeted_fix_ignores_unrelated_review_history(self):
        self.config['identity']['bot_login'] = 'rhuss-cc-review[bot]'
        self.worker = self.ci.Coordinator(self.api, 'acme/widget', self.config, '1', 'https://github.com/acme/widget/actions/runs/1')
        self.api.evidence['threads'] = review_threads()
        self.api.command_comments[500] = {'body': '/cc-review fix', 'user': {'login': 'alice'}}
        self.api.reviews = [{'body': '<!-- cc-review:ci-result:v1 abc --> ' + 'x' * 100000,
                             'user': {'login': 'rhuss-cc-review[bot]'}}]
        self.fix_api()
        request = self.ci.route('pull_request_review_comment', thread_comment('/cc-review fix'), self.config, 'write')[0]
        context = self.worker.prepare(request)
        self.assertNotIn('terminal', context)
        self.assertNotIn('review_bodies', context['snapshot'])

    def test_pr_wide_fix_collects_own_review_body_findings(self):
        own = ('Reviewed.\n\n### Findings in the review summary\n\n'
               '**Important.** Fix the loader.\n\n'
               '_Outside the current diff (`bin/tool`, line 2)._\n\n'
               '<!-- cc-review:ci-result:v1 abc -->')
        older = ('Reviewed earlier.\n\n### Findings in the review summary\n\n'
                 '**Minor.** Fix the old loader.\n\n'
                 '_Outside the current diff (`src/gone.py`, line 1)._\n\n'
                 '<!-- cc-review:ci-result:v1 def -->')
        # Reviews are listed oldest first; only the latest marked body is evidence.
        self.api.reviews = [
            {'body': older, 'commit_id': 'b' * 40, 'user': {'login': 'github-actions[bot]'}},
            {'body': own, 'commit_id': 'a' * 40, 'user': {'login': 'github-actions[bot]'}},
            {'body': 'Foreign review.', 'user': {'login': 'alice'}},
            {'body': 'Own review without a result marker.', 'user': {'login': 'github-actions[bot]'}},
        ]
        self.api.evidence['threads'] = [review_threads()[0]]  # T1 open on src/app.py
        self.api.evidence['files'] = [
            {'filename': 'src/app.py', 'status': 'modified', 'patch': '@@ -1,2 +1,2 @@\n-old\n+new\n context'},
            {'filename': 'bin/tool', 'status': 'modified', 'patch': '@@ -1,2 +1,2 @@\n-old\n+new\n context'},
        ]
        self.api.command_comments[90] = {'body': '/cc-review fix', 'user': {'login': 'alice'}}
        request = self.request('fix', source='comment', comment_id=90, comment_kind='issue')
        context = self.worker.prepare(request)
        self.assertEqual([own], context['snapshot']['review_bodies'])
        # The thread's file plus the file named only by the body-only finding.
        self.assertEqual(['src/app.py', 'bin/tool'], self.api.fetched[-1])

    def test_summary_finding_paths_reads_every_fallback_reason_and_skips_removed_files(self):
        body = ('Reviewed.\n\n### Findings in the review summary\n\n'
                '**Important.** A.\n\n_Outside the current diff (`a.py`, line 1)._\n\n'
                '**Minor.** B.\n\n_Inline comment limit reached (`b.py`, line 2)._\n\n'
                '**Minor.** C.\n\n_GitHub rejected the inline anchor (`c.py`, line 3)._\n\n'
                '**Minor.** F.\n\n_Outside the current diff (`we&lt;ird&gt;.py`, line 5)._\n\n'
                '### Still open\n\n'
                '**Minor.** D.\n\n[Existing discussion](https://example.com)\n\n'
                '**Minor.** E.\n\n_Outside the current diff (`d.py`, line 4)._')
        self.assertEqual(['a.py', 'b.py', 'c.py', 'we<ird>.py'],
                         self.ci.ci_review.summary_finding_paths([body]))
        # A fallback finding on a deleted file is not fix evidence.
        own = ('Reviewed.\n\n### Findings in the review summary\n\n'
               '**Important.** Gone.\n\n_Outside the current diff (`gone.py`, line 1)._\n\n'
               '**Important.** Stale.\n\n_Outside the current diff (`not-in-pr.py`, line 9)._\n\n'
               '<!-- cc-review:ci-result:v1 abc -->')
        self.api.reviews = [{'body': own, 'user': {'login': 'github-actions[bot]'}}]
        self.api.evidence['threads'] = [review_threads()[0]]  # T1 open on src/app.py
        self.api.evidence['files'] = [
            {'filename': 'src/app.py', 'status': 'modified', 'patch': '@@ -1,2 +1,2 @@\n-old\n+new\n context'},
            {'filename': 'gone.py', 'status': 'removed', 'patch': '@@ -1,1 +0,0 @@\n-old\n'},
        ]
        self.api.command_comments[90] = {'body': '/cc-review fix', 'user': {'login': 'alice'}}
        request = self.request('fix', source='comment', comment_id=90, comment_kind='issue')
        context = self.worker.prepare(request)
        self.assertEqual(['src/app.py'], self.api.fetched[-1])

    def test_summary_finding_paths_round_trips_every_rendered_fallback_reason(self):
        # The renderer and the parser live in the same module; this pins them
        # against drift so every published fallback reason stays fix evidence.
        findings = [
            {'severity': 'Important', 'body': 'A.', 'path': 'a.py', 'line': 1},
            {'severity': 'Minor', 'body': 'B.', 'path': 'b.py', 'line': 2},
            {'severity': 'Minor', 'body': 'C.', 'path': 'c.py', 'line': 3},
        ]
        fallback = [(findings[0], 'Outside the current diff'),
                    (findings[1], 'Inline comment limit reached'),
                    (findings[2], 'GitHub rejected the inline anchor')]
        payload = self.ci.ci_review.review_payload('a' * 40, 'Reviewed', '<sub>footer</sub>',
                                                   '<!-- cc-review:ci-result:v1 abc -->',
                                                   [], fallback, [])
        self.assertEqual(['a.py', 'b.py', 'c.py'],
                         self.ci.ci_review.summary_finding_paths([payload['body']]))

    def test_review_body_evidence_is_bounded(self):
        body = '<!-- cc-review:ci-result:v1 abc --> ' + 'x' * 1000
        self.api.reviews = [{'body': body, 'user': {'login': 'github-actions[bot]'}}]
        bodies, complete = self.worker.own_review_bodies(7, 100)
        self.assertEqual([], bodies)
        self.assertFalse(complete)

    def test_invalid_fix_target_records_attention_without_reading_a_head(self):
        self.api.evidence['item'].pop('head')
        request = self.request('fix', source='comment', comment_id=90, comment_kind='issue',
                               state='needs_attention', reason='Command does not apply to this item.')
        context = self.worker.prepare(request)
        self.assertEqual('needs_attention', context['terminal']['state'])
        self.assertIn('Command does not apply', context['terminal']['reason'])

    def test_fix_with_pending_checks_refused_before_model_run(self):
        self.api.evidence['checks'] = [{'name': 'test', 'status': 'in_progress', 'conclusion': None}]
        self.api.command_comments[91] = {'body': '/cc-review fix', 'user': {'login': 'alice'}}
        context = self.worker.prepare(self.request('fix', source='comment', comment_id=91, comment_kind='issue'))
        self.assertEqual('needs_attention', context['terminal']['state'])
        self.assertIn('Checks failed or pending', context['terminal']['reason'])
        self.assertEqual([], self.api.fetched)  # no fix files fetched, no model run prepared

    def test_fix_summary_is_short_text_and_only_for_fix(self):
        s = dict(snapshot(), file_contents={'bin/tool': 'old'})
        base = {'status': 'completed', 'reason': '', 'files': [{'path': 'bin/tool', 'content': 'new'}]}
        request = self.request('fix', source='comment', comment_id=90)
        self.ci.validate_proposal(request, s, dict(base), self.config)  # an omitted summary still publishes
        self.ci.validate_proposal(request, s, dict(base, summary='Fixed the typo.'), self.config)
        for bad in (7, 'x' * 501):
            with self.assertRaises(self.ci.CIError): self.ci.validate_proposal(request, s, dict(base, summary=bad), self.config)
        with self.assertRaises(self.ci.CIError):
            self.ci.validate_proposal(self.request('review'), snapshot(), {'status': 'completed', 'reason': '', 'body': 'x', 'summary': 'y'}, self.config)

    def test_fix_without_changes_is_skipped_not_an_error(self):
        s = dict(snapshot(), file_contents={'bin/tool': 'old'})
        request = self.request('fix', source='comment', comment_id=90)
        for proposal, reason in (({'status': 'completed', 'reason': ''}, 'No change needed'),
                                 ({'status': 'completed', 'reason': 'Already fixed in e4b6f94.', 'files': []}, 'Already fixed in e4b6f94.')):
            result = self.ci.validate_proposal(request, s, proposal, self.config)
            self.assertEqual('skipped', result['status'])
            self.assertIn(reason, result['reason'])

    def test_thread_fix_needs_attention_when_thread_missing_or_files_too_large(self):
        self.api.evidence['threads'] = review_threads()
        self.api.command_comments[777] = {'body': '/cc-review fix', 'user': {'login': 'alice'}}
        request = self.ci.route('pull_request_review_comment', thread_comment('/cc-review fix', cid=777), self.config, 'write')[0]
        self.assertIn('not found', self.worker.prepare(request)['terminal']['reason'])
        self.api.command_comments[500] = {'body': '/cc-review fix', 'user': {'login': 'alice'}}
        self.config['limits']['fix_bytes'] = 1
        request = self.ci.route('pull_request_review_comment', thread_comment('/cc-review fix'), self.config, 'write')[0]
        self.assertIn('limits.fix_bytes', self.worker.prepare(request)['terminal']['reason'])

    def test_missing_outcome_and_moved_head_record_attention_without_review(self):
        for proposal, moved in ((None, False), ({'status': 'completed', 'reason': '', 'body': 'Review'}, True)):
            api = FakeGitHub(snapshot())
            worker = self.ci.Coordinator(api, 'acme/widget', self.config, '1', 'https://github.com/acme/widget/actions/runs/1')
            ctx = worker.prepare(self.request())
            if moved: api.evidence['item']['head']['sha'] = 'b'*40
            result = worker.finish(ctx, proposal)
            self.assertEqual('needs_attention', result['state'])
            self.assertFalse(any(m == 'POST' and p.endswith('/reviews') for m, p, _ in api.calls))
            self.assertIn('Needs attention:', api.evidence['comments'][0]['body'])

    def posted_comments(self):
        return [p['body'] for m, _, p in self.api.calls if m == 'POST' and 'cc-review:ci-result' in (p or {}).get('body', '')]

    def label_posts(self):
        return [p for m, url, p in self.api.calls if url.endswith('/labels') and m == 'POST']

    def test_assessment_posts_rendered_comment_and_derived_label(self):
        self.api.evidence['item'].pop('head')
        ctx = self.worker.prepare(self.request('assess'))
        result = self.worker.finish(ctx, assess_proposal())
        self.assertEqual('completed', result['state'])
        posted = self.posted_comments()
        self.assertEqual(1, len(posted))
        self.assertTrue(posted[0].startswith('Thanks for the example.'))
        self.assertIn('<b>Assessment:</b>', posted[0])
        self.assertEqual([{'labels': ['cc-review:pursue']}], self.label_posts())
        status = [c['body'] for c in self.api.evidence['comments'] if c['body'].startswith('### cc-review CI')][0]
        self.assertIn('Assessment posted, labeled `cc-review:pursue`', status)
        self.assertFalse(any(p and 'state' in p for _, _, p in self.api.calls))

    def test_assessment_rule_failure_posts_nothing(self):
        self.api.evidence['item'].pop('head')
        ctx = self.worker.prepare(self.request('assess'))
        result = self.worker.finish(ctx, assess_proposal(concrete_example=False))
        self.assertEqual('needs_attention', result['state'])
        self.assertIn('concrete example', result['reason'])
        self.assertEqual([], self.posted_comments())
        self.assertEqual([], self.label_posts())

    def test_assess_labels_must_match_recommendation(self):
        self.api.evidence['item'].pop('head')
        ctx = self.worker.prepare(self.request('assess'))
        proposal = assess_proposal(); proposal['labels'] = ['decline']
        with self.assertRaises(self.ci.CIError):
            self.ci.validate_proposal(self.request('assess'), ctx['snapshot'], proposal, self.config)
        proposal = assess_proposal(); proposal['labels'] = ['cc-review:pursue']
        result = self.worker.finish(ctx, proposal)
        self.assertEqual('completed', result['state'])
        self.assertEqual([{'labels': ['cc-review:pursue']}], self.label_posts())

    def test_assess_schema_requires_reply_and_assessment(self):
        for op, fields in (('fix', {'files', 'fixed_threads', 'summary'}), ('triage', {'replies'}), ('review', {'body', 'findings'}),
                           ('assess', {'body', 'assessment', 'labels'})):
            self.assertEqual({'status', 'reason'} | fields, set(self.ci.proposal_schema(self.config, op)['properties']))
        assess = self.ci.proposal_schema(self.config, 'assess')
        self.assertTrue({'status', 'reason', 'body', 'assessment'} <= set(assess['required']))
        self.assertIn('summary', self.ci.proposal_schema(self.config, 'fix')['required'])
        for op in ('review', 'triage', 'assess'):
            self.assertNotIn('summary', self.ci.proposal_schema(self.config, op)['properties'])
        for op in ('review', 'triage', 'fix'):
            self.assertNotIn('assessment', self.ci.proposal_schema(self.config, op)['required'])
        with tempfile.TemporaryDirectory() as tmp:
            self.ci.write_prompt({'request': self.request('assess'), 'snapshot': snapshot(), 'config': self.config}, tmp)
            self.assertIn('body', json.loads((Path(tmp) / 'schema.json').read_text())['required'])

    def test_schema_enums_have_unique_items(self):
        def walk(node):
            if isinstance(node, dict):
                if 'enum' in node: self.assertEqual(len(node['enum']), len(set(map(json.dumps, node['enum']))), node['enum'])
                for value in node.values(): walk(value)
            elif isinstance(node, list):
                for value in node: walk(value)
        walk(self.ci.proposal_schema(self.config))

    def test_schema_requires_assessment_keys(self):
        schema = self.ci.proposal_schema(self.config)['properties']['assessment']
        self.assertFalse(schema['additionalProperties'])
        self.assertEqual(sorted(ASSESSMENT), sorted(schema['required']))
        self.assertEqual(sorted(ASSESSMENT), sorted(schema['properties']))
        import assessment as module
        for field, limit in module.LIMITS.items():
            self.assertEqual(limit, schema['properties'][field]['maxLength'], field)
        self.assertEqual(module.ALTERNATIVE_LIMIT, schema['properties']['alternatives']['items']['maxLength'])
        self.assertEqual(sorted(self.config['labels']), schema['properties']['recommendation']['enum'])
        self.assertNotIn('enum', self.ci.PROPOSAL_SCHEMA['properties']['assessment']['properties']['recommendation'])

    def test_completed_status_keeps_model_reason_out(self):
        self.api.evidence['item'].pop('head')
        ctx = self.worker.prepare(self.request('assess'))
        result = self.worker.finish(ctx, assess_proposal(reason='Long internal reasoning'))
        status = [c['body'] for c in self.api.evidence['comments'] if c['body'].startswith('### cc-review CI')][0]
        self.assertNotIn('Long internal reasoning', status.split('<!-- cc-review:ci:v1')[0])
        self.assertIn('Assessment posted, labeled `cc-review:pursue`', status)
        self.assertIn('Long internal reasoning', result['reason'])

    def test_automatic_request_for_on_demand_operation_is_withheld(self):
        self.api.evidence['item'].pop('head')
        self.config['operations']['assess'] = 'on-demand'
        ctx = self.worker.prepare(self.request('assess'))
        self.assertIn('terminal', ctx)
        self.assertEqual('needs_attention', ctx['terminal']['state'])
        self.assertEqual([], self.posted_comments())

    def test_assessment_fields_dash_repaired(self):
        self.api.evidence['item'].pop('head')
        ctx = self.worker.prepare(self.request('assess'))
        result = self.worker.finish(ctx, assess_proposal(body='Clear need — and a good fit.', reason='Assessed.',
                                                         why='Slow — and unclear.'))
        self.assertEqual('completed', result['state'])
        posted = self.posted_comments()
        self.assertEqual(1, len(posted))
        self.assertTrue(posted[0].startswith('Clear need, and a good fit.'))
        self.assertNotIn('—', posted[0])
        self.assertIn('2 dashes replaced', result['reason'])

    def test_fix_preserves_executable_mode_and_updates_ref_without_force(self):
        request = self.request('fix', source='comment', comment_id=90, fingerprint='a'*40)
        old_call = self.api.call
        def call(method, path, payload=None):
            self.api.calls.append((method, path, payload))
            if '/git/commits/' in path: return {'tree': {'sha': 'tree0'}}
            if path.endswith('/git/trees/tree0?recursive=1'):
                return {'tree': [{'path': 'bin/tool', 'mode': '100755', 'type': 'blob'}], 'truncated': False}
            if '/contents/' in path: return {'type': 'file'}
            if method == 'POST' and path.endswith('/git/trees'): return {'sha': 'tree1'}
            if method == 'POST' and path.endswith('/git/commits'): return {'sha': 'commit1'}
            if method == 'GET' and '/pulls/' in path: return self.api.evidence['item']
            return {}
        self.api.call = call
        self.worker.push_fix(request, snapshot(), {'files': [{'path': 'bin/tool', 'content': 'fixed'}]})
        trees = [p for m, u, p in self.api.calls if m == 'POST' and u.endswith('/git/trees')]
        self.assertEqual('100755', trees[0]['tree'][0]['mode'])
        updates = [(u, p) for m, u, p in self.api.calls if m == 'PATCH']
        self.assertEqual([('repos/acme/widget/git/refs/heads/feature', {'sha': 'commit1', 'force': False})], updates)

    def test_failed_refresh_reuses_status_surface(self):
        ctx = self.worker.prepare(self.request())
        def unavailable(*args, **kwargs): raise self.ci.CIError('GitHub unavailable; retry.')
        self.api.snapshot = unavailable
        result = self.worker.finish(ctx, None)
        self.assertEqual('needs_attention', result['state'])
        self.assertEqual(1, len(self.api.evidence['comments']))

    def test_comment_request_requires_real_unchanged_comment(self):
        req = self.request(source='comment', comment_id=90)
        ctx = self.worker.prepare(req)
        self.assertEqual('needs_attention', ctx['terminal']['state'])
        self.assertFalse(any(m == 'POST' and u.endswith('/reviews') for m, u, _ in self.api.calls))

    def test_partial_retry_recovers_published_review_marker(self):
        ctx = self.worker.prepare(self.request())
        marker = self.ci.result_marker(ctx['request'])
        old_call = self.api.call
        def call(method, path, payload=None):
            if method == 'GET' and path.endswith('/reviews'):
                return [{'body': marker, 'user': {'login': 'github-actions[bot]'}, 'commit_id': 'a'*40}]
            return old_call(method, path, payload)
        self.api.call = call
        result = self.worker.finish(ctx, {'status': 'completed', 'reason': '', 'body': 'Reviewed'})
        self.assertEqual('completed', result['state'])
        self.assertFalse(any(m == 'POST' and u.endswith('/reviews') for m, u, _ in self.api.calls))


FAKE_REVIEW_GH = r'''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
method = args[args.index('--method') + 1]
endpoint = args[args.index('--method') + 2]
payload = json.load(sys.stdin) if '--input' in args else None
if method != 'POST' or not endpoint.endswith('/reviews'):
    print('Unexpected endpoint: ' + endpoint, file=sys.stderr); sys.exit(1)
root = Path(os.environ['CI_TEST_GH_DIR'])
counter = root / 'review-posts'
n = (int(counter.read_text()) if counter.exists() else 0) + 1
counter.write_text(str(n))
if n == 1:
    if (root / 'plain-fail').exists():
        # A real gh failure (auth, network, rate limit) writes to stderr and
        # leaves stdout without a JSON body: details must come back None.
        sys.stderr.write('gh: Authentication failed\n')
        sys.exit(1)
    errors_file = root / 'first-errors.json'
    errors = json.loads(errors_file.read_text()) if errors_file.exists() else [
        {'resource': 'PullRequestReview', 'field': 'comments.0.line', 'code': 'invalid'}]
    body = json.dumps({'message': 'Validation Failed', 'status': '422', 'errors': errors})
    sys.stdout.write('HTTP/1.1 422 Unprocessable Entity\r\nX-RateLimit-Remaining: 4999\r\n\r\n' + body + '\n')
    sys.exit(1)
body = json.dumps({'id': 9, 'user': {'login': 'github-actions[bot]'},
                   'body': (payload or {}).get('body', '')})
sys.stdout.write('HTTP/1.1 201 Created\r\nX-RateLimit-Remaining: 4999\r\n\r\n' + body + '\n')
'''


class ProductionReviewPostTests(unittest.TestCase):
    """The real gh --include output parsing that feeds anchor_rejection (FR-008).

    FakeGitHub replaces the API wholesale, so the production subprocess path
    (gh api --include, headers stripped from stdout, 422 details parsed into
    CIError.details) is otherwise never executed. Subclasses unittest.TestCase
    and calls PolicyTests.setUp directly so the inherited tests are not re-run.
    """
    request = PolicyTests.request

    def setUp(self):
        PolicyTests.setUp(self)

    def tearDown(self):
        PolicyTests.tearDown(self)

    def fake_gh_env(self, first_errors=None, preseed_posts=None, plain_fail=False):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        gh = Path(tmp.name) / 'gh'
        gh.write_text(FAKE_REVIEW_GH)
        gh.chmod(0o755)
        saved = {key: os.environ.get(key) for key in ('PATH', 'CI_TEST_GH_DIR')}
        os.environ['PATH'] = str(Path(tmp.name)) + os.pathsep + os.environ['PATH']
        os.environ['CI_TEST_GH_DIR'] = tmp.name
        def restore():
            for key, value in saved.items():
                if value is None: os.environ.pop(key, None)
                else: os.environ[key] = value
        self.addCleanup(restore)
        if first_errors is not None:
            (Path(tmp.name) / 'first-errors.json').write_text(json.dumps(first_errors))
        if preseed_posts is not None:
            (Path(tmp.name) / 'review-posts').write_text(str(preseed_posts))
        if plain_fail:
            (Path(tmp.name) / 'plain-fail').write_text('')

    def run_inline_review(self):
        real = self.ci.GitHub()
        api = FakeGitHub(snapshot())

        def call(method, path, payload=None):
            if method == 'POST' and path.endswith('/reviews'):
                api.calls.append((method, path, payload))
                return real.call(method, path, payload)
            return FakeGitHub.call(api, method, path, payload)
        api.call = call
        api.evidence['files'] = [
            {'filename': 'src/app.py', 'status': 'modified',
             'patch': '@@ -1,2 +1,2 @@\n-old\n+new\n context'}]
        worker = self.ci.Coordinator(api, 'acme/widget', self.config, '1',
                                     'https://github.com/acme/widget/actions/runs/1')
        context = worker.prepare(self.request())
        proposal = {'status': 'completed', 'reason': '', 'body': 'Reviewed', 'findings': [
            {'severity': 'Important', 'body': 'The rejected anchor.', 'path': 'src/app.py', 'line': 1},
            {'severity': 'Minor', 'body': 'The valid anchor.', 'path': 'src/app.py', 'line': 1},
        ]}
        result = worker.finish(context, proposal)
        posts = [p for m, u, p in api.calls if m == 'POST' and u.endswith('/reviews')]
        return result, posts

    def test_review_post_422_details_reach_the_fallback_submission(self):
        self.fake_gh_env()
        result, posts = self.run_inline_review()
        self.assertEqual('completed', result['state'])
        self.assertEqual(2, len(posts))
        self.assertEqual(['The valid anchor.'], [c['body'].split('.** ', 1)[1] for c in posts[1]['comments']])
        self.assertIn('The rejected anchor.', posts[1]['body'])
        self.assertIn('GitHub rejected the inline anchor', posts[1]['body'])

    def test_path_anchor_rejection_from_real_gh_output_moves_the_finding(self):
        self.fake_gh_env(first_errors=[{'resource': 'PullRequestReview',
                                        'field': 'comments.0.path', 'code': 'invalid'}])
        result, posts = self.run_inline_review()
        self.assertEqual('completed', result['state'])
        self.assertEqual(2, len(posts))
        self.assertEqual(['The valid anchor.'], [c['body'].split('.** ', 1)[1] for c in posts[1]['comments']])
        self.assertIn('The rejected anchor.', posts[1]['body'])

    def test_review_post_success_response_parses_after_headers(self):
        self.fake_gh_env(preseed_posts=1)  # the first and only POST gets the 201 response
        value = self.ci.GitHub().call('POST', 'repos/acme/widget/pulls/7/reviews',
                                      {'event': 'COMMENT', 'body': 'Reviewed'})
        self.assertEqual(9, value['id'])  # headers stripped, JSON body parsed
        result, posts = self.run_inline_review()
        self.assertEqual('completed', result['state'])
        self.assertEqual(1, len(posts))
        self.assertEqual(2, len(posts[0]['comments']))

    def test_review_post_failure_without_json_body_stays_generic(self):
        self.fake_gh_env(plain_fail=True)  # gh writes to stderr only; no JSON on stdout
        result, posts = self.run_inline_review()
        self.assertEqual('needs_attention', result['state'])
        self.assertEqual(1, len(posts))
        self.assertIn('GitHub API request failed', result['reason'])
        self.assertNotIn('GitHub rejected the inline anchor', posts[0]['body'])


class SweepTests(unittest.TestCase):
    def setUp(self): PolicyTests.setUp(self)
    def test_sweep_bounded_and_skips_active_and_complete(self):
        api = FakeGitHub(snapshot())
        old_call = api.call
        def call(method, path, payload=None):
            if path.startswith('repos/acme/widget/issues?'):
                return [{'number': 7}, {'number': 8}, {'number': 9}]
            return old_call(method, path, payload)
        api.call = call
        def collect(repo, number, limit):
            s = snapshot(); s['item']['number'] = number
            if number == 7:
                entry = {'state': 'running', 'updated_at': 9999999999, 'fingerprint': 'old'}
                s['comments'] = [{'id': 1, 'user': {'login': 'github-actions[bot]'}, 'body': self.ci.status_body({'review': entry})}]
            return s
        api.snapshot = collect
        self.config['limits']['sweep'] = 1
        requests = self.ci.select_requests(api, 'acme/widget', 'schedule', {}, self.config)
        self.assertEqual([8, 8], [r['number'] for r in requests])
        self.assertEqual(['triage', 'review'], [r['operation'] for r in requests])


    def test_sweep_selects_only_automatic_operations(self):
        api = FakeGitHub(snapshot())
        old_call = api.call
        api.call = lambda method, path, payload=None: [{'number': 8}, {'number': 9}] if path.startswith('repos/acme/widget/issues?') else old_call(method, path, payload)
        def collect(repo, number, limit):
            s = snapshot(); s['item']['number'] = number
            if number == 9: s['item'].pop('head')
            return s
        api.snapshot = collect
        self.config['operations'].update(assess='on-demand', review='on-demand', triage='auto')
        requests = self.ci.select_requests(api, 'acme/widget', 'schedule', {}, self.config)
        self.assertEqual([(8, 'triage')], [(r['number'], r['operation']) for r in requests])

class SetupTests(unittest.TestCase):
    def setUp(self): PolicyTests.setUp(self)
    def test_setup_update_disable_preserve_user_files_and_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.ci.install(root, 'a'*40)
            config = root / '.cc-review/ci.yml'
            value = json.loads(config.read_text()); value['model'] = 'opus'
            config.write_text(json.dumps(value))
            unrelated = root / '.github/workflows/build.yml'; unrelated.write_text('custom')
            caller = root / '.github/workflows/cc-review.yml'
            caller.write_text(caller.read_text() + '# custom caller option\n')
            self.ci.install(root, 'b'*40, update=True)
            self.assertIn('# custom caller option', caller.read_text())
            self.assertEqual('opus', self.ci.load_config(config)['model'])
            self.assertIn('b'*40, (root / '.github/workflows/cc-review.yml').read_text())
            triggers = ('  issue_comment:\n    types: [created]\n  pull_request_review_comment:\n    types: [created]\n'
                        '  pull_request_review:\n    types: [submitted]\n')
            self.assertEqual(1, caller.read_text().count(triggers))
            # Callers from before thread commands and bot reviews gain the triggers once on update.
            caller.write_text(caller.read_text().replace('  pull_request_review_comment:\n    types: [created]\n', '')
                              .replace('  pull_request_review:\n    types: [submitted]\n', ''))
            self.ci.install(root, 'b'*40, update=True)
            self.ci.install(root, 'b'*40, update=True)
            self.assertEqual(1, caller.read_text().count(triggers))
            # A caller from before the rename moves to the new reusable workflow name on update.
            caller.write_text(caller.read_text().replace('cc-review-reusable.yml@', 'cc-review.yml@'))
            self.ci.install(root, 'c'*40, update=True)
            self.assertIn('/.github/workflows/cc-review-reusable.yml@' + 'c'*40, caller.read_text())
            self.assertNotIn('workflows/cc-review.yml@', caller.read_text())
            self.ci.disable(root, remove=False)
            self.assertFalse(self.ci.load_config(config)['enabled'])
            self.assertEqual('custom', unrelated.read_text())
            self.ci.disable(root, remove=True)
            self.assertFalse(config.exists()); self.assertTrue(unrelated.exists())
    def test_doctor_reports_missing_credentials_labels_and_plugin_version(self):
        import base64
        with tempfile.TemporaryDirectory() as tmp:
            self.ci.install(tmp, 'a'*40)
            class API:
                def pages(self, path, key=None): return []
                def call(self, method, path, payload=None):
                    if '/contents/review/.claude-plugin/plugin.json' in path:
                        return {'content': base64.b64encode(b'{"version":"1.5.0"}').decode()}
                    if '/runs?' in path: return {'workflow_runs': []}
                    if '/issues?' in path: return []
                    return {}
            result = self.ci.inspect_installation(tmp, 'acme/widget', API())
            self.assertEqual('1.5.0', result['plugin_version'])
            self.assertTrue(any('ANTHROPIC_API_KEY' in x for x in result['issues']))
            self.assertEqual(4, sum('triage label' in x for x in result['issues']))
            self.assertFalse(any(w in x for x in result['issues'] for w in ('OAUTH', 'Vertex', 'Bedrock', 'FEDERATION')))

    def test_setup_rejects_mutable_refs_and_unmanaged_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for ref in ('main', 'v1', 'bad' + 'a'*40):
                with self.assertRaises(self.ci.CIError): self.ci.install(root, ref)
            path = root / '.github/workflows/cc-review.yml'; path.parent.mkdir(parents=True); path.write_text('mine')
            with self.assertRaises(self.ci.CIError): self.ci.install(root, 'a'*40)
            self.assertEqual('mine', path.read_text())


class SnapshotTests(unittest.TestCase):
    def setUp(self): PolicyTests.setUp(self)
    def test_pr_snapshot_only_excludes_its_exact_own_run_and_includes_fix_files(self):
        ci = self.ci
        class API(ci.GitHub):
            def call(self, method, path, payload=None):
                if path.endswith('/issues/7'): return {'pull_request': {}}
                if path.endswith('/pulls/7'): return snapshot()['item']
                if '/comments?' in path: return []
                if '/check-runs?' in path:
                    return {'check_runs': [
                        {'status': 'in_progress', 'conclusion': None, 'details_url': 'https://github.com/acme/widget/actions/runs/123/job/1'},
                        {'status': 'in_progress', 'conclusion': None, 'details_url': 'https://github.com/acme/widget/actions/runs/1234/job/2'}]}
                if path.endswith('/status'): return {'statuses': []}
                if '/files?' in path: return [{'filename': 'src/app.py', 'status': 'modified', 'patch': '+fixed', 'changes': 1}]
                if '/contents/' in path: return {'encoding': 'base64', 'content': 'b2xk'}
                if path == 'graphql': return {'data': {'repository': {'pullRequest': {'reviewThreads': {'pageInfo': {'hasNextPage': False}, 'nodes': []}}}}}
                raise AssertionError(path)
        before = os.environ.get('GITHUB_RUN_ID')
        os.environ['GITHUB_RUN_ID'] = '123'
        try: result = API().snapshot('acme/widget', 7, 100000, operation='fix')
        finally:
            if before is None: os.environ.pop('GITHUB_RUN_ID', None)
            else: os.environ['GITHUB_RUN_ID'] = before
        self.assertEqual(['https://github.com/acme/widget/actions/runs/1234/job/2'], [c['details_url'] for c in result['checks']])
        self.assertNotIn('file_contents', result)  # fix files are fetched only once the scope is known
        self.assertEqual(({'src/app.py': 'old'}, True), API().file_contents('acme/widget', 'a'*40, ['src/app.py'], 100000))
        self.assertEqual(({}, False), API().file_contents('acme/widget', 'a'*40, ['src/app.py'], 2))
        self.assertFalse(ci.checks_ok(result))

    def test_pr_snapshot_excludes_cc_review_checks_from_any_run(self):
        ci = self.ci
        runs = 'https://github.com/acme/widget/actions/runs/'
        class API(ci.GitHub):
            def call(self, method, path, payload=None):
                if path.endswith('/issues/7'): return {'pull_request': {}}
                if path.endswith('/pulls/7'): return snapshot()['item']
                if '/comments?' in path: return []
                if '/check-runs?' in path:
                    return {'check_runs': [
                        {'name': 'cc-review / item', 'status': 'completed', 'conclusion': 'failure', 'details_url': runs + '999/job/1'},
                        {'name': 'cc-review / select', 'status': 'completed', 'conclusion': 'success', 'details_url': runs + '999/job/2'},
                        {'name': 'test (ubuntu-latest)', 'status': 'completed', 'conclusion': 'success', 'details_url': runs + '555/job/3'},
                        {'status': 'completed', 'conclusion': 'success', 'details_url': runs + '556/job/4'}]}
                if path.endswith('/status'): return {'statuses': []}
                if '/files?' in path: return [{'filename': 'src/app.py', 'status': 'modified', 'patch': '+fixed', 'changes': 1}]
                if path == 'graphql': return {'data': {'repository': {'pullRequest': {'reviewThreads': {'pageInfo': {'hasNextPage': False}, 'nodes': []}}}}}
                raise AssertionError(path)
        before = os.environ.get('GITHUB_RUN_ID')
        os.environ['GITHUB_RUN_ID'] = '123'
        try: result = API().snapshot('acme/widget', 7, 100000, operation='review')
        finally:
            if before is None: os.environ.pop('GITHUB_RUN_ID', None)
            else: os.environ['GITHUB_RUN_ID'] = before
        # An earlier run's red cc-review job must not withhold a later attempt on the same head.
        self.assertEqual(['test (ubuntu-latest)', None], [c.get('name') for c in result['checks']])
        self.assertTrue(ci.checks_ok(result))


class CLITests(unittest.TestCase):
    def test_real_prepare_finish_issue_roundtrip_and_missing_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); state = root / 'state.json'
            state.write_text(json.dumps({'comments': [], 'labels': []}))
            gh = root / 'gh'
            gh.write_text(FAKE_GH)
            gh.chmod(0o755)
            env = {**os.environ, 'PATH': str(root) + os.pathsep + os.environ['PATH'],
                'CI_TEST_STATE': str(state), 'GITHUB_REPOSITORY': 'acme/widget', 'GITHUB_ACTIONS': 'true',
                'GITHUB_RUN_ID': '123', 'GITHUB_STEP_SUMMARY': str(root / 'summary'),
                'GITHUB_OUTPUT': str(root / 'outputs')}
            request = json.dumps({'number': 7, 'operation': 'assess', 'source': 'event', 'actor': '', 'permission': 'none'})
            cmd = [sys.executable, '-B', str(SCRIPT), 'prepare', '--config', str(ROOT / 'review/config/ci.yml'), '--request', request, '--work-dir', str(root / 'work')]
            proc = subprocess.run(cmd, env=env, text=True, capture_output=True)
            self.assertEqual(0, proc.returncode, proc.stderr)
            self.assertIn('run_model=true', (root / 'outputs').read_text())
            result = root / 'result.json'
            result.write_text(json.dumps(assess_proposal(body='Thank you. This need fits.')))
            proc = subprocess.run([sys.executable, '-B', str(SCRIPT), 'finish', '--config', str(ROOT / 'review/config/ci.yml'), '--work-dir', str(root / 'work'), '--result', str(result)], env=env, text=True, capture_output=True)
            self.assertEqual(0, proc.returncode, proc.stderr)
            value = json.loads(state.read_text())
            self.assertEqual(['cc-review:pursue'], value['labels'])
            self.assertEqual(2, len(value['comments']))
            self.assertIn('Assessment posted', value['comments'][0]['body'])
            # Force a new conversation state, then omit the model result.
            value['comments'].append({'id': 900, 'body': 'More evidence', 'user': {'login': 'human'}})
            state.write_text(json.dumps(value))
            self.assertEqual(0, subprocess.run(cmd, env=env, capture_output=True).returncode)
            proc = subprocess.run([sys.executable, '-B', str(SCRIPT), 'finish', '--config', str(ROOT / 'review/config/ci.yml'), '--work-dir', str(root / 'work')], env=env, text=True, capture_output=True)
            self.assertEqual(1, proc.returncode, proc.stderr)
            self.assertIn('Needs attention:', json.loads(state.read_text())['comments'][0]['body'])
            self.assertIn('needs attention', (root / 'summary').read_text())


class LocalRunTests(unittest.TestCase):
    """Local runs (no GITHUB_ACTIONS): reply plus label only, state in the local record (FR-008 to FR-013)."""

    def setUp(self):
        spec = importlib.util.spec_from_file_location('cc_ci', SCRIPT)
        self.ci = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.ci)
        self.config = self.ci.load_config(ROOT / 'review/config/ci.yml')
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.state = self.base / 'state.json'
        self.state.write_text(json.dumps({'comments': [], 'labels': []}))
        gh = self.base / 'gh'
        gh.write_text(FAKE_GH)
        gh.chmod(0o755)
        self.state_home = self.base / 'state-home'
        self.saved = {key: os.environ.get(key) for key in
                      ('GITHUB_ACTIONS', 'GITHUB_STEP_SUMMARY', 'XDG_STATE_HOME', 'PATH', 'CI_TEST_STATE',
                       'CI_TEST_PERMISSION', 'HOME')}
        os.environ.update(PATH=str(self.base) + os.pathsep + os.environ['PATH'],
                          CI_TEST_STATE=str(self.state), XDG_STATE_HOME=str(self.state_home),
                          HOME=str(self.base / 'home'))
        (self.base / 'home').mkdir()
        os.environ.pop('GITHUB_ACTIONS', None)
        os.environ.pop('GITHUB_STEP_SUMMARY', None)
        os.environ.pop('CI_TEST_PERMISSION', None)

        def restore():
            for key, value in self.saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        self.addCleanup(restore)

    def request(self, **kw):
        return {'number': 7, 'operation': 'assess', 'source': 'dispatch', 'actor': '',
                'permission': 'none', 'repository': 'acme/widget', **kw}

    def worker(self, mode='marker-free', run_kind='local-unattended'):
        return self.ci.Coordinator(self.ci.GitHub(), 'acme/widget', self.config, 'local',
                                   'https://github.com/acme/widget/actions/runs/local', mode=mode,
                                   run_kind=run_kind)

    def disclosed(self, text='Thank you. This need fits.'):
        """The stored form of a posted local unattended assessment: text plus the disclosure line."""
        return text + '\n\n' + self.ci.posting_mode.DISCLOSURE_LINE + '\n'

    def recorded(self):
        return self.ci.local_record.open_record('github.com', 'acme/widget', 'github-actions[bot]')

    def stored(self):
        return json.loads(self.state.read_text())

    def test_local_run_posts_reply_and_label_only(self):
        worker = self.worker()
        context = worker.prepare(self.request())
        self.assertNotIn('terminal', context)
        result = worker.finish(context, assess_proposal(body='Thank you. This need fits.'))
        self.assertEqual('completed', result['state'])
        stored = self.stored()
        self.assertEqual(['cc-review:pursue'], stored['labels'])
        self.assertEqual(1, len(stored['comments']))
        self.assertEqual(self.disclosed(), stored['comments'][0]['body'])
        record = self.recorded()
        self.assertIsNotNone(record.posted('issue/7', 'issue-comment', self.disclosed()))
        entry = record.assessment(7)
        self.assertEqual(context['request']['fingerprint'], entry['fingerprint'])
        self.assertEqual('pursue', entry['recommendation'])
        self.assertEqual('marker-free', entry['mode'])

    def test_second_prepare_with_same_fingerprint_skips(self):
        worker = self.worker()
        context = worker.prepare(self.request())
        worker.finish(context, assess_proposal(body='Thank you. This need fits.'))
        self.assertIsNone(self.worker().prepare(self.request()))

    def test_open_attempt_without_match_skips_without_prompting(self):
        worker = self.worker()
        context = worker.prepare(self.request())
        self.recorded().begin('issue/7', 'issue-comment', self.disclosed(),
                              command='unattended-issue', run_id='local', mode='marker-free')
        result = worker.finish(context, assess_proposal(body='Thank you. This need fits.'))
        self.assertEqual('skipped', result['state'])
        self.assertIn('an earlier attempt may already have posted', result['reason'])
        self.assertEqual([], self.stored()['comments'])

    def test_matching_comment_settles_the_attempt_without_a_second_post(self):
        worker = self.worker()
        context = worker.prepare(self.request())
        from datetime import datetime, timezone
        attempt = self.recorded().begin('issue/7', 'issue-comment', self.disclosed(),
                                        command='unattended-issue', run_id='local', mode='marker-free')
        value = self.stored()
        value['comments'].append({'id': 42, 'body': self.disclosed(),
                                  'user': {'login': 'github-actions[bot]'},
                                  'created_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})
        self.state.write_text(json.dumps(value))
        result = worker.finish(context, assess_proposal(body='Thank you. This need fits.'))
        self.assertEqual('completed', result['state'])
        self.assertEqual(1, len(self.stored()['comments']))
        post = self.recorded().posted('issue/7', 'issue-comment', self.disclosed())
        self.assertEqual('text-match', post['settled_by'])

    def test_unreadable_record_is_reported_and_the_run_continues(self):
        path = (self.state_home / 'cc-review/records/github.com/acme/widget/github-actions[bot].json')
        path.parent.mkdir(parents=True)
        path.write_text('{broken')
        worker = self.worker()
        context = worker.prepare(self.request())
        result = worker.finish(context, assess_proposal(body='Thank you. This need fits.'))
        self.assertEqual('completed', result['state'])
        self.assertIn('unreadable', str(result.get('record_warning')))
        self.assertEqual(1, len(self.stored()['comments']))

    def test_marker_mode_still_posts_no_status_comment_and_no_result_line(self):
        worker = self.worker(mode='markers')
        context = worker.prepare(self.request())
        result = worker.finish(context, assess_proposal(body='Thank you. This need fits.'))
        self.assertEqual('completed', result['state'])
        stored = self.stored()
        self.assertEqual(1, len(stored['comments']))
        self.assertNotIn('### cc-review CI', stored['comments'][0]['body'])
        self.assertNotIn('cc-review:ci-result', stored['comments'][0]['body'])
        self.assertEqual(['cc-review:pursue'], stored['labels'])

    def test_without_the_run_kind_local_assess_refuses(self):
        # Spec 019 FR-012: the disclosure must never depend on the model remembering
        # the flag; a local finish without the run kind posts nothing.
        worker = self.worker(run_kind='')
        context = worker.prepare(self.request())
        result = worker.finish(context, assess_proposal(body='Thank you. This need fits.'))
        self.assertEqual('needs_attention', result['state'])
        self.assertIn('--run-kind local-unattended', result['reason'])
        self.assertEqual([], self.stored()['comments'])
        self.assertEqual([], self.stored()['labels'])

    def test_the_kill_switch_refuses_local_assess(self):
        # Spec 019 FR-015: the posting script gates itself, so a skipped prompt step
        # can never post.
        (self.base / 'home' / '.cc-review').mkdir(parents=True)
        (self.base / 'home' / '.cc-review' / 'config.yml').write_text(
            'automation:\n  repositories:\n    acme/widget:\n      unattended: never\n')
        worker = self.worker()
        context = worker.prepare(self.request())
        result = worker.finish(context, assess_proposal(body='Thank you. This need fits.'))
        self.assertEqual('needs_attention', result['state'])
        self.assertIn('unattended posting is disabled for acme/widget', result['reason'])
        self.assertEqual([], self.stored()['comments'])


class CIHeaderTests(unittest.TestCase):
    """Under GITHUB_ACTIONS the mode is fixed to markers and the step summary says so (FR-003)."""

    def setUp(self):
        spec = importlib.util.spec_from_file_location('cc_ci', SCRIPT)
        self.ci = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.ci)

    def run_prepare_finish(self, root, config_path, mode='marker-free'):
        env = {**os.environ, 'PATH': str(root) + os.pathsep + os.environ['PATH'],
               'CI_TEST_STATE': str(root / 'state.json'), 'GITHUB_REPOSITORY': 'acme/widget',
               'GITHUB_ACTIONS': 'true', 'GITHUB_RUN_ID': '123',
               'GITHUB_STEP_SUMMARY': str(root / 'summary'), 'GITHUB_OUTPUT': str(root / 'outputs')}
        request = json.dumps({'number': 7, 'operation': 'assess', 'source': 'event', 'actor': '', 'permission': 'none'})
        cmd = [sys.executable, '-B', str(SCRIPT), 'prepare', '--config', str(config_path),
               '--request', request, '--work-dir', str(root / 'work'), '--mode', mode]
        proc = subprocess.run(cmd, env=env, text=True, capture_output=True)
        self.assertEqual(0, proc.returncode, proc.stderr)
        result = root / 'result.json'
        result.write_text(json.dumps(assess_proposal(body='Thank you. This need fits.')))
        proc = subprocess.run([sys.executable, '-B', str(SCRIPT), 'finish', '--config', str(config_path),
                               '--work-dir', str(root / 'work'), '--result', str(result), '--mode', mode],
                              env=env, text=True, capture_output=True)
        self.assertEqual(0, proc.returncode, proc.stderr)
        return json.loads((root / 'state.json').read_text()), (root / 'summary').read_text()

    def prepare_run(self, config_value=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / 'state.json').write_text(json.dumps({'comments': [], 'labels': []}))
        gh = root / 'gh'
        gh.write_text(FAKE_GH)
        gh.chmod(0o755)
        if config_value is None:
            config_path = ROOT / 'review/config/ci.yml'
        else:
            config_path = root / 'ci.json'
            config_path.write_text(json.dumps(config_value))
        return root, config_path

    def test_the_mode_argument_is_ignored_and_the_summary_states_markers(self):
        root, config_path = self.prepare_run()
        stored, summary_text = self.run_prepare_finish(root, config_path)
        self.assertIn('Posting mode: markers (CI always posts markers).', summary_text)
        bodies = [c['body'] for c in stored['comments']]
        assessment = [b for b in bodies if 'cc-review:ci-result:v1 ' in b][0]
        self.assertIn('<!-- cc-review:assessment -->\n\n<!-- cc-review:ci-result:v1 ', assessment)
        self.assertNotIn('<!-- cc-review:assessment {', assessment)
        self.assertEqual(2, len(bodies))

    def test_a_posting_key_in_ci_config_is_noted_as_ignored(self):
        value = json.loads((ROOT / 'review/config/ci.yml').read_text())
        value['posting'] = {'mode': 'marker-free'}
        root, config_path = self.prepare_run(value)
        stored, summary_text = self.run_prepare_finish(root, config_path)
        self.assertIn('posting settings are ignored in CI.', summary_text)
        bodies = [c['body'] for c in stored['comments']]
        self.assertTrue(any('<!-- cc-review:assessment -->' in b for b in bodies))


FAKE_GH = r'''#!/usr/bin/env python3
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
    if 'viewerPermission' not in (payload or {}).get('query', ''):
        print('Unexpected graphql query: ' + (payload or {}).get('query', ''), file=sys.stderr); sys.exit(1)
    out = {'data': {'repository': {'viewerPermission': os.environ.get('CI_TEST_PERMISSION', 'WRITE')}}}
else:
    print('Unexpected test API endpoint: ' + endpoint, file=sys.stderr); sys.exit(1)
path.write_text(json.dumps(state))
print(json.dumps(out))
'''


if __name__ == '__main__': unittest.main()
