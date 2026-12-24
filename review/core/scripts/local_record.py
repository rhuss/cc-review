#!/usr/bin/env python3
"""Local record of cc-review's own work on one target repository and login.

Path: ${XDG_STATE_HOME:-~/.local/state}/cc-review/records/<host>/<owner>/<name>/<login>.json
(CC_REVIEW_RECORD_FILE overrides the full path, for tests). Directories are 0700,
the file is 0600, and nothing is pruned: the record stays until the user deletes it.
It keeps attempts in progress, posted items, assessments, reviews, triaged threads and
triage summaries. A damaged or unreadable file is treated as missing with a warning, and the next write moves it to <file>.damaged-<UTC timestamp>.

Every write takes flock on <file>.lock for one read-modify-write and replaces the
file atomically (mkstemp, fsync, os.replace, fsync of the directory), the same
pattern as run_state.py and reviewer_activity.py.

Usage: local_record.py <subcommand> --repo owner/name --user <login> [--host github.com] ...
  show
  begin  --item pr/12 --surface review --body-file F --command review --run-id R --mode markers [--target T]
         [--review-file F]   what a review covers (a ReviewRecord without its id and time): kept on
                             the attempt and stored as a review once the attempt becomes a post
         [--activity K]      the reviewer activity key that a thread reply answers
  finish --attempt-id A --post-id P --url U [--posted-at T]
  settle --attempt-id A --comments-file F
  abandon --attempt-id A
  open-attempts [--item I] [--surface S]
  claim  <the options of begin> [--comments-file F] [--earlier-attempt posted|retry] [--check]
  put-review --pr N --review-file F
  latest-review --pr N
  thread-state --pr N [--import-file F]
  put-thread --pr N --root ID [--action A] [--reply-id ID]... [--handled-at T] [--resolved] [--import-file F]
  settle-threads --pr N --threads-file F
  answer-thread --pr N --root ID --answer posted|retry
  summary --pr N
  put-summary --pr N --summary-key K --comment-id ID [--posted-at T]

--import-file names the .cc-review/.triage-state.json of a checkout, where earlier versions
kept the handled threads; it is read once and never written.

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
ID_PATTERN = re.compile(r'[1-9][0-9]*')
USER_CONFIRMED = 'user-confirmed'   # the user said that the reply exists; its id is unknown.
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


def same_body(body, digest):
    """True when body is the text whose hash a post or attempt recorded."""
    return isinstance(body, str) and _hash(normalize(body)) == digest


def _pr_number(pr):
    number = str(pr)
    if not ID_PATTERN.fullmatch(number):
        raise RecordError('pr must be a positive integer.')
    return number


def _section(state, name, number):
    """One pull request's part of a section that an older record may not have."""
    section = state.get(name)
    value = section.get(number) if isinstance(section, dict) else None
    return value if isinstance(value, dict) else {}


def _thread_state(state, number):
    """Handled threads by root comment id: the recorded entries, plus triage replies that were
    posted but whose thread entry was never written (an interruption between the two)."""
    threads = {}
    for root, entry in _section(state, 'threads', number).items():
        if isinstance(entry, dict) and _parse_time(entry.get('handled_at')) and isinstance(entry.get('reply_ids'), list):
            threads[root] = dict(entry, reply_ids=list(entry['reply_ids']))
    for post in state['posts'].values():
        root = post.get('target')
        if (post.get('item') != 'pr/' + number or post.get('surface') != 'thread-reply'
                or post.get('command') != 'triage' or not _matches(ID_PATTERN, root)):
            continue
        posted_at = next((t for t in (post.get('posted_at'), post.get('started_at')) if _parse_time(t)), None)
        if posted_at is None:
            continue
        reply = _reply_id(post.get('post_id'))
        entry = threads.get(root)
        if entry is None:
            threads[root] = {'handled_at': posted_at, 'action': 'replied', 'reply_ids': [reply], 'resolved': False}
        elif reply not in entry['reply_ids']:
            entry['reply_ids'].append(reply)
            entry['handled_at'] = max(entry['handled_at'], posted_at, key=_parse_time)
    return threads


def _reply_id(value):
    text = str(value)
    return USER_CONFIRMED if text.startswith(USER_CONFIRMED) else text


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
                 'attempts': {}, 'posts': {}, 'assessments': {}, 'reviews': {},
                 'threads': {}, 'summaries': {}}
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

    def begin(self, item, surface, body, *, target=None, command, run_id, mode, review=None,
              activity=None):
        """Record the intent to post body before the network call; returns the attempt.

        review (surface review only) is what the review covers, a ReviewRecord without review_id
        and submitted_at. However the attempt becomes a post later, also through another run or
        the user's answer, the review is stored with the commit and range of this attempt.
        activity is the reviewer activity key that a thread reply answers.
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
            if activity is not None:
                attempt['activity'] = activity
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

    @staticmethod
    def _fresh(attempt):
        started = _parse_time(attempt.get('started_at'))
        return started is not None and 0 <= (_now() - started).total_seconds() < LEASE

    def claim(self, item, surface, body, *, target=None, command, run_id, mode, comments=None,
              earlier_attempt=None, check=False, review=None, activity=None):
        """May body be posted now? One answer from the record and the comments already fetched.

        Returns (result, detail); the module documentation lists the results. A post counts as
        done when this run already made it (with whatever text), or when the same text is
        recorded for the same target; the target of a review is the reviewed commit. An open
        attempt is first looked for among the comments. Only the user can settle what stays
        open, and nothing is posted until then. Every open attempt at the same target counts,
        whatever its run or text: a new run words the same answer differently. A review attempt
        at another commit is another review and never stands for this one. A reply that answers
        the same reviewer activity is done too. An earlier reply of another run is not, once
        somebody else wrote in the thread after it: then this one answers the newer comment.
        """
        self._check_new_attempt(item, surface, body, target, command, run_id, mode)
        if earlier_attempt not in (None, 'posted', 'retry'):
            raise RecordError('the answer about an earlier attempt must be posted or retry.')
        digest = _digest(surface, body)

        def same(entry, is_open=False):
            if any(entry.get(name) != value for name, value in
                   (('item', item), ('surface', surface), ('target', target))):
                return False
            return (own(entry) or entry.get('body_sha256') == digest and not answered_since(entry)
                    or is_open and (target is not None or entry.get('body_sha256') == digest))

        def own(entry):
            return entry.get('run_id') == run_id or activity is not None and entry.get('activity') == activity

        def answered_since(post):
            if surface != 'thread-reply' or not post.get('post_id'):
                return False
            ids = [str(row.get('id')) for row in rows]
            if post['post_id'] in ids:
                later = rows[ids.index(post['post_id']) + 1:]
            else:
                since = _parse_time(post.get('posted_at') or post.get('started_at'))
                later = [r for r in rows if since and (_parse_time(r.get('createdAt')) or since) > since]
            return any(str(row.get('author') or '').lower() != self.user.lower() for row in later)

        rows = comments or []

        def done(post):
            user_only = str(post.get('post_id', '')).startswith('user-confirmed:')
            return ('confirmed' if user_only else 'posted'), post

        for post in self._state['posts'].values():
            if same(post):
                return done(dict(post))
        for attempt in [a for a in self.open_attempts(item, surface) if same(a, is_open=True)]:
            post = self.settle(attempt, rows)
            if post is not None:
                if own(post) or not answered_since(post):
                    return done(post)
                continue
            if self._fresh(attempt) and attempt.get('run_id') != run_id:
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
                                     run_id=run_id, mode=mode, review=review, activity=activity)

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

    # ------------------------------------------------------------------ triaged threads

    def thread_state(self, pr):
        """The handled threads of a pull request: {root comment id: {handled_at, action, reply_ids, resolved}}."""
        return _thread_state(self._state, _pr_number(pr))

    def put_thread(self, pr, root_id, *, handled_at=None, action=None, reply_ids=(), resolved=None):
        """Record what triage did with one thread. Reply ids add up; None keeps the earlier value,
        so a resolution can only be recorded for a thread that has an entry."""
        number, root = _pr_number(pr), str(root_id)
        replies = [_reply_id(value) for value in reply_ids]
        if not ID_PATTERN.fullmatch(root):
            raise RecordError('the root comment id must be a positive integer.')
        if handled_at is not None and _parse_time(handled_at) is None:
            raise RecordError('handled_at must be an RFC 3339 time.')
        if action is not None and (not isinstance(action, str) or not action):
            raise RecordError('action must be a nonempty string.')
        if any(reply != USER_CONFIRMED and not ID_PATTERN.fullmatch(reply) for reply in replies):
            raise RecordError('reply ids must be positive integers.')
        if resolved is not None and type(resolved) is not bool:
            raise RecordError('resolved must be true or false.')

        def change(state):
            entry = _thread_state(state, number).get(root)
            if entry is None and action is None:
                raise RecordError('thread ' + root + ' has no recorded reply.')
            entry = entry or {'reply_ids': [], 'resolved': False}
            if action is not None:
                entry.update(action=action, handled_at=handled_at or _iso(_now()))
            entry['reply_ids'] += [reply for reply in replies if reply not in entry['reply_ids']]
            if resolved is not None:
                entry['resolved'] = resolved
            if not isinstance(state.get('threads'), dict):
                state['threads'] = {}
            state['threads'][number] = dict(_section(state, 'threads', number), **{root: entry})
            return dict(entry)

        return self._mutate(change)

    def settle_threads(self, pr, threads):
        """Look for interrupted replies in the fetched threads of a pull request.
        Returns {settled: [{root, post_id}], unsettled: [{root, started_at}]}."""
        if not isinstance(threads, list):
            raise RecordError('threads must be a JSON array.')
        rows = {}
        for thread in threads:
            nodes = ((thread or {}).get('comments') or {}).get('nodes') or []
            if nodes:
                rows[str((nodes[0] or {}).get('databaseId'))] = comment_rows(nodes)
        result = {'settled': [], 'unsettled': []}
        for attempt in self.open_attempts('pr/' + _pr_number(pr), 'thread-reply'):
            post = self.settle(attempt, rows.get(attempt.get('target'), []))
            if post is None:
                result['unsettled'].append({'root': attempt.get('target'), 'started_at': attempt.get('started_at')})
            else:
                result['settled'].append({'root': attempt.get('target'), 'post_id': post['post_id']})
        return result

    def answer_thread(self, pr, root_id, answer):
        """The user's answer about the interrupted replies to a thread: posted or retry."""
        found = [a for a in self.open_attempts('pr/' + _pr_number(pr), 'thread-reply')
                 if a.get('target') == str(root_id)]
        if not found:
            raise RecordError('thread ' + str(root_id) + ' has no open attempt.')
        if answer == 'retry' and any(self._fresh(a) for a in found):
            raise RecordBusy('the attempt to reply to thread ' + str(root_id)
                             + ' started less than 30 minutes ago; it may still be posting.')
        for attempt in found:
            if answer == 'posted':
                self.settle_by_user(attempt)
            else:
                self.abandon(attempt)
        return {'answered': len(found)}

    def thread_replies(self, pr, root_id):
        """The user's own recorded replies in a thread: {comment id: hash of the posted text, or None}."""
        number, root = _pr_number(pr), str(root_id)
        entry = _section(self._state, 'threads', number).get(root)
        found = {reply: None for reply in (entry.get('reply_ids') or [])} if isinstance(entry, dict) else {}
        for post in self._state['posts'].values():
            if (post.get('item') == 'pr/' + number and post.get('surface') == 'thread-reply'
                    and post.get('target') == root):
                found[str(post.get('post_id'))] = post.get('body_sha256')
        return {reply: digest for reply, digest in found.items() if ID_PATTERN.fullmatch(str(reply))}

    def import_triage_state(self, path):
        """Take over the handled threads of a checkout's .triage-state.json, once per file.
        Entries the record already has win. Returns True when the file was imported now."""
        path = Path(os.path.abspath(path))
        if str(path) in (self._state.get('triage_imports') or []) or not path.exists():
            return False
        value = _read_json(path)
        if not isinstance(value, dict):
            raise RecordError('cannot read ' + str(path) + ': not a triage state file')
        found = {}
        for number, entry in value.items():
            comments = entry.get('comments') if isinstance(entry, dict) else None
            for root, old in (comments.items() if isinstance(comments, dict) else ()):
                if (ID_PATTERN.fullmatch(number) and ID_PATTERN.fullmatch(root) and isinstance(old, dict)
                        and _parse_time(old.get('handledAt')) and old.get('action')):
                    reply = str(old.get('ourReplyId') or '')
                    found.setdefault(number, {})[root] = {
                        'handled_at': old['handledAt'], 'action': str(old['action']),
                        'reply_ids': [reply] if ID_PATTERN.fullmatch(reply) else [], 'resolved': False}

        def change(state):
            if not isinstance(state.get('threads'), dict):
                state['threads'] = {}
            for number, threads in found.items():
                state['threads'][number] = dict(threads, **_section(state, 'threads', number))
            imports = state.get('triage_imports')
            state['triage_imports'] = (imports if isinstance(imports, list) else []) + [str(path)]
            return True

        return self._mutate(change)

    # ------------------------------------------------------------------ triage summaries

    def summary(self, pr):
        """The recorded triage summary comment of a pull request, or None."""
        entry = _section(self._state, 'summaries', _pr_number(pr))
        return dict(entry) or None

    def put_summary(self, pr, *, summary_key, comment_id, posted_at=None):
        number = _pr_number(pr)
        if not _matches(KEY_PATTERN, summary_key) or not ID_PATTERN.fullmatch(str(comment_id)):
            raise RecordError('a summary needs its SHA-256 key and a positive comment id.')
        entry = {'summary_key': summary_key, 'comment_id': str(comment_id), 'posted_at': posted_at or _iso(_now())}

        def change(state):
            if not isinstance(state.get('summaries'), dict):
                state['summaries'] = {}
            state['summaries'][number] = entry
            return dict(entry)

        return self._mutate(change)

    def find_post(self, item, surface, target, comments):
        """The post for this target, from the record or from an attempt that the comments settle;
        None when neither shows one."""
        for post in self._state['posts'].values():
            if (post.get('item'), post.get('surface'), post.get('target')) == (item, surface, target):
                return dict(post)
        for attempt in self.open_attempts(item, surface):
            post = self.settle(attempt, comments) if attempt.get('target') == target else None
            if post is not None:
                return post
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
                                      review=_read_json(args.review_file) if args.review_file else None,
                                      activity=args.activity)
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
    if args.subcommand == 'latest-review':
        return {'review': record.latest_review(args.pr)}
    if args.subcommand == 'summary':
        return {'summary': record.summary(args.pr)}
    if args.subcommand == 'put-summary':
        return record.put_summary(args.pr, summary_key=args.summary_key, comment_id=args.comment_id,
                                  posted_at=args.posted_at)
    if args.subcommand == 'settle-threads':
        return record.settle_threads(args.pr, _read_json(args.threads_file))
    if args.subcommand == 'answer-thread':
        return record.answer_thread(args.pr, args.root, args.answer)
    if args.import_file:
        try:
            record.import_triage_state(args.import_file)
        except RecordError as error:   # the replies on GitHub still show what was answered
            print('Warning: ' + str(error), file=sys.stderr)
    if args.subcommand == 'thread-state':
        return {'threads': record.thread_state(args.pr)}
    return record.put_thread(args.pr, args.root, handled_at=args.handled_at, action=args.action,
                             reply_ids=args.reply_id, resolved=True if args.resolved else None)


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
            p.add_argument('--activity')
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
    p = add('thread-state', 'the triaged threads of a pull request')
    p.add_argument('--pr', required=True)
    p.add_argument('--import-file')
    p = add('put-thread', 'record what triage did with a thread')
    p.add_argument('--pr', required=True)
    p.add_argument('--root', required=True)
    p.add_argument('--action')
    p.add_argument('--reply-id', action='append', default=[])
    p.add_argument('--handled-at')
    p.add_argument('--resolved', action='store_true')
    p.add_argument('--import-file')
    p = add('settle-threads', 'look for interrupted triage replies among fetched threads')
    p.add_argument('--pr', required=True)
    p.add_argument('--threads-file', required=True)
    p = add('answer-thread', "the user's answer about an interrupted triage reply")
    p.add_argument('--pr', required=True)
    p.add_argument('--root', required=True)
    p.add_argument('--answer', required=True, choices=('posted', 'retry'))
    p = add('summary', 'the triage summary comment of a pull request')
    p.add_argument('--pr', required=True)
    p = add('put-summary', 'record a posted triage summary comment')
    p.add_argument('--pr', required=True)
    p.add_argument('--summary-key', required=True)
    p.add_argument('--comment-id', required=True)
    p.add_argument('--posted-at')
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
