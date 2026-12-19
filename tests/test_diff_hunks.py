"""GitHub new-side location and local diff range tests."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import sys
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / 'review/core/scripts'
ROOT = SCRIPTS.parents[2]
sys.path.insert(0, str(SCRIPTS))
import diff_hunks


class HunkTests(unittest.TestCase):
    def test_patch_tracks_context_additions_and_deletions(self):
        hunks = diff_hunks.patch_hunks(
            '@@ -4,3 +4,3 @@\n keep\n-old\n+new\n tail\n'
            '@@ -9 +9 @@\n-before\n+after\n\\ No newline at end of file'
        )
        self.assertEqual([(4, 6), (9, 9)], [(h.start, h.end) for h in hunks])
        self.assertEqual({4: 'keep', 5: 'new', 6: 'tail'}, hunks[0].lines)
        self.assertEqual((4, 6), diff_hunks.changed_range(hunks, 4, 6))
        self.assertIsNone(diff_hunks.changed_range(hunks, 4, 4))
        self.assertEqual((5, 5), diff_hunks.changed_range(hunks, 5, 8))
        self.assertEqual((5, 5), diff_hunks.changed_range(hunks, 4, 7))
        self.assertEqual((9, 9), diff_hunks.changed_range(hunks, 6, 9))

    def test_deleted_or_incomplete_patch_cannot_anchor(self):
        deleted = diff_hunks.patch_hunks('@@ -1,2 +0,0 @@\n-first\n-last')
        self.assertIsNone(diff_hunks.changed_range(deleted, 1, 1))
        self.assertEqual([], diff_hunks.patch_hunks('@@ -1 +1,2 @@\n-old\n+new'))
        self.assertEqual([], diff_hunks.patch_hunks('@@ -1,2 +1 @@\n-old\n+new'))

    def test_local_cli_preserves_ranges_for_renamed_and_deleted_files(self):
        patch = ('diff --git a/old b/new\n--- a/old\n+++ b/new\n'
                 '@@ -2,2 +2,2 @@\n keep\n-before\n+++ b/lookalike\n'
                 '@@ -10 +10 @@\n-old\n+new\n'
                 'diff --git a/deleted b/deleted\n--- a/deleted\n+++ /dev/null\n'
                 '@@ -1 +0,0 @@\n-old\n')
        output = subprocess.check_output(
            [sys.executable, str(SCRIPTS / 'diff_hunks.py')], input=patch, text=True
        )
        self.assertEqual({'new': [{'start': 2, 'end': 3}, {'start': 10, 'end': 10}]},
                         json.loads(output))


    @unittest.skipUnless(shutil.which('zsh'), 'zsh is not available')
    def test_platform_locates_the_parser_when_sourced_in_zsh(self):
        with tempfile.TemporaryDirectory() as cwd:
            output = subprocess.check_output(
                ['zsh', '-f', '-c',
                 """source "$1"; gh() { printf '%s\n' '+++ b/src.rs' '@@ -1 +1 @@' '-before' '+after'; }; _github_parse_diff_hunks 7""",
                 '_', str(SCRIPTS / 'platform.sh')], cwd=cwd, text=True
            )
        self.assertEqual({'src.rs': [{'start': 1, 'end': 1}]}, json.loads(output))

    def test_platform_resolves_its_directory_before_the_caller_changes_it(self):
        with tempfile.TemporaryDirectory() as cwd:
            script = '''
cd "$1"
source review/core/scripts/platform.sh
cd "$2"
gh() { printf '%s\n' '+++ b/src.rs' '@@ -1 +1 @@' '-before' '+after'; }
_github_parse_diff_hunks 7
'''
            output = subprocess.check_output(
                ['bash', '-c', script, '_', str(ROOT), cwd], text=True
            )
        self.assertEqual({'src.rs': [{'start': 1, 'end': 1}]}, json.loads(output))


if __name__ == '__main__':
    unittest.main()
