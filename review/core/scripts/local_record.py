#!/usr/bin/env python3
"""Local record of cc-review's own work on one target repository and login.

Path: ${XDG_STATE_HOME:-~/.local/state}/cc-review/records/<host>/<owner>/<name>/<login>.json
(CC_REVIEW_RECORD_FILE overrides the full path, for tests). Directories are 0700,
the file is 0600, and nothing is pruned: the record stays until the user deletes it.
It keeps attempts in progress, posted items, assessments and, from phase 2 on,
reviews, threads and summaries. A damaged or unreadable file is treated as missing
with a warning, and the next write moves it to <file>.damaged-<UTC timestamp>.

Every write takes flock on <file>.lock for one read-modify-write and replaces the
file atomically (mkstemp, fsync, os.replace, fsync of the directory), the same
pattern as run_state.py and reviewer_activity.py.

Usage:
  local_record.py show --repo owner/name --user <login> [--host github.com]

Exit codes: 0 ok, 1 error, 2 usage, 4 busy (another process holds the lock past
10 seconds, for the writing subcommands).
"""
import argparse
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA_VERSION = 1
TIME_FORMAT = '%Y-%m-%dT%H:%M:%SZ'
CLOCK_ALLOWANCE = 120          # seconds of slack between the machine clock and GitHub.
LEASE = 30 * 60                # a busy attempt blocks the same post for this long.
LOCK_WAIT = 10                 # seconds the CLI waits for the record lock.
SURFACES = ('issue-comment', 'pr-comment', 'discussion-comment', 'review', 'thread-reply')
MODES = ('marker-free', 'markers')
ITEM_PATTERN = re.compile(r'(issue|pr|discussion)/[1-9][0-9]*')


class RecordError(ValueError):
    """An actionable record failure, safe to show without a traceback."""


class RecordBusy(Exception):
    """Another run owns the post, or another process holds the record lock."""


def _now():
    return datetime.now(timezone.utc)


def _iso(moment):
    return moment.strftime(TIME_FORMAT)


def _parse_time(value):
    """An RFC 3339 moment as a UTC datetime, or None when it cannot be read."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    try:
        return datetime.strptime(text, TIME_FORMAT).replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    try:
        moment = datetime.fromisoformat(text.replace('Z', '+00:00'))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def normalize(body):
    """The normalization reply.py prepare_body applies before posting.

    Line endings become LF; leading blank lines and trailing whitespace are removed.
    """
    if not isinstance(body, str):
        raise RecordError('body must be text')
    text = body.replace('\r\n', '\n').replace('\r', '\n')
    return re.sub(r'\A(?:[ \t]*\n)+', '', text).rstrip()


def _hash(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _check_identity(host, repository, user):
    parts = repository.split('/') if isinstance(repository, str) else []
    if (len(parts) != 2
            or not all(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', part) for part in parts)
            or not isinstance(host, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', host)
            or not isinstance(user, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*(\[bot\])?', user)):
        raise RecordError('host, repository and user must be safe identity components')


def _record_path(host, repository, user):
    override = os.environ.get('CC_REVIEW_RECORD_FILE')
    if override:
        return Path(os.path.abspath(override))
    base = os.environ.get('XDG_STATE_HOME') or os.path.join(os.path.expanduser('~'), '.local', 'state')
    owner, name = repository.split('/')
    return (Path(base) / 'cc-review' / 'records' / host.lower() / owner.lower()
            / name.lower() / (user + '.json'))


def open_record(host, repository, user):
    """Open the record for one target repository and login; a damaged file never raises."""
    _check_identity(host, repository, user)
    return Record(_record_path(host, repository, user), host, repository, user)


def has_records(host, repository):
    """True when a record file exists for any login of the repository (no login needed, no lock)."""
    override = os.environ.get('CC_REVIEW_RECORD_FILE')
    if override:
        return os.path.isfile(os.path.abspath(override))
    base = os.environ.get('XDG_STATE_HOME') or os.path.join(os.path.expanduser('~'), '.local', 'state')
    owner, name = repository.split('/')
    directory = (Path(base) / 'cc-review' / 'records' / host.lower() / owner.lower() / name.lower())
    try:
        return any(entry.suffix == '.json' for entry in directory.iterdir())
    except OSError:
        return False


def _ensure_private_dir(directory):
    missing = []
    probe = directory
    while not probe.exists():
        missing.append(probe)
        probe = probe.parent
    for path in reversed(missing):
        try:
            path.mkdir(mode=0o700)
            os.chmod(path, 0o700)
        except FileExistsError:
            pass


def _fsync_directory(directory):
    try:
        handle = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(handle)
    except OSError:
        pass
    finally:
        os.close(handle)


class Record:
    """One repository-and-login record. Every method writes atomically under flock."""

    def __init__(self, path, host, repository, user):
        self._path = Path(path)
        self.host = host.lower()
        self.repository = repository.lower()
        self.user = user
        self.lock_wait = None      # None blocks on the lock; a number is a wait budget in seconds.
        self._state, self.warning = self._load_state()

    # ------------------------------------------------------------------ file handling

    def _empty(self):
        state = {'schema_version': SCHEMA_VERSION, 'host': self.host,
                 'repository': self.repository, 'user': self.user,
                 'attempts': {}, 'posts': {}, 'assessments': {}}
        return state

    def _valid(self, state):
        if not isinstance(state, dict) or state.get('schema_version') != SCHEMA_VERSION:
            return False
        if (str(state.get('host', '')).lower() != self.host
                or str(state.get('repository', '')).lower() != self.repository
                or str(state.get('user', '')).lower() != self.user.lower()):
            return False  # Identity (host, repository, user) must equal the running identity.
        return all(isinstance(state.get(key), dict) for key in ('attempts', 'posts', 'assessments'))

    def _read_file(self):
        """(state, damaged): state is None when the file is missing (damaged False) or unusable."""
        try:
            text = self._path.read_text(encoding='utf-8')
        except FileNotFoundError:
            return None, False
        except OSError:
            return None, True
        try:
            state = json.loads(text)
        except ValueError:
            return None, True
        if not self._valid(state):
            return None, True
        return state, False

    def _load_state(self):
        state, damaged = self._read_file()
        if state is None and damaged:
            return self._empty(), ('Local record for ' + self.repository
                                   + ' is unreadable; continuing without it.')
        return (state or self._empty()), None

    def _move_damaged(self):
        stamp = _now().strftime('%Y%m%dT%H%M%SZ')
        try:
            os.replace(str(self._path), str(self._path) + '.damaged-' + stamp)
        except OSError:
            pass

    @contextmanager
    def _locked(self):
        _ensure_private_dir(self._path.parent)
        lock_path = str(self._path) + '.lock'
        handle = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            if self.lock_wait is None:
                fcntl.flock(handle, fcntl.LOCK_EX)
            else:
                deadline = time.monotonic() + self.lock_wait
                while True:
                    try:
                        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except OSError:
                        if time.monotonic() >= deadline:
                            raise RecordBusy('another process holds the local record lock ('
                                             + lock_path + ')')
                        time.sleep(0.02)
            yield
        finally:
            os.close(handle)

    def _write(self, state):
        _ensure_private_dir(self._path.parent)
        descriptor, temporary = tempfile.mkstemp(prefix='.' + self._path.name + '.', dir=str(self._path.parent))
        try:
            with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
                stream.write(json.dumps(state, ensure_ascii=True, indent=2) + '\n')
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temporary, 0o600)
            os.replace(temporary, str(self._path))
        except BaseException:
            if os.path.exists(temporary):
                os.unlink(temporary)
            raise
        _fsync_directory(str(self._path.parent))

    def _mutate(self, change):
        """Apply change to a freshly loaded state under the lock; return whatever change returns."""
        with self._locked():
            state, damaged = self._read_file()
            if state is None:
                state = self._empty()
                if damaged and self._path.exists():
                    self._move_damaged()
            result = change(state)
            self._write(state)
        self._state = state
        return result

    # ------------------------------------------------------------------ attempts and posts

    def _check_new_attempt(self, item, surface, body, target, command, run_id, mode):
        if surface not in SURFACES:
            raise RecordError('surface must be one of ' + ', '.join(SURFACES) + '.')
        if not isinstance(item, str) or not ITEM_PATTERN.fullmatch(item):
            raise RecordError('item must be issue/<n>, pr/<n> or discussion/<n>.')
        if target is not None and (not isinstance(target, str) or not target):
            raise RecordError('target must be a nonempty string or None.')
        if not isinstance(body, str):
            raise RecordError('body must be text')
        for name, value in (('command', command), ('run_id', run_id)):
            if not isinstance(value, str) or not value:
                raise RecordError(name + ' must be a nonempty string.')
        if mode not in MODES:
            raise RecordError('mode must be marker-free or markers.')

    def begin(self, item, surface, body, *, target=None, command, run_id, mode):
        """Record the intent to post body before the network call; returns the attempt."""
        self._check_new_attempt(item, surface, body, target, command, run_id, mode)
        digest = _hash(normalize(body))
        now = _now()
        attempt_id = ':'.join([command, run_id, item, surface] + ([target] if target else []))

        def change(state):
            for existing in state['attempts'].values():
                if (existing.get('item') == item and existing.get('surface') == surface
                        and existing.get('body_sha256') == digest):
                    started = _parse_time(existing.get('started_at'))
                    if started is not None and 0 <= (now - started).total_seconds() < LEASE:
                        raise RecordBusy('another run opened an attempt for ' + item + ' on ' + surface
                                         + ' less than 30 minutes ago; settle it before posting again.')
            attempt = {'attempt_id': attempt_id, 'item': item, 'surface': surface, 'target': target,
                       'body_sha256': digest, 'started_at': _iso(now), 'command': command,
                       'run_id': run_id, 'mode': mode}
            state['attempts'][attempt_id] = attempt
            return dict(attempt)

        return self._mutate(change)

    def _close_attempt(self, attempt, settled_by, *, post_id, url, posted_at):
        if not isinstance(attempt, dict) or not attempt.get('attempt_id'):
            raise RecordError('attempt must be an open attempt.')
        post_id = str(post_id)
        if not post_id:
            raise RecordError('post_id must be a nonempty string or number.')
        attempt_id = attempt['attempt_id']

        def change(state):
            stored = state['attempts'].get(attempt_id)
            if stored is None or stored.get('body_sha256') != attempt.get('body_sha256'):
                raise RecordError('attempt ' + attempt_id + ' is not open.')
            del state['attempts'][attempt_id]
            post = dict(stored)
            post.update({'post_id': post_id, 'url': url, 'posted_at': posted_at,
                         'settled_by': settled_by})
            state['posts'][post_id] = post
            return dict(post)

        return self._mutate(change)

    def finish(self, attempt, *, post_id, url, posted_at=None):
        """The network call succeeded: the attempt becomes a post settled by the response."""
        if posted_at is None:
            posted_at = _iso(_now())
        return self._close_attempt(attempt, 'response', post_id=post_id, url=url, posted_at=posted_at)

    def settle(self, attempt, comments):
        """Find the earlier attempt's own comment among comments; None means unsettled (FR-010).

        A comment matches when its author is the running user, its createdAt is at or after
        started_at minus CLOCK_ALLOWANCE, and its normalized body has the attempt's hash.
        """
        if not isinstance(comments, list):
            raise RecordError('comments must be a list of {id, url, author, createdAt, body}.')
        digest = attempt.get('body_sha256')
        started = _parse_time(attempt.get('started_at'))
        earliest = started - timedelta(seconds=CLOCK_ALLOWANCE) if started is not None else None
        match = None
        for comment in comments:
            if not isinstance(comment, dict):
                continue
            if str(comment.get('author') or '').lower() != self.user.lower():
                continue
            created = _parse_time(comment.get('createdAt'))
            if created is None or earliest is None or created < earliest:
                continue
            if _hash(normalize(comment.get('body') or '')) != digest:
                continue
            match = (str(comment.get('id') or ''), comment.get('url'), comment.get('createdAt'))
            break
        if match is None:
            return None
        return self._close_attempt(attempt, 'text-match', post_id=match[0], url=match[1],
                                   posted_at=match[2])

    def settle_by_user(self, attempt, *, post_id=None, url=None):
        """The user said the earlier attempt was posted (settled_by user)."""
        if post_id is None:
            post_id = 'user-confirmed:' + str(attempt.get('attempt_id', ''))
        return self._close_attempt(attempt, 'user', post_id=post_id, url=url, posted_at=None)

    def retry(self, attempt):
        """The user chose to post again: same attempt id, a new started_at, still open."""
        if not isinstance(attempt, dict) or not attempt.get('attempt_id'):
            raise RecordError('attempt must be an open attempt.')
        attempt_id = attempt['attempt_id']

        def change(state):
            stored = state['attempts'].get(attempt_id)
            if stored is None:
                raise RecordError('attempt ' + attempt_id + ' is not open.')
            stored['started_at'] = _iso(_now())
            return dict(stored)

        return self._mutate(change)

    def abandon(self, attempt):
        """The post provably never happened (for example GitHub refused it): drop the open attempt."""
        if not isinstance(attempt, dict) or not attempt.get('attempt_id'):
            raise RecordError('attempt must be an open attempt.')
        attempt_id = attempt['attempt_id']

        def change(state):
            if state['attempts'].get(attempt_id) is None:
                raise RecordError('attempt ' + attempt_id + ' is not open.')
            del state['attempts'][attempt_id]

        return self._mutate(change)

    def open_attempts(self, item=None, surface=None):
        """Attempts that no run has settled yet."""
        return [dict(attempt) for attempt in self._state['attempts'].values()
                if (item is None or attempt.get('item') == item)
                and (surface is None or attempt.get('surface') == surface)]

    def posted(self, item, surface, body):
        """A recorded post of this body on this item and surface, or None."""
        digest = _hash(normalize(body))
        for post in self._state['posts'].values():
            if (post.get('item') == item and post.get('surface') == surface
                    and post.get('body_sha256') == digest):
                return dict(post)
        return None

    # ------------------------------------------------------------------ assessments

    def put_assessment(self, number, assessment, *, label, fingerprint, comment_url,
                       command, run_id, mode):
        """Store a full issue assessment under the issue number."""
        if not isinstance(assessment, dict):
            raise RecordError('assessment must be an object.')
        entry = {'assessment': assessment, 'recommendation': assessment.get('recommendation'),
                 'label': label, 'fingerprint': fingerprint, 'comment_url': comment_url,
                 'assessed_at': _iso(_now()), 'command': command, 'run_id': run_id, 'mode': mode}

        def change(state):
            state['assessments'][str(number)] = entry
            return dict(entry)

        return self._mutate(change)

    def assessment(self, number):
        """The stored assessment entry for an issue number, or None."""
        entry = self._state['assessments'].get(str(number))
        return dict(entry) if entry is not None else None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='subcommand', required=True)
    p = sub.add_parser('show', help='print the record as one JSON line')
    p.add_argument('--repo', required=True)
    p.add_argument('--user', required=True)
    p.add_argument('--host', default='github.com')
    args = parser.parse_args(argv)
    try:
        record = open_record(args.host, args.repo, args.user)
        record.lock_wait = LOCK_WAIT
        data = dict(record._state)
        data['warning'] = record.warning
        print(json.dumps(data))
        return 0
    except RecordBusy as error:
        print('Error: ' + str(error), file=sys.stderr)
        return 4
    except RecordError as error:
        print('Error: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
