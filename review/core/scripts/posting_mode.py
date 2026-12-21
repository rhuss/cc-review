#!/usr/bin/env python3
"""Resolve the posting mode for one run and print the command's first line.

Settings are read only from ~/.cc-review/config.yml:
  posting:
    mode: marker-free            # or: markers; default when absent: marker-free
    repositories:                # optional per target repository overrides
      rhuss/cc-review: markers

Usage:
  posting_mode.py resolve --repo owner/name --command <name> [--markers|--no-markers] [--config PATH]
  posting_mode.py recorded --mode marker-free|markers --repo owner/name --command <name>
  posting_mode.py unattended-gate --repo owner/name

<name> is one of review, triage, bulk, issue, issue-bulk, unattended-issue, reply.
Standard output is one JSON line with mode, source, repository, command,
still_posts, warnings and header. Precedence: flag, then repository, then global,
then the default; CI (GITHUB_ACTIONS=true) is always markers.
unattended-gate reads only ~/.cc-review/config.yml, key
automation.repositories.<owner/name>.unattended, where `never` is the only
accepted value: exit 0 when unattended posting is allowed (no output), exit 3
when the repository's kill-switch is set, exit 2 on a usage or config error.
Exit codes: 0 resolved, 1 unreadable user config, 2 usage error or unknown value,
3 unattended posting disabled by the kill-switch.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

MODES = ('marker-free', 'markers')
COMMANDS = ('review', 'triage', 'bulk', 'issue', 'issue-bulk', 'unattended-issue', 'reply')
USER_CONFIG = '~/.cc-review/config.yml'
REPO_PATTERN = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]*/[A-Za-z0-9_.-]+')

# Disclosure appended to comments a local run posts without a human approving the
# text (unattended runs only). Fixed wording, never configurable (spec 019 FR-012);
# the single definition both posting paths (reply.py, ci.py) append.
DISCLOSURE_LINE = '_Source: cc-review unattended run_'

_FENCE_OPEN = re.compile(r'^( {0,3})(`{3,}|~{3,})')


def disclosure_safe(body):
    """True when appending DISCLOSURE_LINE to body renders it as a visible line.

    False when the body ends inside an unclosed code fence, or carries an
    unbalanced HTML comment outside code fences: either would swallow the
    appended line (GitHub drops comment interiors) and hide the disclosure an
    unattended post depends on. Unattended posting fails closed on False.
    """
    if not isinstance(body, str):
        return False
    fence_char, fence_len, masked = None, 0, []
    closer_pattern = None
    for line in body.split('\n'):
        if fence_char is None:
            match = _FENCE_OPEN.match(line)
            if match:
                fence_char, fence_len = match.group(2)[0], len(match.group(2))
                closer_pattern = re.compile(r'^ {0,3}' + re.escape(fence_char) + '{%d,}[ \t]*$' % fence_len)
                masked.append('')
                continue
        elif closer_pattern.match(line):
            # A closing fence: only the same character, at least the opener's
            # length, at most trailing whitespace. Anything else stays inside.
            fence_char = None
            masked.append('')
            continue
        masked.append('' if fence_char is not None else line)
    if fence_char is not None:
        return False  # an unclosed fence would keep the appended line inside code
    text = '\n'.join(masked)
    # Inline code spans are code too: a literal <!-- inside backticks is text, not a
    # comment. Indented code blocks remain counted (fail-closed: a spurious refusal
    # is safe, a hidden disclosure is not).
    text = re.sub(r'`[^`\n]*`', lambda match: ' ' * len(match.group(0)), text)
    return text.count('<!--') <= text.count('-->')

# Markers a command that is not converted yet still posts in marker-free mode
# (FR-025). Phase 2 removes the review entries, phase 3 empties the table.
STILL_POSTS = {
    'review': ['cc-review:run-id', 'cc-review-scope:v1', 'cc-review-incomplete:v1',
               'cc-review-continuation:v1', 'cc-review-triage', 'cc-review-activity:v1'],
    'triage': ['cc-review-triage', 'cc-review-triage:deferred', 'cc-review-activity:v1',
               'cc-review-triage-summary:v1'],
    'bulk': ['cc-review:run-id', 'cc-review-scope:v1', 'cc-review-incomplete:v1',
             'cc-review-continuation:v1', 'cc-review-triage', 'cc-review-activity:v1',
             'cc-review-triage:deferred', 'cc-review-triage-summary:v1'],
    'issue': [], 'issue-bulk': [], 'unattended-issue': [], 'reply': [],
}


class PostingModeError(Exception):
    """A posting mode failure; exit_code is the exit code the CLI should use."""

    def __init__(self, message, exit_code):
        super().__init__(message)
        self.exit_code = exit_code


def _shown(value):
    if isinstance(value, str):
        return value
    if value is True:
        return 'true'
    if value is False:
        return 'false'
    return str(value)


def _check_repo(repository):
    if (not isinstance(repository, str) or not REPO_PATTERN.fullmatch(repository)
            or repository.split('/')[1] in ('.', '..')):
        raise PostingModeError('repository must be owner/name.', 2)


def _check_command(command):
    if command not in COMMANDS:
        raise PostingModeError('command must be one of ' + ', '.join(COMMANDS) + '.', 2)


def _check_mode(value, where):
    if value not in MODES:
        raise PostingModeError("posting mode must be marker-free or markers (found '" + _shown(value) + "'"
                               + (' ' + where if where else '') + ').', 2)


def _run_yq(path):
    """Parse a YAML or JSON file with yq; the return code and output are the caller's to check."""
    return subprocess.run(['yq', '-o=json', '.', str(path)], capture_output=True, text=True)


def _read_user_config(path):
    """Parse the user config; every failure is exit 1 with the canonical path in the message."""
    try:
        proc = _run_yq(path)
    except FileNotFoundError:
        raise PostingModeError('cannot read ' + USER_CONFIG + ': yq is not installed', 1)
    except OSError as error:
        raise PostingModeError('cannot read ' + USER_CONFIG + ': ' + str(error), 1)
    if proc.returncode:
        lines = [line for line in (proc.stderr or '').strip().splitlines() if line]
        raise PostingModeError('cannot read ' + USER_CONFIG + ': ' + (lines[-1] if lines else 'invalid YAML'), 1)
    try:
        return json.loads(proc.stdout)
    except ValueError:
        raise PostingModeError('cannot read ' + USER_CONFIG + ': yq did not produce JSON', 1)


def _read_quietly(path):
    """Parse a YAML or JSON file with yq, or None when it cannot be read."""
    try:
        proc = _run_yq(path)
    except OSError:
        return None
    if proc.returncode:
        return None
    try:
        return json.loads(proc.stdout)
    except ValueError:
        return None


def _warning(path):
    return ('Warning: posting settings in ' + str(path) + ' are ignored; set them in ' + USER_CONFIG + '.')


def _project_config_path():
    """The .cc-review/config.yml of the current git toplevel, or None outside a repository."""
    try:
        proc = subprocess.run(['git', 'rev-parse', '--show-toplevel'], capture_output=True, text=True)
    except OSError:
        return None
    if proc.returncode:
        return None
    toplevel = proc.stdout.strip()
    if not toplevel:
        return None
    return Path(os.path.abspath(os.path.join(toplevel, '.cc-review', 'config.yml')))


def _ignored_posting_warnings(config):
    """Warnings for posting keys found in files that must not set the mode."""
    warnings = []
    project = _project_config_path()
    if project is not None and project.is_file():
        value = _read_quietly(project)
        if isinstance(value, dict) and 'posting' in value:
            warnings.append(_warning(project))
    if config:
        path = Path(os.path.abspath(config))
        if path.is_file():
            value = _read_quietly(path)
            if isinstance(value, dict) and 'posting' in value:
                warnings.append(_warning(path))
    return warnings


def _posting_section(value):
    posting = value.get('posting') if isinstance(value, dict) else None
    return posting if isinstance(posting, dict) else {}


def _resolve_local(repository, flag):
    """Mode and source from flag, per-repository override, global setting, default."""
    if flag is not None:
        return flag, 'flag'
    path = Path.home() / '.cc-review' / 'config.yml'
    if not path.is_file():
        return 'marker-free', 'default'
    posting = _posting_section(_read_user_config(path))
    repositories = posting.get('repositories')
    if repositories is not None and repositories != {}:
        if not isinstance(repositories, dict):
            raise PostingModeError('posting.repositories must be a mapping (in ' + USER_CONFIG + ').', 2)
        for key, entry in repositories.items():
            if (not isinstance(key, str) or not REPO_PATTERN.fullmatch(key)
                    or key.split('/')[1] in ('.', '..')):
                raise PostingModeError("posting.repositories key '" + _shown(key) + "' is not owner/name (in "
                                       + USER_CONFIG + ').', 2)
            if entry not in (None, ''):
                _check_mode(entry, 'in posting.repositories["' + key + '"] of ' + USER_CONFIG)
        for key, entry in repositories.items():
            if key.lower() == repository.lower() and entry not in (None, ''):
                return entry, 'repository'
    mode = posting.get('mode')
    if mode not in (None, ''):
        _check_mode(mode, 'in posting.mode of ' + USER_CONFIG)
        return mode, 'global'
    return 'marker-free', 'default'


def _header(mode, source, repository, still_posts):
    if source == 'default':
        header = 'Posting mode: marker-free (default).'
    elif source == 'global':
        header = 'Posting mode: ' + mode + ' (posting.mode in ' + USER_CONFIG + ').'
    elif source == 'repository':
        header = 'Posting mode: ' + mode + ' (setting for ' + repository + ' in ' + USER_CONFIG + ').'
    elif source == 'flag':
        flag = '--markers' if mode == 'markers' else '--no-markers'
        header = 'Posting mode: ' + mode + ' (' + flag + ' for this run).'
    elif source == 'ci':
        header = 'Posting mode: markers (CI always posts markers).'
    else:
        header = 'Posting mode: ' + mode + ' (recorded at the start of this run).'
    if still_posts:
        header += ' This command still posts these markers: ' + ', '.join(still_posts) + '.'
    return header


def _result(mode, source, repository, command, still_posts, warnings):
    return {'mode': mode, 'source': source, 'repository': repository, 'command': command,
            'still_posts': still_posts, 'warnings': warnings,
            'header': _header(mode, source, repository, still_posts)}


def resolve(repository, command, flag=None, config=None):
    """Resolve the posting mode; flag is 'markers', 'marker-free' or None, config the --config path or None."""
    _check_repo(repository)
    _check_command(command)
    if flag is not None and flag not in MODES:
        _check_mode(flag, None)
    if os.environ.get('GITHUB_ACTIONS') == 'true':
        return _result('markers', 'ci', repository, command, [], [])
    warnings = _ignored_posting_warnings(config)
    mode, source = _resolve_local(repository, flag)
    still_posts = list(STILL_POSTS[command]) if mode == 'marker-free' else []
    return _result(mode, source, repository, command, still_posts, warnings)


def recorded(mode, repository, command):
    """The mode a bulk run recorded at its start; the resumed run keeps it."""
    _check_repo(repository)
    _check_command(command)
    _check_mode(mode, None)
    still_posts = list(STILL_POSTS[command]) if mode == 'marker-free' else []
    return _result(mode, 'recorded', repository, command, still_posts, [])


def unattended_gate(repository):
    """Stop unattended posting when the repository's kill-switch is set.

    Reads only ~/.cc-review/config.yml, key automation.repositories.<owner/name>.unattended;
    `never` is the only accepted value, and the entry can only ever disable unattended
    posting. Allowed: returns without output. Kill-switch: raises with exit code 3 and
    the one-line error naming the repository and the config key. Any invalid repository
    key or value anywhere under automation.repositories is a config error, exit code 2;
    an unreadable user config is also a config error (exit code 2) here, not the
    unreadable-config exit 1 the resolve subcommand uses, so the gate never returns
    a code its callers leave unspecified. Fail closed: every failure stops the run.
    """
    _check_repo(repository)
    path = Path.home() / '.cc-review' / 'config.yml'
    if not path.is_file():
        return
    try:
        config = _read_user_config(path)
    except PostingModeError as error:
        if error.exit_code == 1:
            raise PostingModeError(str(error), 2) from error
        raise
    automation = config.get('automation') if isinstance(config, dict) else None
    if automation in (None, {}):
        return
    if not isinstance(automation, dict):
        raise PostingModeError('automation must be a mapping (in ' + USER_CONFIG + ').', 2)
    repositories = automation.get('repositories')
    if repositories in (None, {}):
        return
    if not isinstance(repositories, dict):
        raise PostingModeError('automation.repositories must be a mapping (in ' + USER_CONFIG + ').', 2)
    for key, entry in repositories.items():
        if (not isinstance(key, str) or not REPO_PATTERN.fullmatch(key)
                or key.split('/')[1] in ('.', '..')):
            raise PostingModeError("automation.repositories key '" + _shown(key) + "' is not owner/name (in "
                                   + USER_CONFIG + ').', 2)
        if not isinstance(entry, dict):
            raise PostingModeError("automation.repositories['" + key + "'] must be a mapping (in "
                                   + USER_CONFIG + ').', 2)
        if entry.get('unattended') != 'never':
            raise PostingModeError("unattended must be never (found '" + _shown(entry.get('unattended'))
                                   + "' in automation.repositories['" + key + "'].unattended of "
                                   + USER_CONFIG + ').', 2)
    for key in repositories:
        if key.lower() == repository.lower():
            raise PostingModeError('unattended posting is disabled for ' + repository
                                   + ' (automation.repositories.' + repository + '.unattended in '
                                   + USER_CONFIG + ').', 3)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='subcommand', required=True)
    p = sub.add_parser('resolve', help='resolve the posting mode for a run')
    p.add_argument('--repo', required=True)
    p.add_argument('--command', required=True)
    p.add_argument('--markers', action='store_true')
    p.add_argument('--no-markers', action='store_true')
    p.add_argument('--config', default='')
    p = sub.add_parser('recorded', help='report the mode recorded at the start of a run')
    p.add_argument('--mode', required=True)
    p.add_argument('--repo', required=True)
    p.add_argument('--command', required=True)
    p = sub.add_parser('unattended-gate', help='check the unattended kill-switch for a repository')
    p.add_argument('--repo', required=True)
    args = parser.parse_args(argv)
    try:
        if args.subcommand == 'resolve':
            if args.markers and args.no_markers:
                raise PostingModeError('use either --markers or --no-markers, not both.', 2)
            flag = 'markers' if args.markers else ('marker-free' if args.no_markers else None)
            result = resolve(args.repo, args.command, flag=flag, config=args.config or None)
        elif args.subcommand == 'unattended-gate':
            unattended_gate(args.repo)
            return 0
        else:
            result = recorded(args.mode, args.repo, args.command)
    except PostingModeError as error:
        print('Error: ' + str(error), file=sys.stderr)
        return error.exit_code
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    sys.exit(main())
