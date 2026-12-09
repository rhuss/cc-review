#!/usr/bin/env python3
"""Validate and render a structured issue assessment.

Shared by the CI publisher (ci.py) and the manual issue command.

Usage: assessment.py render --input FILE [--config CI_YML] [--output PATH]

FILE holds {"body": "<reply to the reporter>", "assessment": {...}}. The
rendered comment (reply plus an "### Assessment" section) goes to stdout.
With --output, the identical text also replaces PATH (mode 0600), so the
issue command can hand exactly the shown draft to the reply command.
Exit codes: 0 success, 1 invalid assessment or input, 2 usage error.
"""
import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_state  # noqa: E402  (the bulk run id format has one definition)

CORE = Path(__file__).resolve().parents[1]
KINDS = ('bug', 'feature', 'question', 'other')
CHECK_RESULTS = {'bug': ('confirmed', 'contradicted', 'unverified'),
                 'feature': ('real_need', 'anticipated', 'unclear'),
                 'question': (None,), 'other': (None,)}
SEVERITIES = ('low', 'medium', 'high')
TEXT_FIELDS = ('use_case', 'why', 'severity_reason', 'fit', 'recommendation_reason', 'limits', 'summary')
FIELDS = ('kind', 'use_case', 'why', 'concrete_example', 'check', 'severity', 'severity_reason',
          'alternatives', 'fit', 'recommendation', 'recommendation_reason', 'limits', 'summary')
TEXT_LIMIT = 2000
ALTERNATIVES_LIMIT = 5
ALTERNATIVE_LIMIT = 300
# Short, readable maintainer fields; the schema carries the same limits so the model retries until they fit.
LIMITS = {'use_case': 300, 'why': 300, 'fit': 300, 'summary': 800, 'recommendation_reason': 400}

KIND_LABELS = {'bug': 'bug report', 'feature': 'feature request', 'question': 'question', 'other': 'other'}
BUG_CHECK = {'confirmed': 'Confirmed in the code.', 'contradicted': 'The sources show this behavior is intended.',
             'unverified': 'Not confirmed by the sources read.'}
REAL_NEED = {'real_need': 'Shown with a real example.', 'anticipated': 'No example yet.', 'unclear': 'Unclear.'}
VERDICTS = {'pursue': 'worth doing', 'needs_evidence': 'needs an example',
            'direction': 'needs a maintainer decision', 'decline': 'not planned for now'}
RECOMMENDATIONS = {'pursue': 'Pursue', 'needs_evidence': 'Needs more evidence',
                   'direction': 'Needs a maintainer decision', 'decline': 'Not planned for now'}
HIDDEN_PREFIX = '<!-- cc-review:assessment '
RUN_MARKER = '<!-- cc-review:issue-bulk run={} -->'
RUN_ID = re.compile(run_state.run_id_pattern('issue'))

CODE_SPANS = re.compile(r'(```.*?```|`[^`\n]*`)', re.S)
DASH_RULES = (
    (re.compile(r'(\d)[ \t]*[\u2013\u2014][ \t]*(\d)'), r'\1-\2'),        # numeric range
    (re.compile(r'[ \t]*[\u2013\u2014][ \t]*(?=[.,;:!?)])'), ''),          # dash before punctuation
    (re.compile(r'^([ \t]*)[\u2013\u2014][ \t]+', re.M), r'\1- '),          # dash used as a bullet
    (re.compile(r'[ \t]*[\u2013\u2014][ \t]*'), ', '),                     # aside or clause break
)


class AssessmentError(ValueError):
    """An assessment breaks a rule; the message names the rule."""


def repair_dashes(text):
    """Replace em and en dashes outside code with plain punctuation; return (text, count)."""
    count = 0

    def fix(part):
        nonlocal count
        for pattern, replacement in DASH_RULES:
            part, n = pattern.subn(replacement, part)
            count += n
        return part
    pieces = CODE_SPANS.split(text)
    return ''.join(p if i % 2 else fix(p) for i, p in enumerate(pieces)), count


def _text(value, name, limit=TEXT_LIMIT):
    if not isinstance(value, str):
        raise AssessmentError(f'assessment.{name} must be text.')
    if len(value) > limit:
        raise AssessmentError(f'assessment.{name} exceeds {limit} characters.')
    return value


def validate(assessment, label_keys):
    """Check types and the judgment rules; return the assessment unchanged."""
    if not isinstance(assessment, dict):
        raise AssessmentError('assessment must be an object.')
    missing = [f for f in FIELDS if f not in assessment]
    if missing:
        raise AssessmentError('assessment is missing ' + ', '.join(missing) + '.')
    extra = sorted(set(assessment) - set(FIELDS))
    if extra:
        raise AssessmentError('assessment has unknown fields ' + ', '.join(extra) + '.')
    kind = assessment['kind']
    if kind not in KINDS:
        raise AssessmentError('assessment.kind must be one of ' + ', '.join(KINDS) + '.')
    for name in TEXT_FIELDS:
        _text(assessment[name], name, LIMITS.get(name, TEXT_LIMIT))
    if type(assessment['concrete_example']) is not bool:
        raise AssessmentError('assessment.concrete_example must be true or false.')
    check = assessment['check']
    if not isinstance(check, dict) or set(check) != {'result', 'note'}:
        raise AssessmentError('assessment.check must have result and note.')
    _text(check['note'], 'check.note')
    if check['result'] not in CHECK_RESULTS[kind]:
        raise AssessmentError(f'assessment.check.result {check["result"]!r} is not allowed for a {kind}.')
    if assessment['severity'] is not None and assessment['severity'] not in SEVERITIES:
        raise AssessmentError('assessment.severity must be low, medium, high or null.')
    alternatives = assessment['alternatives']
    if not isinstance(alternatives, list) or len(alternatives) > ALTERNATIVES_LIMIT:
        raise AssessmentError(f'assessment.alternatives must be a list of at most {ALTERNATIVES_LIMIT} entries.')
    for item in alternatives:
        _text(item, 'alternatives entry', ALTERNATIVE_LIMIT)
    if assessment['recommendation'] not in label_keys:
        raise AssessmentError('assessment.recommendation must be a configured classification key.')
    if not assessment['recommendation_reason'].strip():
        raise AssessmentError('assessment.recommendation_reason must state why.')
    if not assessment['summary'].strip():
        raise AssessmentError('assessment.summary must give maintainers a short prose summary.')
    if assessment['severity'] is not None and not assessment['severity_reason'].strip():
        raise AssessmentError('assessment.severity needs a severity_reason.')
    # The example gate: without a concrete case, no severity, no alternatives, no pursue.
    gated = not assessment['concrete_example'] or not assessment['use_case'].strip()
    if kind == 'bug':
        gated = not assessment['concrete_example'] and check['result'] != 'confirmed'
    if gated and (assessment['severity'] is not None or alternatives or assessment['recommendation'] == 'pursue'):
        raise AssessmentError('Without a concrete example (or reproduction steps or a confirmed bug), '
                              'severity and alternatives stay empty and the recommendation cannot be pursue.')
    return assessment


def repair(body, assessment):
    """Dash-repair the reply and every free-text field; return (body, assessment, count)."""
    body, total = repair_dashes(body)
    fixed = dict(assessment)
    for name in TEXT_FIELDS:
        fixed[name], n = repair_dashes(fixed[name])
        total += n
    fixed['check'] = dict(fixed['check'])
    fixed['check']['note'], n = repair_dashes(fixed['check']['note'])
    total += n
    alternatives = []
    for item in fixed['alternatives']:
        item, n = repair_dashes(item)
        total += n
        alternatives.append(item)
    fixed['alternatives'] = alternatives
    return body, fixed, total


def _safe(text):
    # Outside code, < and > become entities: no HTML (comments, details, tags) can come from model text.
    pieces = CODE_SPANS.split(str(text))
    return ''.join(p if i % 2 else p.replace('<', '&lt;').replace('>', '&gt;') for i, p in enumerate(pieces))


def _flat(text):
    # One line per labeled field: issue text must not be able to forge labels or lists.
    return _safe(' '.join(str(text).split()))


def _with_note(label, note):
    return (label + ' ' + note).strip() if note else label


def _cell(text):
    return _flat(text).replace('|', '\\|')


def render(body, assessment, labels, run_id=None):
    """Three layers: the reply for everyone, a collapsed assessment for maintainers, hidden JSON for agents.

    With run_id (a bulk issue run), a last line marks the comment as posted by that run.
    """
    if run_id is not None and not RUN_ID.fullmatch(str(run_id)):
        raise AssessmentError('run_id must be a bulk issue run id.')
    a = assessment
    key = a['recommendation']
    title = [VERDICTS.get(key, key), KIND_LABELS[a['kind']]]
    if a['severity'] is not None: title.append(f"{a['severity']} impact")
    out = [_safe(body.strip()), '', '<details>', '<summary><b>Assessment:</b> ' + ' \u00b7 '.join(title) + '</summary>', '',
           _flat(a['summary']), '']
    rows = [(name, a[field]) for name, field in (('Use case', 'use_case'), ('Why it matters', 'why'), ('Fits the project', 'fit'))
            if a[field].strip()]
    if rows:
        out += ['| | |', '|---|---|'] + [f'| **{name}** | {_cell(value)} |' for name, value in rows] + ['']
    if a['alternatives']:
        out += ['**Other ways to solve it**', ''] + ['- ' + _flat(item) for item in a['alternatives']] + ['']
    out += [f"**Recommendation:** {RECOMMENDATIONS.get(key, key)} (`{labels[key]}`). " + _flat(a['recommendation_reason']), '']
    evidence = []
    result, note = a['check']['result'], _flat(a['check']['note'])
    if a['kind'] == 'bug':
        evidence.append('- **Bug check:** ' + _with_note(BUG_CHECK[result], note))
    elif a['kind'] == 'feature':
        evidence.append('- **Need:** ' + _with_note(REAL_NEED[result], note))
    if a['severity'] is not None and a['severity_reason'].strip():
        evidence.append(f"- **Impact:** {a['severity'].capitalize()}. " + _flat(a['severity_reason']))
    if a['limits'].strip():
        evidence.append('- **Not inspected:** ' + _flat(a['limits']).rstrip('.') + '.')
    if evidence:
        out += ['<details><summary>Evidence and limits</summary>', ''] + evidence + ['', '</details>']
    out += ['</details>', '']
    # Escape < and > so the JSON cannot close its own comment; JSON decoding restores them.
    data = json.dumps(a, separators=(',', ':')).replace('<', '\\u003c').replace('>', '\\u003e')
    text = '\n'.join(out) + '\n' + HIDDEN_PREFIX + data + ' -->\n'
    return text + RUN_MARKER.format(run_id) + '\n' if run_id is not None else text


def load_labels(config_path):
    path = Path(config_path) if config_path else CORE.parent / 'config/ci.yml'
    try:
        value = json.loads(path.read_text())
    except (OSError, ValueError):
        raise AssessmentError(f'Cannot read labels from {path}; pass --config with a JSON ci.yml.')
    labels = value.get('labels') if isinstance(value, dict) else None
    if not isinstance(labels, dict) or not labels:
        raise AssessmentError(f'{path} has no labels mapping.')
    return labels


def write_output(path, text):
    """Replace PATH with text through a private temporary file in the same directory."""
    target = Path(path)
    handle, temporary = tempfile.mkstemp(prefix='.' + target.name + '.', suffix='.tmp', dir=str(target.parent))
    try:
        with os.fdopen(handle, 'w', encoding='utf-8', newline='') as stream:
            stream.write(text)
        os.replace(temporary, str(target))
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('render', help='validate and render an assessment file')
    p.add_argument('--input', required=True)
    p.add_argument('--config', default='')
    p.add_argument('--output', default='', help='also write the rendered comment to this file (mode 0600)')
    args = parser.parse_args(argv)
    try:
        data = json.loads(Path(args.input).read_text())
        if not isinstance(data, dict) or not isinstance(data.get('body'), str):
            raise AssessmentError('Input needs a "body" text and an "assessment" object.')
        labels = load_labels(args.config)
        validate(data.get('assessment'), labels)
        body, fixed, _ = repair(data['body'], data['assessment'])
        text = render(body, fixed, labels)
        if args.output:
            write_output(args.output, text)
        sys.stdout.write(text)
        return 0
    except (OSError, ValueError) as error:
        print('Error: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
