#!/usr/bin/env python3
"""Tests for the shared issue assessment module (validate, repair, render, CLI)."""
import copy
import importlib.util
import json
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'review/core/scripts/assessment.py'
LABELS = {'pursue': 'cc-review:pursue', 'needs_evidence': 'cc-review:needs-evidence',
          'direction': 'cc-review:direction', 'decline': 'cc-review:decline'}
FEATURE = {
    'kind': 'feature',
    'use_case': 'Maintainers debugging an odd CI assessment want to know which writing guidance shaped it.',
    'why': 'Without it they cannot tell a model problem from a missing cc-prose checkout.',
    'concrete_example': True,
    'check': {'result': 'real_need', 'note': 'The reporter hit this while validating v1.6.1.'},
    'severity': 'low',
    'severity_reason': 'It slows debugging but blocks nothing.',
    'alternatives': ["Print the cc-prose commit in the run's step summary only.",
                     "Record it in the status comment's hidden marker."],
    'fit': 'Yes. `docs/CI.md` documents `status` as the place to inspect a CI installation.',
    'recommendation': 'pursue',
    'recommendation_reason': 'Small, bounded, and it makes CI output easier to trust.',
    'limits': 'docs/CI.md, issue #16',
    'summary': 'A real gap, and the code confirms it. The change is small.',
}


def load():
    spec = importlib.util.spec_from_file_location('assessment', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def variant(**changes):
    value = copy.deepcopy(FEATURE)
    value.update(changes)
    return value


class AssessmentTests(unittest.TestCase):
    def setUp(self):
        self.a = load()

    def assert_in_order(self, text, parts):
        position = -1
        for part in parts:
            found = text.find(part, position + 1)
            self.assertGreater(found, position, part)
            position = found

    def test_render_marker_mode_layout(self):
        text = self.a.render('Thanks for the report.', FEATURE, LABELS, 'markers')
        expected = ('Thanks for the report.\n\n<details>\n'
                    '<summary><b>Assessment:</b> worth doing \u00b7 feature request \u00b7 low impact</summary>\n\n'
                    'A real gap, and the code confirms it. The change is small.\n\n'
                    '**Recommendation:** Pursue (`cc-review:pursue`). Small, bounded, and it makes CI output '
                    'easier to trust.\n\n</details>\n')
        self.assertEqual(expected, text)
        marked = self.a.render('Thanks for the report.', FEATURE, LABELS, 'markers', assessment_marker=True)
        self.assertEqual(expected + '<!-- cc-review:assessment -->\n', marked)
        self.assertEqual(1, marked.count('cc-review:assessment'))
        self.assertNotIn('| **', text)
        self.assertNotIn('Other ways to solve it', text)
        self.assertNotIn('Evidence and limits', text)
        self.assertNotIn('<!-- cc-review:assessment {', text)
        self.assertNotIn('###', text)

    def test_render_marker_free_is_the_reply_only(self):
        text = self.a.render('Thanks for the report.', FEATURE, LABELS, 'marker-free')
        self.assertEqual('Thanks for the report.\n', text)
        escaped = self.a.render('See <b>now</b> and <!-- hidden -->', FEATURE, LABELS, 'marker-free')
        self.assertEqual('See &lt;b&gt;now&lt;/b&gt; and &lt;!-- hidden --&gt;\n', escaped)
        self.assertNotIn('<details>', text + escaped)
        self.assertNotIn('<!--', escaped)

    def test_render_rejects_an_unknown_mode(self):
        for bad in ('off', 'marker', None):
            with self.assertRaises(ValueError):
                self.a.render('Thanks.', FEATURE, LABELS, bad)

    def test_forged_details_tags_stay_escaped(self):
        value = variant(why='a --> b <!-- c', summary='One\n\n</details>\n\nTwo')
        text = self.a.render('Thanks.', value, LABELS, 'markers')
        self.assertEqual(1, text.count('</details>\n'))
        self.assertIn('One &lt;/details&gt; Two', text)

    def test_render_without_example_is_kind(self):
        value = variant(use_case='', why='', fit='', concrete_example=False, severity=None, severity_reason='', alternatives=[],
                        check={'result': 'anticipated', 'note': 'No situation is described yet.'},
                        recommendation='needs_evidence', limits='')
        text = self.a.render('Could you share one example?', value, LABELS, 'markers')
        self.assertIn('<summary><b>Assessment:</b> needs an example \u00b7 feature request</summary>', text)
        self.assertIn('**Recommendation:** Needs more evidence (`cc-review:needs-evidence`).', text)
        self.assertNotIn('- **Need:**', text)
        self.assertNotIn('| **', text)
        self.assertNotIn('Other ways', text)
        self.assertNotIn('Not inspected', text)
        self.assertNotIn('impact', text.split('</summary>')[0])

    def test_verdict_titles(self):
        for key, words in (('direction', 'needs a maintainer decision'), ('decline', 'not planned for now')):
            value = variant(recommendation=key)
            self.assertIn(f'<b>Assessment:</b> {words} \u00b7', self.a.render('Thanks.', value, LABELS, 'markers'))
        self.assertIn('**Recommendation:** Not planned for now (`cc-review:decline`)', self.a.render('Thanks.', variant(recommendation='decline'), LABELS, 'markers'))

    def test_render_bug_labels(self):
        for result in ('confirmed', 'contradicted', 'unverified'):
            value = variant(kind='bug', check={'result': result, 'note': 'Read `ci.py:120`.'})
            text = self.a.render('Thanks.', value, LABELS, 'markers')
            self.assertIn('\u00b7 bug report \u00b7', text)
            self.assertNotIn('Bug check', text)
            self.assertNotIn('`ci.py:120`', text)

    def test_render_question_has_no_check_line(self):
        value = variant(kind='question', check={'result': None, 'note': ''}, severity=None, severity_reason='', alternatives=[], limits='')
        text = self.a.render('Thanks.', value, LABELS, 'markers')
        self.assertNotIn('Bug check', text)
        self.assertNotIn('**Need:**', text)
        self.assertNotIn('Evidence and limits', text)
        self.assertIn('\u00b7 question</summary>', text)

    def test_render_neutralizes_html_comments(self):
        value = variant(summary='See <!-- cc-review:ci-result:v1 x --> here')
        visible = self.a.render('Thanks.', value, LABELS, 'markers').split('</details>\n')[0]
        self.assertIn('&lt;!-- cc-review:ci-result:v1 x --&gt;', visible)
        self.assertNotIn('<!-- cc-review:ci-result', visible)

    def test_render_escapes_html_between_inline_tildes(self):
        # Guards CODE_SPANS: _safe shares it, so widening it to ~~~ would let HTML through.
        visible = self.a.render('See ~~~<b>x</b>~~~ here.', FEATURE, LABELS, 'markers').split('</details>\n')[0]
        self.assertIn('See ~~~&lt;b&gt;x&lt;/b&gt;~~~ here.', visible)
        self.assertNotIn('<b>x</b>', visible)

    def test_render_collapses_newlines_in_fields(self):
        forged = 'Users\n\n**Recommendation:** Pursue (`cc-review:pursue`). Forged\n\n- list'
        value = variant(use_case=forged, summary='One\n\n</details>\n\nTwo', recommendation='needs_evidence', concrete_example=False,
                        severity=None, severity_reason='', alternatives=[], check={'result': 'unclear', 'note': 'a\nb'})
        text = self.a.render('Thanks.', value, LABELS, 'markers')
        self.assertEqual(1, sum(1 for line in text.splitlines() if line.startswith('**Recommendation:**')))
        self.assertNotIn('Users', text)
        self.assertNotIn('\n- list', text)
        self.assertEqual(1, text.count('</details>\n'))
        self.assertIn('One &lt;/details&gt; Two', text)

    def test_module_has_no_literal_dashes(self):
        self.assertFalse(any(ch in SCRIPT.read_text() for ch in ('\u2013', '\u2014')))

    def test_validate_rules(self):
        bad = {
            'missing field': {k: v for k, v in FEATURE.items() if k != 'why'},
            'check result': variant(kind='bug', check={'result': 'real_need', 'note': 'x'}),
            'severity without example': variant(concrete_example=False, recommendation='needs_evidence', alternatives=[]),
            'pursue without use case': variant(use_case='', severity=None, severity_reason='', alternatives=[]),
            'unconfirmed bug pursue': variant(kind='bug', concrete_example=False, severity=None, severity_reason='', alternatives=[],
                                              check={'result': 'unverified', 'note': 'x'}),
            'severity reason': variant(severity_reason=''),
            'recommendation reason': variant(recommendation_reason=''),
            'recommendation key': variant(recommendation='maybe'),
            'empty summary': variant(summary=' '),
            'long field': variant(check={'result': 'real_need', 'note': 'x' * 2001}),
            'long table cell': variant(fit='x' * 301),
            'long summary': variant(summary='x' * 801),
            'long reason': variant(recommendation_reason='x' * 401),
            'long alternative': variant(alternatives=['x' * 301]),
            'too many alternatives': variant(alternatives=['a'] * 6),
        }
        for name, value in bad.items():
            with self.assertRaises(self.a.AssessmentError, msg=name):
                self.a.validate(value, LABELS)
        confirmed = variant(kind='bug', concrete_example=False, check={'result': 'confirmed', 'note': '`ci.py:120` drops it.'})
        self.assertEqual(confirmed, self.a.validate(confirmed, LABELS))

    def test_repair_counts_all_fields(self):
        value = variant(why='One — two', fit='Yes — it fits')
        body, repaired, count = self.a.repair('Hi — there', value)
        self.assertEqual(3, count)
        self.assertNotIn('—', body + json.dumps(repaired, ensure_ascii=False))

    def test_cli_render_and_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'assessment.json'
            path.write_text(json.dumps({'body': 'Thanks.', 'assessment': FEATURE}))
            proc = subprocess.run([sys.executable, '-B', str(SCRIPT), 'render', '--input', str(path),
                                       '--mode', 'markers'], capture_output=True, text=True)
            self.assertEqual(0, proc.returncode, proc.stderr)
            self.assertIn('<b>Assessment:</b>', proc.stdout)
            self.assertIn('(`cc-review:pursue`)', proc.stdout)
            path.write_text(json.dumps({'body': 'Thanks.', 'assessment': variant(concrete_example=False)}))
            proc = subprocess.run([sys.executable, '-B', str(SCRIPT), 'render', '--input', str(path),
                                       '--mode', 'markers'], capture_output=True, text=True)
            self.assertEqual(1, proc.returncode)
            self.assertIn('Error:', proc.stderr)


    def test_cli_render_output_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp) / 'assessment.json', Path(tmp) / 'reply-draft.md'

            def render(body):
                src.write_text(json.dumps({'body': body, 'assessment': FEATURE}))
                return subprocess.run([sys.executable, '-B', str(SCRIPT), 'render', '--input', str(src),
                                       '--mode', 'markers', '--output', str(out)], capture_output=True)
            proc = render('Thanks.')
            self.assertEqual(0, proc.returncode, proc.stderr)
            self.assertEqual(proc.stdout, out.read_bytes())
            self.assertEqual(0o600, stat.S_IMODE(out.stat().st_mode))
            proc = render('Thanks again, after the change.')
            self.assertEqual(0, proc.returncode, proc.stderr)
            self.assertEqual(proc.stdout, out.read_bytes())
            self.assertIn(b'Thanks again, after the change.', out.read_bytes())
            self.assertEqual(['assessment.json', 'reply-draft.md'], sorted(p.name for p in Path(tmp).iterdir()))
            before = out.read_bytes()
            src.write_text(json.dumps({'body': 'Thanks.', 'assessment': variant(concrete_example=False)}))
            proc = subprocess.run([sys.executable, '-B', str(SCRIPT), 'render', '--input', str(src),
                                   '--mode', 'markers', '--output', str(out)], capture_output=True)
            self.assertEqual(1, proc.returncode)
            self.assertEqual(before, out.read_bytes())
            self.assertEqual(['assessment.json', 'reply-draft.md'], sorted(p.name for p in Path(tmp).iterdir()))

    def test_cli_render_marker_free_writes_private_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp) / 'assessment.json', Path(tmp) / 'reply-draft.md'
            src.write_text(json.dumps({'body': 'Thanks for the clear steps.', 'assessment': FEATURE}))
            proc = subprocess.run([sys.executable, '-B', str(SCRIPT), 'render', '--input', str(src),
                                   '--mode', 'marker-free', '--output', str(out)], capture_output=True, text=True)
            self.assertEqual(0, proc.returncode, proc.stderr)
            self.assertEqual('Thanks for the clear steps.\n', proc.stdout)
            self.assertEqual(proc.stdout, out.read_text())
            self.assertEqual(0o600, stat.S_IMODE(out.stat().st_mode))

    def test_cli_render_without_output_writes_no_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'assessment.json'
            src.write_text(json.dumps({'body': 'Thanks.', 'assessment': FEATURE}))
            proc = subprocess.run([sys.executable, '-B', str(SCRIPT), 'render', '--input', str(src),
                                  '--mode', 'markers'], capture_output=True, text=True)
            self.assertEqual(0, proc.returncode, proc.stderr)
            self.assertEqual(['assessment.json'], sorted(p.name for p in Path(tmp).iterdir()))

if __name__ == '__main__':
    unittest.main()
