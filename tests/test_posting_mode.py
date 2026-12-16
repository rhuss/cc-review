#!/usr/bin/env python3
"""Tests for the posting mode resolver: settings, flags, headers, warnings and CLI."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'review/core/scripts/posting_mode.py'
COMMANDS = ('review', 'triage', 'bulk', 'issue', 'issue-bulk', 'unattended-issue', 'reply')
REVIEW_STILL_POSTS = ['cc-review:run-id', 'cc-review-scope:v1', 'cc-review-incomplete:v1',
                      'cc-review-continuation:v1', 'cc-review-triage', 'cc-review-activity:v1']
TRIAGE_STILL_POSTS = ['cc-review-triage', 'cc-review-triage:deferred', 'cc-review-activity:v1',
                      'cc-review-triage-summary:v1']


def load():
    spec = importlib.util.spec_from_file_location('posting_mode', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PostingModeTest(unittest.TestCase):
    def setUp(self):
        self.pm = load()
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = Path(self._tmp.name) / 'home'
        (self.home / '.cc-review').mkdir(parents=True)
        self._saved_cwd = os.getcwd()
        os.chdir(self._tmp.name)
        self.addCleanup(os.chdir, self._saved_cwd)
        self._saved_env = {name: os.environ.get(name) for name in ('HOME', 'GITHUB_ACTIONS')}
        os.environ['HOME'] = str(self.home)
        os.environ.pop('GITHUB_ACTIONS', None)

        def restore():
            for name, value in self._saved_env.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value
        self.addCleanup(restore)

    def write_user_config(self, text):
        path = self.home / '.cc-review' / 'config.yml'
        path.write_text(text)
        return path

    def cli_env(self, home=None, extra=None, path=None):
        env = {name: value for name, value in os.environ.items() if name != 'GITHUB_ACTIONS'}
        env['HOME'] = str(home or self.home)
        env.pop('GITHUB_ACTIONS', None)
        if path is not None:
            env['PATH'] = path
        env.update(extra or {})
        return env

    def resolve_cli(self, args, home=None, cwd=None, env=None):
        return subprocess.run([sys.executable, '-B', str(SCRIPT)] + args,
                              capture_output=True, text=True,
                              env=env or self.cli_env(home), cwd=cwd)

    def test_default_is_marker_free_for_every_command(self):
        for command in COMMANDS:
            result = self.pm.resolve('rhuss/cc-review', command)
            self.assertEqual('marker-free', result['mode'], command)
            self.assertEqual('default', result['source'], command)
            self.assertEqual([], result['warnings'], command)
        result = self.pm.resolve('rhuss/cc-review', 'issue')
        self.assertEqual('Posting mode: marker-free (default).', result['header'])
        self.assertEqual([], result['still_posts'])

    def test_global_mode(self):
        self.write_user_config('posting:\n  mode: markers\n')
        result = self.pm.resolve('rhuss/cc-review', 'issue')
        self.assertEqual(('markers', 'global'), (result['mode'], result['source']))
        self.assertEqual('Posting mode: markers (posting.mode in ~/.cc-review/config.yml).', result['header'])

    def test_repository_override_matches_case_insensitively(self):
        self.write_user_config('posting:\n  mode: marker-free\n  repositories:\n    RHUSS/CC-Review: markers\n')
        result = self.pm.resolve('rhuss/cc-review', 'issue')
        self.assertEqual(('markers', 'repository'), (result['mode'], result['source']))
        self.assertEqual('Posting mode: markers (setting for rhuss/cc-review in ~/.cc-review/config.yml).',
                         result['header'])

    def test_repository_key_with_dots_matches(self):
        self.write_user_config('posting:\n  repositories:\n    socketio/socket.io: markers\n')
        result = self.pm.resolve('socketio/socket.io', 'issue')
        self.assertEqual(('markers', 'repository'), (result['mode'], result['source']))

    def test_flag_beats_repository_beats_global(self):
        self.write_user_config('posting:\n  mode: markers\n  repositories:\n    rhuss/cc-review: marker-free\n')
        flagged = self.pm.resolve('rhuss/cc-review', 'issue', flag='markers')
        self.assertEqual(('markers', 'flag'), (flagged['mode'], flagged['source']))
        self.assertEqual('Posting mode: markers (--markers for this run).', flagged['header'])
        free = self.pm.resolve('rhuss/cc-review', 'issue', flag='marker-free')
        self.assertEqual('Posting mode: marker-free (--no-markers for this run).', free['header'])
        result = self.pm.resolve('rhuss/cc-review', 'issue')
        self.assertEqual(('marker-free', 'repository'), (result['mode'], result['source']))
        other = self.pm.resolve('ai-openshell/openshell', 'issue')
        self.assertEqual(('markers', 'global'), (other['mode'], other['source']))

    def test_cli_both_flags_is_a_usage_error(self):
        proc = self.resolve_cli(['resolve', '--repo', 'rhuss/cc-review', '--command', 'issue',
                                 '--markers', '--no-markers'])
        self.assertEqual(2, proc.returncode)
        self.assertEqual('', proc.stdout)
        self.assertEqual('Error: use either --markers or --no-markers, not both.\n', proc.stderr)

    def test_unknown_values_exit_2_with_contract_messages(self):
        cases = [
            ('posting:\n  mode: off\n',
             "Error: posting mode must be marker-free or markers (found 'off' in posting.mode"
             " of ~/.cc-review/config.yml).\n"),
            ('posting:\n  mode: yes\n',
             "Error: posting mode must be marker-free or markers (found 'yes' in posting.mode"
             " of ~/.cc-review/config.yml).\n"),
            ('posting:\n  mode: true\n',
             "Error: posting mode must be marker-free or markers (found 'true' in posting.mode"
             " of ~/.cc-review/config.yml).\n"),
            ('posting:\n  repositories:\n    rhuss/cc-review: off\n',
             "Error: posting mode must be marker-free or markers (found 'off' in posting.repositories"
             '["rhuss/cc-review"] of ~/.cc-review/config.yml).\n'),
            ('posting:\n  repositories:\n    cc-review: markers\n',
             "Error: posting.repositories key 'cc-review' is not owner/name"
             " (in ~/.cc-review/config.yml).\n"),
        ]
        for text, message in cases:
            with self.subTest(message=message):
                self.write_user_config(text)
                proc = self.resolve_cli(['resolve', '--repo', 'rhuss/cc-review', '--command', 'issue'])
                self.assertEqual(2, proc.returncode)
                self.assertEqual('', proc.stdout)
                self.assertEqual(message, proc.stderr)

    def test_unknown_value_in_a_repository_for_another_target_stops_the_run(self):
        self.write_user_config('posting:\n  repositories:\n    other/repo: off\n')
        proc = self.resolve_cli(['resolve', '--repo', 'rhuss/cc-review', '--command', 'issue'])
        self.assertEqual(2, proc.returncode)
        self.assertEqual('', proc.stdout)
        self.assertIn('(found \'off\' in posting.repositories["other/repo"]', proc.stderr)

    def test_empty_and_unset_values_resolve_as_default(self):
        for text in ('', 'posting:\n', 'posting:\n  repositories:\n'):
            with self.subTest(text=text):
                self.write_user_config(text)
                result = self.pm.resolve('rhuss/cc-review', 'issue')
                self.assertEqual(('marker-free', 'default'), (result['mode'], result['source']))

    def test_project_config_posting_is_ignored_with_a_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / 'repo'
            (repo / '.cc-review').mkdir(parents=True)
            (repo / '.cc-review' / 'config.yml').write_text('posting:\n  mode: markers\n')
            subprocess.run(['git', 'init', '-q', str(repo)], check=True)
            self.write_user_config('posting:\n  mode: marker-free\n')
            proc = self.resolve_cli(['resolve', '--repo', 'rhuss/cc-review', '--command', 'issue'], cwd=repo)
            self.assertEqual(0, proc.returncode, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertEqual(('marker-free', 'global'), (data['mode'], data['source']))
            # git reports the physical toplevel, which resolves symlinks like /var on macOS.
            expected = ('Warning: posting settings in ' + str(repo.resolve() / '.cc-review' / 'config.yml')
                        + ' are ignored; set them in ~/.cc-review/config.yml.')
            self.assertEqual([expected], data['warnings'])
            # A project config without a posting key stays silent.
            (repo / '.cc-review' / 'config.yml').write_text('reviewers: []\n')
            proc = self.resolve_cli(['resolve', '--repo', 'rhuss/cc-review', '--command', 'issue'], cwd=repo)
            self.assertEqual(0, proc.returncode, proc.stderr)
            self.assertEqual([], json.loads(proc.stdout)['warnings'])

    def test_config_file_posting_is_ignored_with_a_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            other = Path(tmp) / 'profile.yml'
            other.write_text('posting:\n  mode: markers\n')
            proc = self.resolve_cli(['resolve', '--repo', 'rhuss/cc-review', '--command', 'issue',
                                     '--config', str(other)])
            self.assertEqual(0, proc.returncode, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertEqual(('marker-free', 'default'), (data['mode'], data['source']))
            expected = ('Warning: posting settings in ' + str(other)
                        + ' are ignored; set them in ~/.cc-review/config.yml.')
            self.assertEqual([expected], data['warnings'])
            missing = Path(tmp) / 'missing.yml'
            proc = self.resolve_cli(['resolve', '--repo', 'rhuss/cc-review', '--command', 'issue',
                                     '--config', str(missing)])
            self.assertEqual(0, proc.returncode, proc.stderr)
            self.assertEqual([], json.loads(proc.stdout)['warnings'])

    def test_ci_forces_markers_regardless_of_settings_and_flags(self):
        self.write_user_config('posting:\n  mode: marker-free\n')
        proc = self.resolve_cli(['resolve', '--repo', 'rhuss/cc-review', '--command', 'issue', '--no-markers'],
                                env=self.cli_env(extra={'GITHUB_ACTIONS': 'true'}))
        self.assertEqual(0, proc.returncode, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(('markers', 'ci'), (data['mode'], data['source']))
        self.assertEqual('Posting mode: markers (CI always posts markers).', data['header'])
        self.assertEqual([], data['still_posts'])
        os.environ['GITHUB_ACTIONS'] = 'true'
        result = self.pm.resolve('rhuss/cc-review', 'issue', flag='marker-free')
        self.assertEqual(('markers', 'ci'), (result['mode'], result['source']))

    def test_still_posts_and_header_continuation(self):
        self.write_user_config('')
        review = self.pm.resolve('rhuss/cc-review', 'review')
        self.assertEqual(REVIEW_STILL_POSTS, review['still_posts'])
        self.assertEqual('Posting mode: marker-free (default). This command still posts these markers: '
                         + ', '.join(REVIEW_STILL_POSTS) + '.', review['header'])
        triage = self.pm.resolve('rhuss/cc-review', 'triage')
        self.assertEqual(TRIAGE_STILL_POSTS, triage['still_posts'])
        bulk = self.pm.resolve('rhuss/cc-review', 'bulk')
        self.assertEqual(REVIEW_STILL_POSTS
                         + ['cc-review-triage:deferred', 'cc-review-triage-summary:v1'],
                         bulk['still_posts'])
        for command in ('issue', 'issue-bulk', 'unattended-issue', 'reply'):
            self.assertEqual([], self.pm.resolve('rhuss/cc-review', command)['still_posts'], command)
        # Marker mode never lists markers it still posts.
        self.write_user_config('posting:\n  mode: markers\n')
        marked = self.pm.resolve('rhuss/cc-review', 'review')
        self.assertEqual([], marked['still_posts'])
        self.assertEqual('Posting mode: markers (posting.mode in ~/.cc-review/config.yml).', marked['header'])

    def test_recorded_header_and_rejections(self):
        result = self.pm.recorded('markers', 'rhuss/cc-review', 'issue-bulk')
        self.assertEqual('recorded', result['source'])
        self.assertEqual('Posting mode: markers (recorded at the start of this run).', result['header'])
        self.assertEqual([], result['still_posts'])
        self.assertEqual([], result['warnings'])
        free = self.pm.recorded('marker-free', 'rhuss/cc-review', 'issue-bulk')
        self.assertEqual('Posting mode: marker-free (recorded at the start of this run).', free['header'])
        for bad_mode in ('off', 'marker'):
            with self.assertRaises(self.pm.PostingModeError) as raised:
                self.pm.recorded(bad_mode, 'rhuss/cc-review', 'issue-bulk')
            self.assertEqual(2, raised.exception.exit_code)
        with self.assertRaises(self.pm.PostingModeError):
            self.pm.recorded('markers', 'rhuss/cc-review', 'inbox')

    def test_recorded_cli(self):
        proc = self.resolve_cli(['recorded', '--mode', 'markers', '--repo', 'rhuss/cc-review',
                                 '--command', 'issue-bulk'])
        self.assertEqual(0, proc.returncode, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(('markers', 'recorded'), (data['mode'], data['source']))
        proc = self.resolve_cli(['recorded', '--mode', 'off', '--repo', 'rhuss/cc-review',
                                 '--command', 'issue-bulk'])
        self.assertEqual(2, proc.returncode)
        self.assertEqual('', proc.stdout)
        self.assertTrue(proc.stderr.startswith('Error: posting mode must be marker-free or markers'), proc.stderr)

    def test_cli_prints_exactly_one_json_line(self):
        proc = self.resolve_cli(['resolve', '--repo', 'ai-openshell/openshell', '--command', 'issue'])
        self.assertEqual(0, proc.returncode, proc.stderr)
        self.assertTrue(proc.stdout.endswith('\n'))
        self.assertEqual(1, proc.stdout.count('\n'))
        data = json.loads(proc.stdout)
        self.assertEqual(['mode', 'source', 'repository', 'command', 'still_posts', 'warnings', 'header'],
                         list(data))
        self.assertEqual('ai-openshell/openshell', data['repository'])
        self.assertEqual('issue', data['command'])

    def test_invalid_user_config_exits_1(self):
        self.write_user_config('{unclosed\n')
        proc = self.resolve_cli(['resolve', '--repo', 'rhuss/cc-review', '--command', 'issue'])
        self.assertEqual(1, proc.returncode)
        self.assertEqual('', proc.stdout)
        self.assertTrue(proc.stderr.startswith('Error: cannot read ~/.cc-review/config.yml: '), proc.stderr)

    def test_yq_missing_exits_1_only_with_a_user_config(self):
        empty_bin = Path(self._tmp.name) / 'bin'
        empty_bin.mkdir()
        self.write_user_config('posting:\n  mode: markers\n')
        proc = self.resolve_cli(['resolve', '--repo', 'rhuss/cc-review', '--command', 'issue'],
                                env=self.cli_env(path=str(empty_bin)))
        self.assertEqual(1, proc.returncode)
        self.assertTrue(proc.stderr.startswith('Error: cannot read ~/.cc-review/config.yml: '), proc.stderr)
        (self.home / '.cc-review' / 'config.yml').unlink()
        proc = self.resolve_cli(['resolve', '--repo', 'rhuss/cc-review', '--command', 'issue'],
                                env=self.cli_env(path=str(empty_bin)))
        self.assertEqual(0, proc.returncode, proc.stderr)
        self.assertEqual('marker-free', json.loads(proc.stdout)['mode'])

    def test_resolver_never_calls_gh(self):
        bin_dir = Path(self._tmp.name) / 'bin'
        bin_dir.mkdir()
        log = bin_dir / 'gh.log'
        stub = bin_dir / 'gh'
        stub.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> ' + str(log) + '\nexit 3\n')
        stub.chmod(0o755)
        self.write_user_config('posting:\n  mode: markers\n')
        proc = self.resolve_cli(['resolve', '--repo', 'rhuss/cc-review', '--command', 'issue'],
                                env=self.cli_env(path=str(bin_dir) + os.pathsep + os.environ['PATH']))
        self.assertEqual(0, proc.returncode, proc.stderr)
        self.assertFalse(log.exists())

    def test_python_api_matches_the_cli(self):
        self.write_user_config('posting:\n  repositories:\n    rhuss/cc-review: markers\n')
        proc = self.resolve_cli(['resolve', '--repo', 'rhuss/cc-review', '--command', 'issue', '--no-markers'])
        self.assertEqual(0, proc.returncode, proc.stderr)
        self.assertEqual(json.loads(proc.stdout), self.pm.resolve('rhuss/cc-review', 'issue', flag='marker-free'))

    def test_python_errors_match_the_cli(self):
        self.write_user_config('posting:\n  mode: off\n')
        proc = self.resolve_cli(['resolve', '--repo', 'rhuss/cc-review', '--command', 'issue'])
        self.assertEqual(2, proc.returncode)
        with self.assertRaises(self.pm.PostingModeError) as raised:
            self.pm.resolve('rhuss/cc-review', 'issue')
        self.assertEqual(proc.returncode, raised.exception.exit_code)
        self.assertEqual(proc.stderr, 'Error: ' + str(raised.exception) + '\n')
        self.write_user_config('posting: [broken\n')
        proc = self.resolve_cli(['resolve', '--repo', 'rhuss/cc-review', '--command', 'issue'])
        self.assertEqual(1, proc.returncode)
        with self.assertRaises(self.pm.PostingModeError) as raised:
            self.pm.resolve('rhuss/cc-review', 'issue')
        self.assertEqual(1, raised.exception.exit_code)

    def test_unknown_command_and_repository_are_rejected(self):
        with self.assertRaises(self.pm.PostingModeError) as raised:
            self.pm.resolve('rhuss/cc-review', 'inbox')
        self.assertEqual(2, raised.exception.exit_code)
        proc = self.resolve_cli(['resolve', '--repo', 'rhuss/cc-review', '--command', 'inbox'])
        self.assertEqual(2, proc.returncode)
        with self.assertRaises(self.pm.PostingModeError):
            self.pm.resolve('cc-review', 'issue')
        with self.assertRaises(self.pm.PostingModeError):
            self.pm.resolve('rhuss/cc-review', 'issue', flag='off')

    def test_module_has_no_literal_dashes(self):
        self.assertFalse(any(ch in SCRIPT.read_text() for ch in ('–', '—')))


if __name__ == '__main__':
    unittest.main()
