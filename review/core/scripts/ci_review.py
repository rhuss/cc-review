"""Validate and render the findings in a CI review proposal."""
import json
import re

from diff_hunks import changed_range, patch_hunks


SEVERITIES = ('Critical', 'Important', 'Minor', 'Notable')
INLINE_LIMIT = 50
REVIEW_TEXT_LIMIT = 54000
FINDINGS_SCHEMA = {
    'type': 'array', 'maxItems': 100,
    'items': {
        'type': 'object', 'additionalProperties': False, 'required': ['severity', 'body'],
        'properties': {
            'severity': {'type': 'string', 'enum': list(SEVERITIES)},
            'body': {'type': 'string', 'maxLength': 4000},
            'path': {'type': 'string', 'maxLength': 1024},
            'line': {'type': 'integer', 'minimum': 1},
            'start_line': {'type': 'integer', 'minimum': 1},
            'prior_thread_id': {'type': 'string', 'maxLength': 200},
            'evidence': {'type': 'string', 'maxLength': 1000},
        },
    },
}


def validate_findings(body, findings):
    """Bound the proposal so even a review with all findings in its body fits."""
    if not isinstance(findings, list) or len(findings) > FINDINGS_SCHEMA['maxItems']:
        raise ValueError('Review findings must be an array of at most 100 items.')
    fields = FINDINGS_SCHEMA['items']['properties']
    for finding in findings:
        if (not isinstance(finding, dict) or set(finding) - fields.keys()
                or finding.get('severity') not in SEVERITIES or not finding.get('body')):
            raise ValueError('Each review finding needs a severity and body.')
        for key, value in finding.items():
            field = fields[key]
            if field['type'] == 'integer':
                valid = type(value) is int and value >= field.get('minimum', 1)
            else:
                valid = isinstance(value, str) and len(value) <= field.get('maxLength', 30)
            if not valid:
                raise ValueError('Invalid review finding fields. Inspect the run and retry.')
        if not finding['body'].strip():
            raise ValueError('A review finding body cannot be blank.')
    if len(body.encode()) + len(json.dumps(findings, ensure_ascii=False).encode()) > REVIEW_TEXT_LIMIT:
        raise ValueError('Review findings exceed the publication budget. Narrow the review and retry.')


def review_hunks(snapshot):
    return {f['filename']: patch_hunks(f['patch']) for f in snapshot.get('files', [])
            if f.get('status') != 'removed' and isinstance(f.get('patch'), str)}


def partition(findings, hunks, prior_links):
    """Return inline locations, fallbacks and continuations in severity order."""
    inline = []
    fallback = []
    continued = []
    for finding in sorted(findings, key=lambda f: SEVERITIES.index(f['severity'])):
        path, line = finding.get('path'), finding.get('line')
        file_hunks = hunks.get(path, [])
        start = finding.get('start_line', line)
        link = prior_links.get(finding.get('prior_thread_id'))
        evidence = finding.get('evidence', '').strip()
        if link and evidence and type(start) is int and type(line) is int and 0 < start <= line and any(
            start <= n <= line and text.strip() == evidence
            for hunk in file_hunks for n, text in hunk.lines.items()
        ):
            continued.append((finding, link))
            continue
        location = changed_range(file_hunks, start, line)
        if location is None:
            fallback.append((finding, 'Outside the current diff'))
        elif len(inline) >= INLINE_LIMIT:
            fallback.append((finding, 'Inline comment limit reached'))
        else:
            start, end = location
            anchor = {'path': path, 'line': end, 'side': 'RIGHT'}
            if start != end:
                anchor.update(start_line=start, start_side='RIGHT')
            inline.append((finding, anchor))
    return inline, fallback, continued


def finding_text(finding):
    return f"**{finding['severity']}.** {finding['body']}"


def fallback_place(finding):
    path = ' '.join(finding.get('path', '').replace('`', '').split())
    path = path.replace('<', '&lt;').replace('>', '&gt;')
    start, line = finding.get('start_line'), finding.get('line')
    if type(start) is int and type(line) is int and 0 < start <= line:
        location = f"line {line}" if start == line else f"lines {start}-{line}"
    elif type(line) is int and line > 0:
        location = f"line {line}"
    else:
        location = ''
    if path and location:
        return f" (`{path}`, {location})"
    return f" (`{path}`)" if path else (f" ({location})" if location else '')


FALLBACK_HEADING = '### Findings in the review summary'
# Every fallback reason partition() and the publisher's anchor-rejection retry
# render, so path extraction never misses a fallback finding's file.
FALLBACK_LINE = re.compile(
    r'^_(?:Outside the current diff|Inline comment limit reached|GitHub rejected the inline anchor)'
    r' \(`([^`]*)`')


def summary_finding_paths(bodies):
    """File paths named by body-only fallback findings in rendered review bodies.

    The inverse of fallback_place: a fix run reads its own published review
    bodies to learn which changed files carry findings no open thread points at.
    """
    paths = []
    for body in bodies or []:
        in_section = False
        for line in (body or '').splitlines():
            stripped = line.strip()
            if stripped.startswith('### '):
                in_section = stripped == FALLBACK_HEADING
                continue
            if not in_section:
                continue
            match = FALLBACK_LINE.match(stripped)
            if match and match.group(1):
                # fallback_place HTML-escapes < and >; undo it so the path
                # matches the raw filenames in the PR's file list.
                path = match.group(1).replace('&lt;', '<').replace('&gt;', '>')
                if path not in paths:
                    paths.append(path)
    return paths


def review_payload(head, body, footer, marker, inline, fallback, continued):
    parts = [body]
    if fallback:
        parts.append('### Findings in the review summary')
        for finding, reason in fallback:
            place = fallback_place(finding)
            parts.append(f"{finding_text(finding)}\n\n_{reason}{place}._")
    if continued:
        parts.append('### Still open')
        for finding, link in continued:
            parts.append(f"{finding_text(finding)}\n\n[Existing discussion]({link})")
    parts.extend((footer, marker))
    payload = {'event': 'COMMENT', 'commit_id': head, 'body': '\n\n'.join(parts)}
    if inline:
        payload['comments'] = [dict(anchor, body=finding_text(finding)) for finding, anchor in inline]
    return payload
