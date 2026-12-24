#!/usr/bin/env python3
"""Tests for the local record store: paths, damage handling, attempts, posts, assessments."""
import fcntl
import hashlib
import importlib.util
import json
import multiprocessing
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'review/core/scripts/local_record.py'
WARNING = 'Local record for rhuss/cc-review is unreadable; continuing without it.'
SURFACES = ('issue-comment', 'pr-comment', 'discussion-comment', 'review', 'thread-reply')
ASSESSMENT = {
    'kind': 'bug', 'use_case': 'Crash on start.', 'why': 'The config is read twice.',
    'concrete_example': True, 'check': {'result': 'confirmed', 'note': 'Read `ci.py:120`.'},
    'severity': 'low', 'severity_reason': 'A workaround exists.', 'alternatives': [],
    'fit': 'Yes.', 'recommendation': 'pursue', 'recommendation_reason': 'Small fix.',
    'limits': 'none', 'summary': 'Confirmed, small fix.',
}


def load():
    spec = importlib.util.spec_from_file_location('local_record', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_attempts(record_file, state_home, worker):
    os.environ['XDG_STATE_HOME'] = state_home
    os.environ['CC_REVIEW_RECORD_FILE'] = record_file
    spec = importlib.util.spec_from_file_location('local_record', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    record = module.open_record('github.com', 'rhuss/cc-review', 'me')
    for index in range(50):
        record.begin('issue/%d' % (worker * 1000 + index + 1), 'issue-comment',
                     'Body %d-%d' % (worker, index), command='issue',
                     run_id='run-%d' % worker, mode='markers')


class LocalRecordTest(unittest.TestCase):
    def setUp(self):
        self.lr = load()
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.state = Path(self._tmp.name) / 'state'
        self.record_file = Path(self._tmp.name) / 'record.json'
        self._saved_env = {name: os.environ.get(name) for name in ('XDG_STATE_HOME', 'CC_REVIEW_RECORD_FILE')}
        os.environ['XDG_STATE_HOME'] = str(self.state)
        os.environ['CC_REVIEW_RECORD_FILE'] = str(self.record_file)

        def restore():
            for name, value in self._saved_env.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value
        self.addCleanup(restore)

    def open(self, repository='rhuss/cc-review', user='me', host='github.com'):
        return self.lr.open_record(host, repository, user)

    def stamp(self, attempt, delta):
        start = datetime.strptime(attempt['started_at'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
        return (start + delta).strftime('%Y-%m-%dT%H:%M:%SZ')

    @staticmethod
    def comment(author, created, body, identifier='C1'):
        return {'id': identifier, 'url': 'https://github.com/rhuss/cc-review/issues/5#issuecomment-' + identifier,
                'author': author, 'createdAt': created, 'body': body}

    def test_path_layout_and_permissions(self):
        os.environ.pop('CC_REVIEW_RECORD_FILE', None)
        record = self.lr.open_record('github.com', 'RHUSS/CC-Review', 'me')
        record.put_assessment(1, ASSESSMENT, label='cc-review:pursue', fingerprint='f1',
                              comment_url=None, command='issue', run_id='run-1', mode='markers')
        expected = self.state / 'cc-review/records/github.com/rhuss/cc-review/me.json'
        self.assertTrue(expected.is_file())
        self.assertEqual(0o600, stat.S_IMODE(expected.stat().st_mode))
        for directory in ('cc-review', 'cc-review/records', 'cc-review/records/github.com',
                          'cc-review/records/github.com/rhuss', 'cc-review/records/github.com/rhuss/cc-review'):
            path = self.state / directory
            self.assertTrue(path.is_dir(), directory)
            self.assertEqual(0o700, stat.S_IMODE(path.stat().st_mode), directory)
        on_disk = json.loads(expected.read_text())
        self.assertEqual(('github.com', 'rhuss/cc-review', 'me'),
                         (on_disk['host'], on_disk['repository'], on_disk['user']))

    def test_repository_names_with_a_leading_dot_are_valid(self):
        for name in ('.github', '_tool'):
            self.assertIsNone(self.open('rhuss/' + name).warning)
        for name in ('.', '..', '', 'a b'):
            with self.assertRaises(self.lr.RecordError):
                self.open('rhuss/' + name)

    def test_missing_file_opens_empty_without_warning(self):
        record = self.open()
        self.assertIsNone(record.warning)
        self.assertEqual([], record.open_attempts())
        self.assertIsNone(record.assessment(5))

    def test_damaged_files_open_empty_with_warning(self):
        valid = json.dumps({'schema_version': 1, 'host': 'github.com', 'repository': 'rhuss/cc-review',
                            'user': 'me', 'attempts': {}, 'posts': {}, 'assessments': {}})
        cases = {
            'invalid JSON': '{oops',
            'wrong schema_version': json.dumps({'schema_version': 2, 'host': 'github.com',
                                                'repository': 'rhuss/cc-review', 'user': 'me',
                                                'attempts': {}, 'posts': {}, 'assessments': {}}),
            'identity mismatch': json.dumps({'schema_version': 1, 'host': 'github.com',
                                             'repository': 'other/repo', 'user': 'me',
                                             'attempts': {}, 'posts': {}, 'assessments': {}}),
            'identity mismatch on user': valid.replace('"user": "me"', '"user": "someone-else"'),
        }
        for name, content in cases.items():
            with self.subTest(name=name):
                self.record_file.write_text(content)
                record = self.open()
                self.assertEqual(WARNING, record.warning)
                self.assertEqual([], record.open_attempts())
                self.assertIsNone(record.assessment(5))
                # The next write moves the damaged file aside instead of overwriting it.
                attempt = record.begin('issue/1', 'issue-comment', 'Hello', command='issue',
                                       run_id='run-1', mode='markers')
                moved = sorted(self.record_file.parent.glob(self.record_file.name + '.damaged-*'))
                self.assertEqual(1, len(moved), name)
                self.assertIn(content, moved[0].read_text(), name)
                reopened = self.open()
                self.assertIsNone(reopened.warning, name)
                self.assertEqual([attempt['attempt_id']], [a['attempt_id'] for a in reopened.open_attempts()], name)

    def test_unknown_top_level_keys_survive_a_rewrite(self):
        data = {'schema_version': 1, 'host': 'github.com', 'repository': 'rhuss/cc-review', 'user': 'me',
                'attempts': {}, 'posts': {}, 'assessments': {}, 'future_section': {'kept': True}}
        self.record_file.write_text(json.dumps(data))
        record = self.open()
        record.begin('issue/2', 'issue-comment', 'Hi', command='issue', run_id='run-1', mode='markers')
        on_disk = json.loads(self.record_file.read_text())
        self.assertEqual({'kept': True}, on_disk['future_section'])

    def test_two_logins_keep_separate_files(self):
        os.environ.pop('CC_REVIEW_RECORD_FILE', None)
        alice = self.lr.open_record('github.com', 'rhuss/cc-review', 'alice')
        alice.put_assessment(1, ASSESSMENT, label='cc-review:pursue', fingerprint='f1',
                             comment_url=None, command='issue', run_id='run-a', mode='markers')
        bob = self.lr.open_record('github.com', 'rhuss/cc-review', 'bob')
        self.assertIsNone(bob.assessment(1))
        bob.begin('issue/3', 'issue-comment', 'Bob writes his own reply', command='issue',
                  run_id='run-b', mode='markers')
        self.assertTrue((self.state / 'cc-review/records/github.com/rhuss/cc-review/alice.json').is_file())
        self.assertTrue((self.state / 'cc-review/records/github.com/rhuss/cc-review/bob.json').is_file())

    def test_begin_writes_a_persisted_attempt(self):
        record = self.open()
        before = datetime.now(timezone.utc)
        attempt = record.begin('issue/5', 'issue-comment', 'Line one', command='issue',
                               run_id='run-1', mode='markers')
        after = datetime.now(timezone.utc)
        self.assertEqual('issue:run-1:issue/5:issue-comment', attempt['attempt_id'])
        self.assertEqual('issue/5', attempt['item'])
        self.assertEqual('issue-comment', attempt['surface'])
        self.assertIsNone(attempt['target'])
        self.assertEqual(hashlib.sha256(b'Line one').hexdigest(), attempt['body_sha256'])
        started = datetime.strptime(attempt['started_at'], '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
        self.assertLessEqual(before - timedelta(seconds=2), started)
        self.assertLessEqual(started, after + timedelta(seconds=2))
        self.assertEqual(('issue', 'run-1', 'markers'), (attempt['command'], attempt['run_id'], attempt['mode']))
        # The attempt is on disk before begin returns.
        reopened = self.open()
        self.assertEqual([attempt], reopened.open_attempts())
        # Normalization: CRLF to LF, leading blank lines and trailing whitespace stripped.
        noisy = record.begin('issue/6', 'issue-comment', '\r\n\r\nHello \t\r\nworld  \n', command='issue',
                             run_id='run-1', mode='markers')
        self.assertEqual(hashlib.sha256(b'Hello \t\nworld').hexdigest(), noisy['body_sha256'])
        self.assertEqual(self.lr.normalize('\r\n\r\nHello \t\r\nworld  \n'), 'Hello \t\nworld')
        # A target names the thread or comment being answered.
        targeted = record.begin('pr/7', 'thread-reply', 'Answer', target='PRRC_1', command='reply',
                                run_id='run-2', mode='marker-free')
        self.assertEqual('reply:run-2:pr/7:thread-reply:PRRC_1', targeted['attempt_id'])
        for bad in ('email', 'issue'):
            with self.assertRaises(ValueError, msg=bad):
                record.begin('issue/8', bad, 'Body', command='issue', run_id='run-1', mode='markers')
        with self.assertRaises(ValueError):
            record.begin('not-an-item', 'issue-comment', 'Body', command='issue', run_id='run-1', mode='markers')

    def test_finish_turns_an_attempt_into_a_post(self):
        record = self.open()
        attempt = record.begin('issue/5', 'issue-comment', 'Line one', command='issue',
                               run_id='run-1', mode='markers')
        post = record.finish(attempt, post_id='IC_1', url='https://github.com/rhuss/cc-review/issues/5#issuecomment-1')
        self.assertEqual('IC_1', post['post_id'])
        self.assertEqual('response', post['settled_by'])
        self.assertEqual('https://github.com/rhuss/cc-review/issues/5#issuecomment-1', post['url'])
        self.assertEqual(attempt['body_sha256'], post['body_sha256'])
        self.assertTrue(post['posted_at'])
        self.assertEqual([], record.open_attempts())
        self.assertEqual(post['post_id'], record.posted('issue/5', 'issue-comment', 'Line one')['post_id'])
        self.assertIsNone(record.posted('issue/5', 'issue-comment', 'Different text'))
        self.assertIsNone(record.posted('issue/7', 'issue-comment', 'Line one'))
        self.assertIsNone(record.posted('issue/5', 'pr-comment', 'Line one'))

    def test_settle_matches_only_own_recent_identical_comments(self):
        record = self.open()

        def fresh(item):
            return record.begin(item, 'issue-comment', 'Exact reply', command='reply',
                                run_id='run-1', mode='marker-free')

        # A comment created after the attempt started settles.
        attempt = fresh('issue/10')
        post = record.settle(attempt, [self.comment('me', self.stamp(attempt, timedelta(seconds=30)), 'Exact reply')])
        self.assertIsNotNone(post)
        self.assertEqual('text-match', post['settled_by'])
        self.assertEqual('C1', post['post_id'])
        self.assertEqual([], record.open_attempts('issue/10'))
        # The clock allowance: a comment 60 seconds before started_at still settles,
        # and the normalized body must match.
        attempt = fresh('issue/11')
        post = record.settle(attempt, [self.comment('me', self.stamp(attempt, timedelta(seconds=-60)),
                                                    'Exact reply\r\n', identifier='C2')])
        self.assertIsNotNone(post)
        self.assertEqual('text-match', post['settled_by'])
        # 121 seconds before started_at is too old.
        attempt = fresh('issue/12')
        self.assertIsNone(record.settle(attempt, [self.comment('me', self.stamp(attempt, timedelta(seconds=-121)),
                                                              'Exact reply')]))
        # An edited body does not settle.
        attempt = fresh('issue/13')
        self.assertIsNone(record.settle(attempt, [self.comment('me', self.stamp(attempt, timedelta()),
                                                               'Exact reply, edited')]))
        # Another author's identical comment does not settle.
        attempt = fresh('issue/14')
        self.assertIsNone(record.settle(attempt, [self.comment('someone-else', self.stamp(attempt, timedelta()),
                                                               'Exact reply')]))
        self.assertEqual(['issue/12', 'issue/13', 'issue/14'],
                         sorted(a['item'] for a in record.open_attempts()))

    def test_settle_by_user_and_retry(self):
        record = self.open()
        counter = [0]

        def fake_now():
            counter[0] += 1
            return datetime(2026, 12, 16, 10, 0, counter[0], tzinfo=timezone.utc)
        self.lr._now = fake_now
        attempt = record.begin('issue/5', 'issue-comment', 'Body', command='reply',
                               run_id='run-1', mode='markers')
        retried = record.retry(attempt)
        self.assertEqual(attempt['attempt_id'], retried['attempt_id'])
        self.assertNotEqual(attempt['started_at'], retried['started_at'])
        self.assertEqual([retried['attempt_id']], [a['attempt_id'] for a in record.open_attempts()])
        post = record.settle_by_user(retried, post_id='IC_9',
                                     url='https://github.com/rhuss/cc-review/issues/5#issuecomment-9')
        self.assertEqual('user', post['settled_by'])
        self.assertEqual('IC_9', post['post_id'])
        self.assertEqual([], record.open_attempts())

    def test_begin_reports_busy_inside_the_lease(self):
        record = self.open()
        real_now = self.lr._now
        self.lr._now = lambda: real_now() - timedelta(seconds=60)
        record.begin('issue/5', 'issue-comment', 'Body', command='reply', run_id='run-a', mode='markers')
        self.lr._now = real_now
        with self.assertRaises(self.lr.RecordBusy):
            record.begin('issue/5', 'issue-comment', 'Body', command='reply', run_id='run-b', mode='markers')
        # A different body, surface or item is a different intended post.
        record.begin('issue/5', 'issue-comment', 'Other body', command='reply', run_id='run-b', mode='markers')
        record.begin('pr/5', 'pr-comment', 'Body', command='reply', run_id='run-b', mode='markers')
        # The lease has expired for the 31 minute old attempt: begin works again.
        self.lr._now = lambda: real_now() - timedelta(seconds=31 * 60)
        record.begin('issue/6', 'issue-comment', 'Old', command='reply', run_id='run-a', mode='markers')
        self.lr._now = real_now
        record.begin('issue/6', 'issue-comment', 'Old', command='reply', run_id='run-c', mode='markers')

    def test_lock_wait_raises_record_busy(self):
        record = self.open()
        os.makedirs(self.record_file.parent, exist_ok=True)
        handle = os.open(str(self.record_file) + '.lock', os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(handle, fcntl.LOCK_EX)
            record.lock_wait = 0.05
            with self.assertRaises(self.lr.RecordBusy):
                record.begin('issue/1', 'issue-comment', 'Body', command='issue', run_id='run-1', mode='markers')
        finally:
            os.close(handle)

    def test_concurrent_processes_keep_every_attempt(self):
        context = multiprocessing.get_context('spawn')
        procs = [context.Process(target=_write_attempts,
                                 args=(str(self.record_file), str(self.state), worker))
                 for worker in (0, 1)]
        for proc in procs:
            proc.start()
        for proc in procs:
            proc.join(120)
            self.assertEqual(0, proc.exitcode)
        record = self.open()
        self.assertEqual(100, len(record.open_attempts()))
        json.loads(self.record_file.read_text())

    def test_abandon_drops_an_attempt_that_never_posted(self):
        record = self.open()
        attempt = record.begin('issue/5', 'issue-comment', 'Body', command='reply',
                               run_id='run-1', mode='markers')
        record.abandon(attempt)
        self.assertEqual([], record.open_attempts())
        self.assertIsNone(record.posted('issue/5', 'issue-comment', 'Body'))
        with self.assertRaises(self.lr.RecordError):
            record.abandon(attempt)

    def test_put_assessment_round_trip(self):
        record = self.open()
        record.put_assessment(5, ASSESSMENT, label='cc-review:pursue', fingerprint='f1',
                              comment_url='https://github.com/rhuss/cc-review/issues/5#issuecomment-1',
                              command='issue', run_id='run-1', mode='markers')
        stored = record.assessment(5)
        self.assertEqual(ASSESSMENT, stored['assessment'])
        self.assertEqual('pursue', stored['recommendation'])
        self.assertEqual('cc-review:pursue', stored['label'])
        self.assertEqual('f1', stored['fingerprint'])
        self.assertEqual('https://github.com/rhuss/cc-review/issues/5#issuecomment-1', stored['comment_url'])
        self.assertEqual(('issue', 'run-1', 'markers'), (stored['command'], stored['run_id'], stored['mode']))
        self.assertTrue(stored['assessed_at'])
        self.assertIsNone(record.assessment(6))
        # An assessment without a posted comment keeps a null URL.
        record.put_assessment(6, ASSESSMENT, label='cc-review:decline', fingerprint='f2',
                              comment_url=None, command='issue', run_id='run-1', mode='marker-free')
        self.assertIsNone(record.assessment(6)['comment_url'])

    def test_show_cli(self):
        record = self.open()
        record.begin('issue/5', 'issue-comment', 'Hello', command='issue', run_id='run-1', mode='markers')
        env = {name: value for name, value in os.environ.items()}
        env['XDG_STATE_HOME'] = str(self.state)
        env['CC_REVIEW_RECORD_FILE'] = str(self.record_file)
        proc = subprocess.run([sys.executable, '-B', str(SCRIPT), 'show',
                               '--repo', 'rhuss/cc-review', '--user', 'me'],
                              capture_output=True, text=True, env=env)
        self.assertEqual(0, proc.returncode, proc.stderr)
        self.assertTrue(proc.stdout.endswith('\n'))
        self.assertEqual(1, proc.stdout.count('\n'))
        data = json.loads(proc.stdout)
        self.assertIsNone(data['warning'])
        self.assertEqual(1, len(data['attempts']))
        # A damaged record is reported in the same line and still exits 0.
        self.record_file.write_text('{broken')
        proc = subprocess.run([sys.executable, '-B', str(SCRIPT), 'show',
                               '--repo', 'rhuss/cc-review', '--user', 'me'],
                              capture_output=True, text=True, env=env)
        self.assertEqual(0, proc.returncode, proc.stderr)
        self.assertEqual(WARNING, json.loads(proc.stdout)['warning'])
        # Validation and usage errors.
        proc = subprocess.run([sys.executable, '-B', str(SCRIPT), 'show',
                               '--repo', 'cc-review', '--user', 'me'],
                              capture_output=True, text=True, env=env)
        self.assertEqual(1, proc.returncode)
        self.assertTrue(proc.stderr.startswith('Error: '), proc.stderr)
        proc = subprocess.run([sys.executable, '-B', str(SCRIPT), 'show', '--user', 'me'],
                              capture_output=True, text=True, env=env)
        self.assertEqual(2, proc.returncode)

    # ------------------------------------------------------------------ reviews (phase 2)

    @staticmethod
    def review(**changes):
        value = dict(review_id='11', run_id='run-1', root_run_id='run-1', parent_run_id=None,
                     base_oid='b' * 40, head_oid='a' * 40, coverage_key='c' * 64, complete=True,
                     submitted_at='2026-12-01T10:00:00Z', mode='marker-free')
        value.update(changes)
        return value

    def test_put_review_round_trip_and_latest(self):
        record = self.open()
        self.assertEqual([], record.reviews(7))
        self.assertIsNone(record.latest_review(7))
        stored = record.put_review(7, self.review())
        self.assertEqual(self.review(), stored)
        record.put_review(7, self.review(review_id='12', run_id='run-2', parent_run_id='run-1',
                                         submitted_at='2026-12-02T10:00:00Z'))
        record.put_review(8, self.review(review_id='13', run_id='run-3', root_run_id='run-3',
                                         submitted_at='2026-12-03T10:00:00Z'))
        again = self.open()
        self.assertEqual('12', again.latest_review(7)['review_id'])
        self.assertEqual(['11', '12'], [r['review_id'] for r in again.reviews('7')])
        self.assertEqual('13', again.latest_review(8)['review_id'])

    def test_latest_review_goes_by_time_not_by_order(self):
        record = self.open()
        record.put_review(7, self.review(review_id='12', run_id='run-2', submitted_at='2026-12-02T10:00:00Z'))
        record.put_review(7, self.review())
        self.assertEqual('12', record.latest_review(7)['review_id'])

    def test_put_review_replaces_the_same_review(self):
        record = self.open()
        record.put_review(7, self.review(complete=False))
        record.put_review(7, self.review(review_id=11))
        self.assertEqual([self.review()], record.reviews(7))

    def test_put_review_validates(self):
        record = self.open()
        for change in (dict(review_id=''), dict(run_id='two words'), dict(head_oid='abc'), dict(base_oid=None),
                       dict(coverage_key='x'), dict(mode='other'), dict(complete='yes'),
                       dict(submitted_at='yesterday'), dict(parent_run_id='')):
            with self.subTest(change=change), self.assertRaises(self.lr.RecordError):
                record.put_review(7, self.review(**change))
        with self.assertRaises(self.lr.RecordError):
            record.put_review(0, self.review())
        # An incomplete review may lack the evidence that a baseline needs.
        record.put_review(7, self.review(complete=False, base_oid=None, coverage_key=None, root_run_id=None))
        self.assertFalse(record.latest_review(7)['complete'])

    def test_a_phase_one_record_without_reviews_stays_readable(self):
        self.record_file.write_text(json.dumps({'schema_version': 1, 'host': 'github.com',
                                                'repository': 'rhuss/cc-review', 'user': 'me',
                                                'attempts': {}, 'posts': {}, 'assessments': {}}))
        record = self.open()
        self.assertIsNone(record.warning)
        self.assertEqual([], record.reviews(7))
        record.put_review(7, self.review())
        self.assertEqual(1, len(self.open().reviews(7)))

    def test_a_malformed_review_entry_is_ignored(self):
        self.open().put_review(7, self.review())
        data = json.loads(self.record_file.read_text())
        data['reviews']['7'] += ['junk', dict(self.review(), head_oid=5)]
        data['reviews']['8'] = 'junk'
        self.record_file.write_text(json.dumps(data))
        record = self.open()
        self.assertEqual(['11'], [r['review_id'] for r in record.reviews(7)])
        self.assertEqual([], record.reviews(8))

    def test_the_same_text_on_two_targets_is_not_busy(self):
        record = self.open()
        for target in ('100', '200'):
            record.begin('pr/7', 'thread-reply', 'Fixed.', target=target, command='triage',
                         run_id='run-1', mode='marker-free')
        self.assertEqual(2, len(record.open_attempts('pr/7', 'thread-reply')))
        with self.assertRaises(self.lr.RecordBusy):
            record.begin('pr/7', 'thread-reply', 'Fixed.', target='100', command='triage',
                         run_id='run-2', mode='marker-free')

    # ------------------------------------------------------------------ CLI (phase 2)

    def cli(self, *args, code=0):
        proc = subprocess.run([sys.executable, '-B', str(SCRIPT), args[0], '--repo', 'rhuss/cc-review',
                               '--user', 'me'] + [str(a) for a in args[1:]],
                              capture_output=True, text=True, env=dict(os.environ))
        self.assertEqual(code, proc.returncode, proc.stdout + proc.stderr)
        if code:
            return proc.stderr
        self.assertEqual(1, proc.stdout.count('\n'))
        return json.loads(proc.stdout)

    def body(self, text):
        path = Path(self._tmp.name) / 'body.md'
        path.write_text(text)
        return path

    def comments(self, *rows):
        path = Path(self._tmp.name) / 'comments.json'
        path.write_text(json.dumps(list(rows)))
        return path

    def claim_args(self, body='Review text', run='run-1', *more):
        return ('claim', '--item', 'pr/7', '--surface', 'review', '--target', 'a' * 40, '--body-file',
                self.body(body), '--command', 'review', '--run-id', run, '--mode', 'marker-free') + more

    def node(self, body, delta=0, author='me', number=501, oid='a' * 40):
        """A review as fetch_reviews returns it."""
        moment = datetime.now(timezone.utc) + timedelta(seconds=delta)
        return {'databaseId': number, 'body': body, 'author': {'login': author}, 'commit': {'oid': oid},
                'submittedAt': moment.strftime('%Y-%m-%dT%H:%M:%SZ')}

    def test_cli_begin_finish_and_open_attempts(self):
        attempt = self.cli('begin', '--item', 'pr/7', '--surface', 'review', '--body-file', self.body('Text'),
                           '--command', 'review', '--run-id', 'run-1', '--mode', 'markers')
        self.assertEqual('pr/7', attempt['item'])
        listed = self.cli('open-attempts', '--item', 'pr/7', '--surface', 'review')
        self.assertEqual([attempt['attempt_id']], [a['attempt_id'] for a in listed['attempts']])
        self.assertEqual([], self.cli('open-attempts', '--item', 'pr/8')['attempts'])
        self.cli('begin', '--item', 'pr/7', '--surface', 'review', '--body-file', self.body('Text'),
                 '--command', 'review', '--run-id', 'run-2', '--mode', 'markers', code=4)
        post = self.cli('finish', '--attempt-id', attempt['attempt_id'], '--post-id', '55', '--url', 'https://x/55',
                        '--posted-at', '2026-12-01T10:00:00Z')
        self.assertEqual(('55', '2026-12-01T10:00:00Z', 'response'),
                         (post['post_id'], post['posted_at'], post['settled_by']))
        self.assertIn('Error: ', self.cli('finish', '--attempt-id', attempt['attempt_id'], '--post-id', '55',
                                          '--url', 'https://x/55', code=1))

    def test_cli_settle_and_abandon(self):
        attempt = self.cli('begin', '--item', 'pr/7', '--surface', 'pr-comment', '--body-file', self.body('Text'),
                           '--command', 'review', '--run-id', 'run-1', '--mode', 'markers')
        self.assertIsNone(self.cli('settle', '--attempt-id', attempt['attempt_id'], '--comments-file',
                                   self.comments())['post'])
        node = self.comment('me', self.stamp(attempt, timedelta(seconds=5)), 'Text', '77')
        self.assertEqual('77', self.cli('settle', '--attempt-id', attempt['attempt_id'], '--comments-file',
                                        self.comments(node))['post']['post_id'])
        self.assertIn('not open', self.cli('abandon', '--attempt-id', attempt['attempt_id'], code=1))
        attempt = self.cli('begin', '--item', 'pr/7', '--surface', 'pr-comment', '--body-file', self.body('Other'),
                           '--command', 'review', '--run-id', 'run-1', '--mode', 'markers')
        self.cli('abandon', '--attempt-id', attempt['attempt_id'])
        self.assertEqual([], self.cli('open-attempts')['attempts'])

    def test_cli_reviews(self):
        path = Path(self._tmp.name) / 'review.json'
        path.write_text(json.dumps(self.review()))
        self.cli('put-review', '--pr', '7', '--review-file', path)
        self.assertEqual(self.review(), self.cli('latest-review', '--pr', '7')['review'])
        self.assertIsNone(self.cli('latest-review', '--pr', '8')['review'])
        path.write_text('{}')
        self.cli('put-review', '--pr', '7', '--review-file', path, code=1)

    def test_cli_usage_and_damage(self):
        self.cli('begin', '--item', 'pr/7', code=2)
        self.cli('nothing', code=2)
        self.record_file.write_text('{broken')
        self.assertEqual(WARNING, self.cli('open-attempts')['warning'])
        attempt = self.cli('begin', '--item', 'pr/7', '--surface', 'review', '--body-file', self.body('Text'),
                           '--command', 'review', '--run-id', 'run-1', '--mode', 'markers')
        self.assertEqual(WARNING, attempt['warning'])

    def test_claim_opens_an_attempt_and_finds_the_post_again(self):
        claimed = self.cli(*self.claim_args('Review text', 'run-1', '--comments-file', self.comments()))
        self.assertEqual('claimed', claimed['result'])
        self.cli('finish', '--attempt-id', claimed['attempt_id'], '--post-id', '501', '--url', 'https://x/501')
        # The same run is done, also with another text; another run with the same text on the same head too.
        for args in (self.claim_args(), self.claim_args('Edited text'), self.claim_args('Review text', 'run-2')):
            found = self.cli(*args)
            self.assertEqual(('posted', '501'), (found['result'], found['post_id']))
        other_head = list(self.claim_args('Review text', 'run-3'))
        other_head[other_head.index('a' * 40)] = 'd' * 40
        self.assertEqual('claimed', self.cli(*other_head)['result'])

    def test_claim_settles_a_timed_out_attempt_by_its_text(self):
        self.cli(*self.claim_args())
        found = self.cli(*self.claim_args('Edited since', 'run-1', '--comments-file',
                                          self.comments(self.node('Someone', author='you'), self.node('Review text'))))
        self.assertEqual(('posted', '501'), (found['result'], found['post_id']))

    def test_claim_does_not_settle_with_a_review_of_another_commit(self):
        self.cli(*self.claim_args())
        found = self.cli(*self.claim_args('Review text', 'run-1', '--comments-file',
                                          self.comments(self.node('Review text', oid='e' * 40))))
        self.assertEqual('unsettled', found['result'])

    def test_claim_reports_an_unsettled_attempt_and_takes_the_answer(self):
        first = self.cli(*self.claim_args())
        unsettled = self.cli(*self.claim_args('Review text', 'run-1', '--comments-file', self.comments()))
        self.assertEqual(('unsettled', first['attempt_id']), (unsettled['result'], unsettled['attempt_id']))
        self.assertTrue(unsettled['started_at'])
        # The check alone changes nothing.
        free = self.cli(*self.claim_args('Review text', 'run-1', '--comments-file', self.comments(),
                                         '--earlier-attempt', 'retry', '--check'))
        self.assertEqual('free', free['result'])
        self.assertEqual(1, len(self.cli('open-attempts')['attempts']))
        # Post it now: one new attempt, also when the text was edited in between.
        retried = self.cli(*self.claim_args('Edited', 'run-1', '--comments-file', self.comments(),
                                            '--earlier-attempt', 'retry'))
        self.assertEqual('claimed', retried['result'])
        self.assertEqual(1, len(self.cli('open-attempts')['attempts']))
        # It is already there.
        confirmed = self.cli(*self.claim_args('Edited', 'run-1', '--comments-file', self.comments(),
                                              '--earlier-attempt', 'posted'))
        self.assertEqual('confirmed', confirmed['result'])
        self.assertEqual([], self.cli('open-attempts')['attempts'])
        self.assertEqual('confirmed', self.cli(*self.claim_args('Edited'))['result'])

    def test_claim_of_another_run_is_busy_inside_the_lease_and_unsettled_after_it(self):
        self.cli(*self.claim_args())
        self.cli(*self.claim_args('Review text', 'run-2', '--comments-file', self.comments()), code=4)
        self.cli(*self.claim_args('Review text', 'run-2', '--comments-file', self.comments(),
                                  '--earlier-attempt', 'retry'), code=4)
        data = json.loads(self.record_file.read_text())
        for attempt in data['attempts'].values():
            attempt['started_at'] = '2026-12-01T10:00:00Z'
        self.record_file.write_text(json.dumps(data))
        found = self.cli(*self.claim_args('Review text', 'run-2', '--comments-file', self.comments()))
        self.assertEqual('unsettled', found['result'])

    def covers(self, run='run-1', oid='a' * 40):
        path = Path(self._tmp.name) / 'covers.json'
        path.write_text(json.dumps(dict(run_id=run, root_run_id=run, parent_run_id=None, base_oid='b' * 40, head_oid=oid,
                                        coverage_key='c' * 64, complete=True, mode='marker-free')))
        return path

    def age_attempts(self):
        data = json.loads(self.record_file.read_text())
        for attempt in data['attempts'].values():
            attempt['started_at'] = '2026-12-01T10:00:00Z'
        self.record_file.write_text(json.dumps(data))

    def test_a_late_review_is_recorded_at_its_own_commit(self):
        self.cli(*self.claim_args('Review text', 'run-1', '--review-file', self.covers()))
        # The run goes on at another commit: the earlier review is not this one.
        moved = list(self.claim_args('New text', 'run-1', '--comments-file', self.comments(self.node('Review text')),
                                     '--review-file', self.covers(oid='d' * 40)))
        moved[moved.index('a' * 40)] = 'd' * 40
        self.assertEqual('claimed', self.cli(*moved)['result'])
        record = self.lr.open_record('github.com', 'rhuss/cc-review', 'me')
        reviews = self.lr.comment_rows([self.node('Review text')])
        self.assertEqual(['a' * 40], [r['head_oid'] for r in record.reviews(7, reviews)])
        self.assertEqual([], record.reviews(7))
        record.settle_reviews(7, reviews)
        self.assertEqual([('501', 'a' * 40, True)],
                         [(r['review_id'], r['head_oid'], r['complete']) for r in record.reviews(7)])
        self.assertEqual(['d' * 40], [a['target'] for a in record.open_attempts()])

    def test_every_open_review_attempt_at_the_commit_is_settled_first(self):
        self.cli(*self.claim_args('Review text', 'run-1', '--review-file', self.covers()))
        self.age_attempts()
        found = self.cli(*self.claim_args('Other words', 'run-2', '--comments-file', self.comments()))
        self.assertEqual(('unsettled', 'run-1'), (found['result'], found['run_id']))
        found = self.cli(*self.claim_args('Other words', 'run-2', '--comments-file',
                                          self.comments(self.node('Review text'))))
        self.assertEqual(('posted', '501'), (found['result'], found['post_id']))
        kept = self.cli('latest-review', '--pr', '7')['review']
        self.assertEqual(('run-1', '501', True), (kept['run_id'], kept['review_id'], kept['complete']))

    def test_the_review_line_is_not_part_of_the_text(self):
        line = '\n\n<!-- cc-review:run-id:{} incomplete -->'
        first = self.cli(*self.claim_args('Text' + line.format('run-1')))
        self.cli('finish', '--attempt-id', first['attempt_id'], '--post-id', '501', '--url', 'https://x/501')
        self.assertEqual('posted', self.cli(*self.claim_args('Text' + line.format('run-2'), 'run-2'))['result'])

    def reply_args(self, text, run, *more):
        return ('claim', '--item', 'pr/7', '--surface', 'thread-reply', '--target', '101', '--body-file', self.body(text),
                '--command', 'triage', '--run-id', run, '--mode', 'marker-free') + more

    def test_an_open_reply_blocks_other_words_of_another_run(self):
        self.cli(*self.reply_args('Fixed.', 'run-1'))
        self.assertIn('less than 30 minutes', self.cli(*self.reply_args('It is fixed now.', 'run-2'), code=4))
        self.assertIn('less than 30 minutes', self.cli('answer-thread', '--pr', '7', '--root', '101', '--answer', 'retry', code=4))
        self.age_attempts()
        self.assertEqual('unsettled', self.cli(*self.reply_args('It is fixed now.', 'run-2'))['result'])
        self.cli('answer-thread', '--pr', '7', '--root', '101', '--answer', 'retry')
        self.assertEqual('claimed', self.cli(*self.reply_args('It is fixed now.', 'run-2'))['result'])

    def test_a_reply_to_the_same_activity_is_done(self):
        first = self.cli(*self.reply_args('Fixed.', 'run-1', '--activity', 'k1'))
        self.cli('finish', '--attempt-id', first['attempt_id'], '--post-id', '501', '--url', 'https://x/501')
        self.assertEqual('501', self.cli(*self.reply_args('Other words', 'run-2', '--activity', 'k1'))['post_id'])
        self.assertEqual('free', self.cli(*self.reply_args('Other words', 'run-2', '--activity', 'k2', '--check'))['result'])

    def test_the_same_text_answers_a_newer_comment_again(self):
        first = self.cli(*self.reply_args('Confirmed.', 'run-1'))
        self.cli('finish', '--attempt-id', first['attempt_id'], '--post-id', '501', '--url', 'https://x/501')
        own = self.node('Confirmed.')
        seen = self.comments(own)
        self.assertEqual('posted', self.cli(*self.reply_args('Confirmed.', 'run-2', '--comments-file', seen))['result'])
        seen = self.comments(own, self.node('And now?', author='alice', number=502))
        self.assertEqual('posted', self.cli(*self.reply_args('Confirmed.', 'run-1', '--comments-file', seen))['result'])
        self.assertEqual('claimed', self.cli(*self.reply_args('Confirmed.', 'run-2', '--comments-file', seen))['result'])

    def test_a_recorded_comment_settles_no_other_attempt(self):
        def args(target, *more):
            return ('claim', '--item', 'pr/7', '--surface', 'pr-comment', '--target', target, '--body-file',
                    self.body('Still open.'), '--command', 'review', '--run-id', 'run-1', '--mode', 'marker-free') + more
        self.cli(*args('B'))
        first = self.cli(*args('A'))
        self.cli('finish', '--attempt-id', first['attempt_id'], '--post-id', '1001', '--url', 'https://x/1001')
        seen = self.comments(dict(self.node('Still open.', number=1001)))
        self.assertEqual('unsettled', self.cli(*args('B', '--comments-file', seen))['result'])
        self.assertEqual('1001', self.cli(*args('A', '--comments-file', seen))['post_id'])
        self.assertIn('already recorded', self.cli('finish', '--attempt-id', 'review:run-1:pr/7:pr-comment:B',
                                                   '--post-id', '1001', '--url', 'x', code=1))

    def test_claim_check_opens_nothing(self):
        self.assertEqual('free', self.cli(*self.claim_args('Review text', 'run-1', '--check'))['result'])
        self.assertEqual([], self.cli('open-attempts')['attempts'])

    # ------------------------------------------------------------ threads and summaries

    def test_thread_state_keeps_replies_and_resolution(self):
        record = self.open()
        self.assertEqual({}, record.thread_state(7))
        record.put_thread(7, 101, handled_at='2026-12-24T08:00:00Z', action='accepted', reply_ids=[900], resolved=False)
        record.put_thread(7, 101, handled_at='2026-12-24T09:00:00Z', action='rejected', reply_ids=[901], resolved=True)
        record.put_thread(8, 101, handled_at='2026-12-24T09:00:00Z', action='skipped', reply_ids=[], resolved=False)
        self.assertEqual({'101': {'handled_at': '2026-12-24T09:00:00Z', 'action': 'rejected',
                                  'reply_ids': ['900', '901'], 'resolved': True}}, self.open().thread_state(7))
        for bad in (dict(handled_at='yesterday'), dict(action=''), dict(reply_ids=['x y']), dict(resolved='yes')):
            value = dict(dict(handled_at='2026-12-24T09:00:00Z', action='accepted', reply_ids=[], resolved=False), **bad)
            with self.assertRaises(self.lr.RecordError):
                record.put_thread(7, 102, **value)
        with self.assertRaises(self.lr.RecordError):
            record.put_thread(7, 'node-id', handled_at=None, action='accepted', reply_ids=[], resolved=False)

    def test_a_triage_reply_counts_before_its_thread_entry_exists(self):
        # Interrupted between closing the attempt and recording the thread
        record = self.open()
        for command, root in (('triage', '101'), ('review', '102')):
            attempt = record.begin('pr/7', 'thread-reply', 'Fixed.', target=root, command=command, run_id='r', mode='markers')
            record.finish(attempt, post_id=int(root) + 800, url='u', posted_at='2026-12-24T08:00:00Z')
        self.assertEqual({'101': {'handled_at': '2026-12-24T08:00:00Z', 'action': 'replied',
                                  'reply_ids': ['901'], 'resolved': False}}, record.thread_state(7))

    def test_own_thread_replies_with_their_text(self):
        record = self.open()
        attempt = record.begin('pr/7', 'thread-reply', 'Fixed.', target='101', command='review', run_id='r', mode='markers')
        record.finish(attempt, post_id=901, url='u')
        record.put_thread(7, 101, handled_at=None, action='accepted', reply_ids=[900], resolved=False)
        replies = record.thread_replies(7, 101)
        self.assertEqual({'900', '901'}, set(replies))
        self.assertIsNone(replies['900'])
        self.assertTrue(self.lr.same_body('Fixed.\r\n', replies['901']))
        self.assertFalse(self.lr.same_body('Not fixed.', replies['901']))

    def test_summary_is_kept_per_pull_request(self):
        record = self.open()
        self.assertIsNone(record.summary(7))
        record.put_summary(7, summary_key='a' * 64, comment_id=55, posted_at='2026-12-24T08:00:00Z')
        self.assertEqual({'summary_key': 'a' * 64, 'comment_id': '55', 'posted_at': '2026-12-24T08:00:00Z'},
                         self.open().summary(7))
        self.assertIsNone(record.summary(8))
        with self.assertRaises(self.lr.RecordError):
            record.put_summary(7, summary_key='short', comment_id=55, posted_at=None)

    def test_checkout_triage_state_is_imported_once(self):
        old = Path(self._tmp.name) / '.triage-state.json'
        old.write_text(json.dumps({'7': {'lastRun': 'x', 'comments': {
            '101': {'handledAt': '2026-12-01T08:00:00Z', 'action': 'accepted', 'ourReplyId': '900'},
            '102': {'handledAt': '2026-12-01T08:00:00Z', 'action': 'skipped', 'ourReplyId': 'none'},
            '103': {'handledAt': 'broken', 'action': 'accepted', 'ourReplyId': '1'}}}}))
        record = self.open()
        record.put_thread(7, 101, handled_at='2026-12-02T08:00:00Z', action='rejected', reply_ids=[901], resolved=True)
        self.assertTrue(record.import_triage_state(old))
        state = record.thread_state(7)
        self.assertEqual({'101', '102'}, set(state))
        self.assertEqual('rejected', state['101']['action'])
        self.assertEqual([], state['102']['reply_ids'])
        old.write_text(json.dumps({'7': {'comments': {
            '109': {'handledAt': '2026-12-01T08:00:00Z', 'action': 'accepted', 'ourReplyId': '9'}}}}))
        self.assertFalse(self.open().import_triage_state(old))
        self.assertNotIn('109', self.open().thread_state(7))
        self.assertFalse(record.import_triage_state(Path(self._tmp.name) / 'missing.json'))

    def test_a_damaged_checkout_triage_state_is_named(self):
        old = Path(self._tmp.name) / '.triage-state.json'
        old.write_text('{')
        with self.assertRaises(self.lr.RecordError):
            self.open().import_triage_state(old)

    def test_cli_threads_and_summaries(self):
        self.cli('put-thread', '--pr', '7', '--root', '101', '--action', 'accepted', '--reply-id', '900')
        self.cli('put-thread', '--pr', '7', '--root', '101', '--resolved')
        entry = self.cli('thread-state', '--pr', '7')['threads']['101']
        self.assertEqual(('accepted', ['900'], True), (entry['action'], entry['reply_ids'], entry['resolved']))
        self.cli('put-thread', '--pr', '7', '--root', '102', '--resolved', code=1)
        self.cli('put-summary', '--pr', '7', '--summary-key', 'b' * 64, '--comment-id', '12')
        self.assertEqual('12', self.cli('summary', '--pr', '7')['summary']['comment_id'])

    def test_constants(self):
        self.assertEqual(120, self.lr.CLOCK_ALLOWANCE)
        self.assertEqual(SURFACES, self.lr.SURFACES)

    def test_module_has_no_literal_dashes(self):
        self.assertFalse(any(ch in SCRIPT.read_text() for ch in ('–', '—')))


if __name__ == '__main__':
    unittest.main()
