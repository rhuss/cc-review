#!/usr/bin/env python3
"""Local record of cc-review's own work on one target repository and login.

Path: ${XDG_STATE_HOME:-~/.local/state}/cc-review/records/<host>/<owner>/<name>/<login>.json
(CC_REVIEW_RECORD_FILE overrides the full path, for tests). Directories are 0700,
the file is 0600, and nothing is pruned: the record stays until the user deletes it.
It keeps attempts in progress, posted items, assessments and reviews. A damaged or unreadable file is treated as missing
with a warning, and the next write moves it to <file>.damaged-<UTC timestamp>.

Every write takes flock on <file>.lock for one read-modify-write and replaces the
file atomically (mkstemp, fsync, os.replace, fsync of the directory), the same
pattern as run_state.py and reviewer_activity.py.

Usage: local_record.py <subcommand> --repo owner/name --user <login> [--host github.com] ...
  show
  begin  --item pr/12 --surface review --body-file F --command review --run-id R --mode markers [--target T]
         [--review-file F]   what a review covers (a ReviewRecord without its id and time): kept on
                             the attempt and stored as a review once the attempt becomes a post
  finish --attempt-id A --post-id P --url U [--posted-at T]
  settle --attempt-id A --comments-file F
  abandon --attempt-id A
  open-attempts [--item I] [--surface S]
  claim  <the options of begin> [--comments-file F] [--earlier-attempt posted|retry] [--check]
  put-review --pr N --review-file F
  latest-review --pr N

Every subcommand prints one JSON line; a damaged record adds a "warning" to it.

claim is the question "may this be posted now?" in one step. Its "result" is
  posted     the record or the comments show the post: never post it again (post_id, url)
  confirmed  the user said that an earlier attempt is on GitHub, its id is unknown
  unsettled  an earlier attempt may have gone through (started_at): ask, or skip and report,
             and call again with the answer as --earlier-attempt
  claimed    an attempt was opened (attempt_id): post, then finish or abandon it
  free       only with --check, which opens no attempt: nothing speaks against posting

Exit codes: 0 ok, 1 error, 2 usage, 4 busy (another run opened an attempt for the
same post less than 30 minutes ago, or another process holds the lock past 10 seconds).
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
OID_PATTERN = re.compile(r'[0-9a-f]{40}(?:[0-9a-f]{24})?')
KEY_PATTERN = re.compile(r'[0-9a-f]{64}')
RUN_PATTERN = re.compile(r'[A-Za-z0-9][A-Za-z0-9_./-]{0,255}')
REVIEW_FIELDS = ('review_id', 'run_id', 'root_run_id', 'parent_run_id', 'base_oid', 'head_oid',
                 'coverage_key', 'complete', 'submitted_at', 'mode')
# The review line that ends a review in marker mode names its run; it is not part of the text
REVIEW_LINE = re.compile(r'\s*<!-- cc-review:run-id:[^\n<>]*-->\s*\Z')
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


def _matches(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def check_review(value):
    """A ReviewRecord with exactly its fields; raises RecordError when it is not usable.

    A complete review is evidence for a later follow-up range, so it needs its base,
    head and coverage key. An incomplete one may lack what could not be determined.
    """
    if not isinstance(value, dict):
        raise RecordError('a review record must be an object.')
    review = {name: value.get(name) for name in REVIEW_FIELDS}
    review['review_id'] = '' if review['review_id'] is None else str(review['review_id'])
    if not review['review_id']:
        raise RecordError('review_id must be a nonempty string or number.')
    if type(review['complete']) is not bool:
        raise RecordError('complete must be true or false.')
    if review['mode'] not in MODES:
        raise RecordError('mode must be marker-free or markers.')
    if _parse_time(review['submitted_at']) is None:
        raise RecordError('submitted_at must be an RFC 3339 time.')
    for name, pattern, optional in (
            ('run_id', RUN_PATTERN, False), ('head_oid', OID_PATTERN, False),
            ('base_oid', OID_PATTERN, not review['complete']),
            ('coverage_key', KEY_PATTERN, not review['complete']),
            ('parent_run_id', RUN_PATTERN, True), ('root_run_id', RUN_PATTERN, True)):
        if not _matches(pattern, review[name]) and not (optional and review[name] is None):
            raise RecordError(name + ' is missing or malformed.')
    return review


def _digest(surface, body):
    """The hash that recognizes a posted text; the text of a review goes without its review line."""
    return _hash(normalize(REVIEW_LINE.sub('', body) if surface == 'review' else body))


def _keep_review(state, pr, entry):
    """Store a review in the state; the same review id replaces its entry."""
    if not isinstance(state.get('reviews'), dict):
        state['reviews'] = {}
    stored = state['reviews'].get(pr)
    state['reviews'][pr] = [r for r in (stored if isinstance(stored, list) else [])
                            if not isinstance(r, dict) or r.get('review_id') != entry['review_id']] + [entry]


def comment_rows(nodes):
    """Comments as settle reads them, also from the nodes the fetch functions of platform.sh return."""
    if not isinstance(nodes, list):
        raise RecordError('comments must be a JSON array.')
    rows = []
    for node in nodes:
        if not isinstance(node, dict):
            continue
        author = node.get('author')
        rows.append({'id': node.get('databaseId') or node.get('id'), 'url': node.get('url'),
                     'author': author.get('login') if isinstance(author, dict) else author,
                     'createdAt': node.get('createdAt') or node.get('submittedAt'),
                     'body': node.get('body'), 'head_oid': (node.get('commit') or {}).get('oid')})
    return rows


def _hash(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _check_identity(host, repository, user):
    parts = repository.split('/') if isinstance(repository, str) else []
    # A repository name may start with a dot, dash or underscore (.github); an owner may not.
    if (len(parts) != 2 or parts[1] in ('.', '..')
            or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', parts[0])
            or not re.fullmatch(r'[A-Za-z0-9_.-]+', parts[1])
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
                 'attempts': {}, 'posts': {}, 'assessments': {}, 'reviews': {}}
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

    def begin(self, item, surface, body, *, target=None, command, run_id, mode, review=None):
        """Record the intent to post body before the network call; returns the attempt.

        review (surface review only) is what the review covers, a ReviewRecord without review_id
        and submitted_at. However the attempt becomes a post later, also through another run or
        the user's answer, the review is stored with the commit and range of this attempt.
        """
        self._check_new_attempt(item, surface, body, target, command, run_id, mode)
        digest = _digest(surface, body)
        now = _now()
        if review is not None:
            if surface != 'review' or not item.startswith('pr/'):
                raise RecordError('only a review of a pull request keeps what it covers.')
            review = check_review(dict(review, review_id='open', submitted_at=_iso(now)))
            if target is not None and review['head_oid'] != target:
                raise RecordError('the review covers another commit than its target.')
            review = {k: v for k, v in review.items() if k not in ('review_id', 'submitted_at')}
        attempt_id = ':'.join([command, run_id, item, surface] + ([target] if target else []))

        def change(state):
            for existing in state['attempts'].values():
                if (existing.get('item') == item and existing.get('surface') == surface
                        and existing.get('target') == target
                        and existing.get('body_sha256') == digest):
                    started = _parse_time(existing.get('started_at'))
                    if started is not None and 0 <= (now - started).total_seconds() < LEASE:
                        raise RecordBusy('another run opened an attempt for ' + item + ' on ' + surface
                                         + ' less than 30 minutes ago; settle it before posting again.')
            attempt = {'attempt_id': attempt_id, 'item': item, 'surface': surface, 'target': target,
                       'body_sha256': digest, 'started_at': _iso(now), 'command': command,
                       'run_id': run_id, 'mode': mode}
            if review is not None:
                attempt['review'] = review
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
            known = state['posts'].get(post_id)
            if known is not None and known.get('attempt_id') != attempt_id:
                raise RecordError('post ' + post_id + ' is already recorded for another attempt.')
            del state['attempts'][attempt_id]
            post = dict(stored)
            review = post.pop('review', None)
            post.update({'post_id': post_id, 'url': url, 'posted_at': posted_at,
                         'settled_by': settled_by})
            state['posts'][post_id] = post
            if review is not None:
                _keep_review(state, stored['item'].split('/')[1], check_review(dict(
                    review, review_id=post_id, submitted_at=posted_at or stored['started_at'])))
            return dict(post)

        return self._mutate(change)

    def finish(self, attempt, *, post_id, url, posted_at=None):
        """The network call succeeded: the attempt becomes a post settled by the response."""
        if posted_at is None:
            posted_at = _iso(_now())
        return self._close_attempt(attempt, 'response', post_id=post_id, url=url, posted_at=posted_at)

    def match(self, attempt, comments):
        """The earlier attempt's own comment among comments, or None; changes nothing.

        A comment matches when its author is the running user, its createdAt is at or after
        started_at minus CLOCK_ALLOWANCE, and its normalized body has the attempt's hash. A
        review was also submitted at the attempt's commit. A comment that is already recorded
        belongs to another post with the same text.
        """
        if not isinstance(comments, list):
            raise RecordError('comments must be a list of {id, url, author, createdAt, body}.')
        digest = attempt.get('body_sha256')
        started = _parse_time(attempt.get('started_at'))
        earliest = started - timedelta(seconds=CLOCK_ALLOWANCE) if started is not None else None
        surface = attempt.get('surface')
        for comment in comments:
            if not isinstance(comment, dict) or str(comment.get('id') or '') in self._state['posts']:
                continue
            if surface == 'review' and attempt.get('target') not in (None, comment.get('head_oid')):
                continue
            if str(comment.get('author') or '').lower() != self.user.lower():
                continue
            created = _parse_time(comment.get('createdAt'))
            if created is None or earliest is None or created < earliest:
                continue
            if _digest(surface, comment.get('body') or '') == digest:
                return comment
        return None

    def settle(self, attempt, comments):
        """Turn the attempt into a post when its comment is found (match); None means unsettled (FR-010)."""
        found = self.match(attempt, comments)
        if found is None:
            return None
        return self._close_attempt(attempt, 'text-match', post_id=str(found.get('id') or ''), url=found.get('url'),
                                   posted_at=found.get('createdAt'))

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
        digest = _digest(surface, body)
        for post in self._state['posts'].values():
            if (post.get('item') == item and post.get('surface') == surface
                    and post.get('body_sha256') == digest):
                return dict(post)
        return None

    def claim(self, item, surface, body, *, target=None, command, run_id, mode, comments=None,
              earlier_attempt=None, check=False, review=None):
        """May body be posted now? One answer from the record and the comments already fetched.

        Returns (result, detail); the module documentation lists the results. A post counts as
        done when this run already made it (with whatever text), or when the same text is
        recorded for the same target; the target of a review is the reviewed commit. An open
        attempt is first looked for among the comments. Only the user can settle what stays
        open, and nothing is posted until then. For a review every open attempt at the same
        commit counts, whatever its run or text: a new run words the same findings differently.
        An attempt at another commit is another review and never stands for this one.
        """
        self._check_new_attempt(item, surface, body, target, command, run_id, mode)
        if earlier_attempt not in (None, 'posted', 'retry'):
            raise RecordError('the answer about an earlier attempt must be posted or retry.')
        digest = _digest(surface, body)

        def same(entry, is_open=False):
            if any(entry.get(name) != value for name, value in
                   (('item', item), ('surface', surface), ('target', target))):
                return False
            return (entry.get('run_id') == run_id or entry.get('body_sha256') == digest
                    or is_open and surface == 'review')

        def done(post):
            user_only = str(post.get('post_id', '')).startswith('user-confirmed:')
            return ('confirmed' if user_only else 'posted'), post

        for post in self._state['posts'].values():
            if same(post):
                return done(dict(post))
        rows = comments or []
        for attempt in [a for a in self.open_attempts(item, surface) if same(a, is_open=True)]:
            post = self.settle(attempt, rows)
            if post is not None:
                return done(post)
            started = _parse_time(attempt.get('started_at'))
            fresh = started is not None and 0 <= (_now() - started).total_seconds() < LEASE
            if fresh and attempt.get('run_id') != run_id:
                raise RecordBusy('another run opened an attempt for ' + item + ' on ' + surface
                                 + ' less than 30 minutes ago; it may still be posting.')
            if earlier_attempt is None:
                return 'unsettled', attempt
            if earlier_attempt == 'posted':
                return done(self.settle_by_user(attempt))
            if check:
                continue
            self.abandon(attempt)
        if check:
            return 'free', {}
        return 'claimed', self.begin(item, surface, body, target=target, command=command,
                                     run_id=run_id, mode=mode, review=review)

    # ------------------------------------------------------------------ reviews

    def settle_reviews(self, pr, reviews):
        """Look for interrupted reviews among the fetched reviews of a pull request, so that the
        next one starts from them."""
        for attempt in self.open_attempts('pr/' + str(pr), 'review'):
            self.settle(attempt, reviews)

    def put_review(self, pr, review):
        """Store one posted review of a pull request; the same review id replaces its entry."""
        number = str(pr)
        if not re.fullmatch(r'[1-9][0-9]*', number):
            raise RecordError('pr must be a positive integer.')
        entry = check_review(review)

        def change(state):
            _keep_review(state, number, entry)
            return dict(entry)

        return self._mutate(change)

    def reviews(self, pr, fetched=()):
        """The usable recorded reviews of a pull request, in the order they were recorded. Among
        the fetched reviews, interrupted ones are found too; the record does not change."""
        section = self._state.get('reviews')
        stored = section.get(str(pr)) if isinstance(section, dict) else None
        stored = list(stored) if isinstance(stored, list) else []
        for attempt in self.open_attempts('pr/' + str(pr), 'review') if fetched else ():
            found = self.match(attempt, fetched)
            if found is not None and isinstance(attempt.get('review'), dict):
                stored.append(dict(attempt['review'], review_id=str(found.get('id') or 'unknown'),
                                   submitted_at=found['createdAt']))
        result = []
        for value in stored:
            try:
                result.append(check_review(value))
            except RecordError:
                continue
        return result

    def latest_review(self, pr):
        """The most recently submitted recorded review of a pull request, or None."""
        return max(self.reviews(pr), key=lambda review: _parse_time(review['submitted_at']), default=None)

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


def _read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise RecordError('cannot read ' + str(path) + ': ' + str(error))


def _read_body(path):
    try:
        return Path(path).read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError) as error:
        raise RecordError('cannot read ' + str(path) + ': ' + str(error))


def _open_attempt(record, attempt_id):
    for attempt in record.open_attempts():
        if attempt.get('attempt_id') == attempt_id:
            return attempt
    raise RecordError('attempt ' + attempt_id + ' is not open.')


def _run(record, args):
    """The JSON object one subcommand prints."""
    if args.subcommand == 'show':
        return dict(record._state)
    if args.subcommand == 'begin':
        return record.begin(args.item, args.surface, _read_body(args.body_file), target=args.target,
                            command=args.command, run_id=args.run_id, mode=args.mode)
    if args.subcommand == 'claim':
        comments = comment_rows(_read_json(args.comments_file)) if args.comments_file else []
        result, detail = record.claim(args.item, args.surface, _read_body(args.body_file), target=args.target,
                                      command=args.command, run_id=args.run_id, mode=args.mode, comments=comments,
                                      earlier_attempt=args.earlier_attempt, check=args.check,
                                      review=_read_json(args.review_file) if args.review_file else None)
        return dict(detail, result=result)
    if args.subcommand == 'finish':
        return record.finish(_open_attempt(record, args.attempt_id), post_id=args.post_id, url=args.url,
                             posted_at=args.posted_at)
    if args.subcommand == 'settle':
        return {'post': record.settle(_open_attempt(record, args.attempt_id),
                                      comment_rows(_read_json(args.comments_file)))}
    if args.subcommand == 'abandon':
        record.abandon(_open_attempt(record, args.attempt_id))
        return {'abandoned': args.attempt_id}
    if args.subcommand == 'open-attempts':
        return {'attempts': record.open_attempts(args.item, args.surface)}
    if args.subcommand == 'put-review':
        return record.put_review(args.pr, _read_json(args.review_file))
    return {'review': record.latest_review(args.pr)}


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='subcommand', required=True)

    def add(name, summary):
        p = sub.add_parser(name, help=summary)
        p.add_argument('--repo', required=True)
        p.add_argument('--user', required=True)
        p.add_argument('--host', default='github.com')
        return p

    add('show', 'print the record as one JSON line')
    for name, summary in (('begin', 'open an attempt before the network call'),
                          ('claim', 'answer whether this may be posted now')):
        p = add(name, summary)
        p.add_argument('--item', required=True)
        p.add_argument('--surface', required=True, choices=SURFACES)
        p.add_argument('--target')
        p.add_argument('--body-file', required=True)
        p.add_argument('--command', required=True)
        p.add_argument('--run-id', required=True)
        p.add_argument('--mode', required=True, choices=MODES)
        if name == 'claim':
            p.add_argument('--comments-file')
            p.add_argument('--earlier-attempt', choices=('posted', 'retry'))
            p.add_argument('--check', action='store_true')
            p.add_argument('--review-file')
    p = add('finish', 'turn an attempt into a post')
    p.add_argument('--attempt-id', required=True)
    p.add_argument('--post-id', required=True)
    p.add_argument('--url', required=True)
    p.add_argument('--posted-at')
    p = add('settle', 'look for an attempt among fetched comments')
    p.add_argument('--attempt-id', required=True)
    p.add_argument('--comments-file', required=True)
    p = add('abandon', 'drop an attempt that provably never posted')
    p.add_argument('--attempt-id', required=True)
    p = add('open-attempts', 'attempts that no run has settled')
    p.add_argument('--item')
    p.add_argument('--surface', choices=SURFACES)
    p = add('put-review', 'store a posted review')
    p.add_argument('--pr', required=True)
    p.add_argument('--review-file', required=True)
    p = add('latest-review', 'the most recent recorded review of a pull request')
    p.add_argument('--pr', required=True)
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        record = open_record(args.host, args.repo, args.user)
        record.lock_wait = LOCK_WAIT
        warning = record.warning
        data = _run(record, args)
        if warning or args.subcommand == 'show':
            data = dict(data, warning=warning)
        print(json.dumps(data))
        return 0
    except RecordBusy as error:
        print('Error: ' + str(error), file=sys.stderr)
        return 4
    except (RecordError, OSError) as error:
        print('Error: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
