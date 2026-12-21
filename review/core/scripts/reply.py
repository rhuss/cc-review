#!/usr/bin/env python3
"""Read a conversation, check it for changes, and post one approved reply.

Deterministic half of the reply command (commands/reply.md); the assistant
drafts and the user approves, this script does everything else:

  reply.py collect TARGET [--repo owner/name] [--draft-file PATH] [--since TIME] [--unattended]
                       [--ignore-author LOGIN]...
  reply.py refresh --run-dir DIR
  reply.py post    --run-dir DIR --body-file DIR/reply.md|DIR/draft.md [--reply-to-url URL]
                   [--accept FINGERPRINT] [--ignore-author LOGIN]...
  reply.py check   --run-dir DIR [--ignore-author LOGIN]...   (diagnostic; post runs the same check)

TARGET is issue#N, pr#N, discussion#N, or the item URL (optionally with a
comment anchor). collect writes snapshot.json to a new private directory under
$TMPDIR (else /tmp), outside the invoking checkout. Every subcommand prints one
JSON line on standard output (usage errors print to standard error instead).
Thread bodies are never printed; titles and change excerpts are untrusted text.

--unattended runs the fixed unattended policy of commands/reply.md: collect
refuses it together with --draft-file, runs the unattended kill-switch gate
(posting_mode.py unattended-gate) before any thread read, and records it in the
snapshot; post then appends the disclosure line "_Source: cc-review unattended
run_" as the final line of the posted comment, after the mechanical body fixes
and only in unattended runs.

Exit codes: 0 success (collected, fresh, posted, already-posted), 1 error,
2 usage error, 3 changed since the baseline read (nothing posted), 4 the
outcome of an earlier attempt cannot be confirmed (nothing posted).

Needs network access to the GitHub API. Requires Python 3.9+ and gh.
"""

import argparse
from datetime import datetime, timedelta, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import time
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inbox import GitHub, InboxError, REPO_PATTERN, clean_text, snapshot_directory  # noqa: E402
from assessment import DASH_RULES  # noqa: E402
import local_record  # noqa: E402  (cc-review's own posts, assessments and attempts)
import posting_mode  # noqa: E402  (the run's posting mode, for the record)


class ReplyError(Exception):
    """An actionable reply failure, safe to show without a traceback."""


SECTIONS = {"issues": "issue", "pull": "pr", "discussions": "discussion"}
SURFACES = {"issue": "issue-comment", "pr": "pr-comment", "discussion": "discussion-comment"}
ANCHORS = {"issue": ("issuecomment",), "pr": ("issuecomment", "pullrequestreview"),
           "discussion": ("discussioncomment",)}
TYPE_WORDS = {"issue": "an issue", "pr": "a pull request", "discussion": "a Discussion"}
URL_SECTIONS = {"issue": "issues", "pr": "pull", "discussion": "discussions"}
MAX_NUMBER = 2 ** 31 - 1
ACCEPTED = ("Use issue#N, pr#N, discussion#N, or the item URL "
            "(.../issues/N, .../pull/N or .../discussions/N).")
# Disclosure appended to comments this run posts without a human approving the
# text (unattended runs only). Fixed wording, never configurable (spec 019 FR-012);
# defined once in posting_mode and appended by every local unattended posting path.
DISCLOSURE_LINE = posting_mode.DISCLOSURE_LINE
TRIAGE = ("Inline review comments and review threads are answered with triage, not reply. "
          "To answer the pull request conversation, use pr#N or the .../pull/N URL.")

# The dash repair never touches code or links (FR-009). The protection is
# reply-specific, so assessment.CODE_SPANS (which also guards the renderer's
# HTML escaping) stays narrow. Blocks: fences of three or more backticks or
# tildes (closed by a fence of the same character at least as long, nested
# shorter fences included) and indented code blocks. Fences may be indented
# any amount (list items) or sit in a blockquote: holding too much only keeps
# a dash, while holding too little would change code. Inline: backtick spans
# of any run length, also across a line break within a paragraph. Links:
# autolinks, bare URLs, Markdown link destinations and reference definitions.
QUOTE_PREFIX = r"((?:[ \t]*>)*)([ \t]*)"
FENCE_OPEN = re.compile(QUOTE_PREFIX + r"(`{3,}|~{3,})(.*)")
INDENTED = re.compile(r"(?: {4}|\t)")
HEADING = re.compile(r"[ ]{0,3}(?:#{1,6}(?:[ \t].*)?|(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,}))")
REFERENCE_DEFINITION = re.compile(r"^[ ]{0,3}\[([^\]\n\x00]+)\]:[ \t]*(?:<[^<>\n\x00]*>|[^\s\x00]+)", re.M)
FULL_REFERENCE = re.compile(r"\]\[[^\]\n\x00]+\]")
BACKTICKS = re.compile(r"`+")
PARAGRAPH_BREAK = re.compile(r"\n[ \t]*\n")
LINK_PATTERN = re.compile(r"<[A-Za-z][A-Za-z0-9.+-]{1,31}:[^<>\s\x00]*>"
                          r"|\b(?:https?|ftp)://[^\s<>\x00]+"
                          r"|\]\((?:<[^<>\n\x00]*>|(?:[^\s()\x00]|\([^\s()\x00]*\))*)")
HELD = re.compile(r"\x00(\d+)\x00")
HOST_PATTERN = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*"
                          r"(?::[0-9]{1,5})?")
TIME_PATTERN = re.compile(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,9}))?"
                          r"(Z|[+-]\d{2}:?\d{2})", re.I)


def _number(digits):
    if not re.fullmatch(r"[1-9]\d*", digits or "") or int(digits) > MAX_NUMBER:
        raise ReplyError("The item number must be a positive number. " + ACCEPTED)
    return int(digits)


def _shown(text):
    return clean_text(text)[:200]


def parse_target(text):
    """Return {kind, type, number} for typed references, plus host, owner, repo, anchor for URLs."""
    text = (text or "").strip()
    if re.fullmatch(r"#?\d+", text):
        raise ReplyError("A bare number is ambiguous: add a type: issue#N, pr#N or discussion#N "
                         "(or use the item URL).")
    if re.fullmatch(r"#?discussion_r\d+", text):
        raise ReplyError(TRIAGE)
    typed = re.fullmatch(r"(issue|pr|discussion)#(\d+)", text)
    if typed:
        return {"kind": "typed", "type": typed.group(1), "number": _number(typed.group(2))}
    if "://" not in text:
        raise ReplyError("Unsupported target \"" + _shown(text) + "\". " + ACCEPTED)
    return _parse_url(text)


def url_host(parts):
    """Host of a split URL, keeping a non-default port (an Enterprise server may use one)."""
    host = parts.hostname
    if host and parts.port:
        host += ":" + str(parts.port)
    return host


def _parse_url(text):
    try:
        parts = urlsplit(text)
        host = url_host(parts)
    except ValueError:
        raise ReplyError("The target URL cannot be read. " + ACCEPTED) from None
    if parts.scheme != "https" or not host:
        raise ReplyError("The target URL must be an https item URL. " + ACCEPTED)
    # The host becomes a gh argument and the API host: a plain DNS name only,
    # never user:password@ (it hides the real host) or a leading dash.
    if parts.username is not None or parts.password is not None or not HOST_PATTERN.fullmatch(host):
        raise ReplyError("The target URL must be a plain https item URL on a GitHub host. " + ACCEPTED)
    found = re.fullmatch(r"/([^/]+)/([^/]+)/(issues|pull|discussions)/([^/]+)(/.*)?", parts.path)
    if not found:
        raise ReplyError("Unsupported URL \"" + _shown(text) + "\". " + ACCEPTED)
    owner, repo, section, digits, rest = found.groups()
    if not re.fullmatch(REPO_PATTERN, owner + "/" + repo) or repo in (".", ".."):
        raise ReplyError("The URL does not name a repository as owner/name. " + ACCEPTED)
    kind = SECTIONS[section]
    rest = rest or ""
    if kind == "pr" and re.fullmatch(r"/(files|commits|changes)(/.*)?", rest):
        raise ReplyError(TRIAGE)
    if rest not in ("", "/"):
        raise ReplyError("Unsupported URL \"" + _shown(text) + "\". " + ACCEPTED)
    number = _number(digits)
    anchor = parts.fragment or None
    if anchor is not None:
        if re.fullmatch(r"discussion_r\d+|r\d+", anchor):
            raise ReplyError(TRIAGE)
        named = re.fullmatch(r"(issuecomment|pullrequestreview|discussioncomment)-[1-9]\d*", anchor)
        if not named or named.group(1) not in ANCHORS[kind]:
            raise ReplyError("Unsupported comment anchor #" + _shown(anchor) + " for " + TYPE_WORDS[kind]
                             + ". " + ACCEPTED)
    return {"kind": "url", "type": kind, "number": number, "host": host,
            "owner": owner, "repo": repo, "anchor": anchor}


def prepare_body(text):
    """Return (body, dashes_replaced, whitespace_normalized) for the text to post.

    Line endings become LF; leading blank lines and trailing whitespace are
    removed; em and en dashes outside code become plain punctuation. A single
    final newline (every written file has one) is dropped without counting.
    """
    if not isinstance(text, str):
        raise ReplyError("reply body is not text")
    if "\x00" in text:
        raise ReplyError("reply body contains a NUL character")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    plain = text[:-1] if text.endswith("\n") else text
    body = re.sub(r"\A(?:[ \t]*\n)+", "", text).rstrip()
    if not body:
        raise ReplyError("reply body is empty")
    normalized = body != plain
    held = []

    def hold(text):
        held.append(text)
        return "\x00" + str(len(held) - 1) + "\x00"

    pieces, last = [], 0
    for start, end in _code_blocks(body):
        pieces += [body[last:start], hold(body[start:end])]
        last = end
    masked = _hold_inline_code("".join(pieces) + body[last:], hold)
    labels = {match.group(1) for match in REFERENCE_DEFINITION.finditer(masked)}
    masked = REFERENCE_DEFINITION.sub(lambda match: hold(match.group(0)), masked)
    masked = FULL_REFERENCE.sub(lambda match: hold(match.group(0)), masked)
    for label in sorted(labels, key=len, reverse=True):
        # A collapsed or shortcut reference uses the label itself as its text.
        masked = re.sub(r"\[" + re.escape(label) + r"\]", lambda match: hold(match.group(0)), masked, flags=re.I)
    masked = LINK_PATTERN.sub(lambda match: hold(match.group(0)), masked)
    count = 0
    for pattern, replacement in DASH_RULES:
        masked, replaced = pattern.subn(replacement, masked)
        count += replaced
    while HELD.search(masked):
        masked = HELD.sub(lambda match: held[int(match.group(1))], masked)
    return masked.rstrip(), count, normalized


def _code_blocks(text):
    """(start, end) offsets of fenced and indented code blocks, found line by line."""
    spans, offset, fence, start = [], 0, None, 0
    can_indent, indented = True, False
    for line in text.splitlines(True):
        bare = line.rstrip("\n")
        if fence and fence[2] and re.match(QUOTE_PREFIX, bare).group(1).count(">") < fence[2]:
            # A quoted fence ends with its blockquote; this line is outside it.
            spans.append((start, offset))
            fence, can_indent = None, True
        if fence:
            char, length, quotes, indent = fence
            closing = re.fullmatch(QUOTE_PREFIX + re.escape(char) + "{" + str(length) + r",}[ \t]*", bare)
            # A fence closes only in the opener's container ("> ```" inside an unquoted block is
            # code) and indented at most three columns past the opener (deeper is code too).
            if (closing and closing.group(1).count(">") == quotes
                    and len(closing.group(2).expandtabs(4)) <= indent + 3):
                spans.append((start, offset + len(bare)))
                fence, can_indent = None, True
        else:
            opening = FENCE_OPEN.fullmatch(bare)
            if opening and not (opening.group(3)[0] == "`" and "`" in opening.group(4)):
                fence = (opening.group(3)[0], len(opening.group(3)), opening.group(1).count(">"),
                         len(opening.group(2).expandtabs(4)))
                start, indented = offset, False
            elif not bare.strip():
                can_indent = True
            elif INDENTED.match(bare) and (can_indent or indented):
                # An indented code block never interrupts a paragraph.
                spans.append((offset, offset + len(bare)))
                indented = True
            elif HEADING.fullmatch(bare):
                # A heading or thematic break is no paragraph: an indented block may follow it.
                can_indent, indented = True, False
            else:
                can_indent, indented = False, False
        offset += len(line)
    if fence:
        spans.append((start, len(text)))
    return spans


def _hold_inline_code(text, hold):
    """Hold backtick spans: a run closes at the next run of the same length within the paragraph."""
    runs = list(BACKTICKS.finditer(text))
    out, last, i = [], 0, 0
    while i < len(runs):
        opener, closer = runs[i], None
        for j in range(i + 1, len(runs)):
            if PARAGRAPH_BREAK.search(text, opener.end(), runs[j].start()):
                break
            if len(runs[j].group(0)) == len(opener.group(0)):
                closer = j
                break
        if closer is None:
            i += 1
            continue
        out += [text[last:opener.start()], hold(text[opener.start():runs[closer].end()])]
        last, i = runs[closer].end(), closer + 1
    return "".join(out) + text[last:]


def parse_time(value):
    """An aware datetime for an ISO 8601 timestamp with Z or an offset, else None."""
    if not isinstance(value, str):
        return None
    found = TIME_PATTERN.fullmatch(value.strip())
    if not found:
        return None
    year, month, day, hour, minute, second, fraction, zone = found.groups()
    try:
        if zone.upper() == "Z":
            offset = timezone.utc
        else:
            sign = -1 if zone[0] == "-" else 1
            digits = zone[1:].replace(":", "")
            # timezone() refuses offsets of 24 hours or more with ValueError.
            offset = timezone(sign * timedelta(hours=int(digits[:2]), minutes=int(digits[2:])))
        return datetime(int(year), int(month), int(day), int(hour), int(minute), int(second),
                        int((fraction or "0").ljust(6, "0")[:6]), tzinfo=offset)
    except ValueError:
        return None


def canonical_time(value):
    """The UTC form YYYY-MM-DDTHH:MM:SS[.ffffff]Z of a timestamp; other values unchanged."""
    parsed = parse_time(value)
    if parsed is None:
        return value
    parsed = parsed.astimezone(timezone.utc)
    text = parsed.strftime("%Y-%m-%dT%H:%M:%S")
    if parsed.microsecond:
        text += ".%06d" % parsed.microsecond
    return text + "Z"


def same_instant(a, b):
    """True when both timestamps name the same instant (Z and +00:00 forms are equal)."""
    if a is None or b is None:
        return a is None and b is None
    first, second = parse_time(a), parse_time(b)
    if first is None or second is None:
        return a == b
    return first == second


def later(a, b):
    """True when timestamp a is strictly after timestamp b (unknown values are never later)."""
    first, second = parse_time(a), parse_time(b)
    return first is not None and second is not None and first > second


def fingerprint(changes):
    """SHA-256 over the sorted (kind, id, at, edited_at) rows of a change list.

    edited_at makes a later edit of an already shown new comment a different
    change list, so --accept never covers text the user has not seen.
    """
    rows = sorted([str(change.get("kind") or ""), str(change.get("id") or ""),
                   str(canonical_time(change.get("at")) or ""),
                   str(canonical_time(change.get("edited_at")) or "")] for change in changes)
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode("utf-8")).hexdigest()


SNAPSHOT_PREFIX = "cc-review-reply."
SNAPSHOT_FILE = "snapshot.json"
BODY_LIMIT = 20000
COMMENT_LIMIT = 4000
EXCERPT_LIMIT = 300
CONVERSATION_WINDOW = 50
REVIEW_WINDOW = 20
DISCUSSION_WINDOW = 30
REPLY_WINDOW = 20
SEARCH_WINDOW = 50
GITHUB_BODY_LIMIT = 65536
# GitHub can still create a comment after the client gave up (gh waits 30 s), so a
# duplicate search right after an attempt proves nothing; it waits this long first.
SETTLE_SECONDS = 90
# Typed GraphQL errors that GitHub raises before it writes anything.
REFUSAL_TYPES = ("FORBIDDEN", "UNPROCESSABLE", "NOT_FOUND", "RATE_LIMITED", "INSUFFICIENT_SCOPES")
BODY_FILES = ("reply.md", "draft.md")
TIMELINE_WINDOW = 50
FIELDS = {"issue": "issue", "pr": "pullRequest", "discussion": "discussion"}
TIMELINE_TYPES = {"issue": "RENAMED_TITLE_EVENT, CLOSED_EVENT, REOPENED_EVENT",
                  "pr": "RENAMED_TITLE_EVENT, CLOSED_EVENT, REOPENED_EVENT, MERGED_EVENT"}
EVENT_KINDS = {"RenamedTitleEvent": "title-changed", "ClosedEvent": "state-changed",
               "ReopenedEvent": "state-changed", "MergedEvent": "state-changed"}
LOGIN_PATTERN = r"[A-Za-z0-9][A-Za-z0-9_-]*"
ACTOR = "{ login __typename }"
COMMENT_FIELDS = "id url createdAt lastEditedAt body author " + ACTOR + " editor " + ACTOR
PAGE_FIELDS = "totalCount pageInfo { hasPreviousPage hasNextPage }"
COMMENT_MUTATION = ("mutation ReplyComment($subjectId: ID!, $body: String!) { "
                    "addComment(input: {subjectId: $subjectId, body: $body}) { commentEdge { node { url } } } }")
DISCUSSION_MUTATION = ("mutation ReplyDiscussion($discussionId: ID!, $body: String!, $replyToId: ID) { "
                       "addDiscussionComment(input: {discussionId: $discussionId, body: $body, replyToId: $replyToId})"
                       " { comment { url } } }")


# Target resolution ---------------------------------------------------------

def resolve_query(number):
    """The integer is validated by parse_target and written into the query text (Int! arguments)."""
    number = int(number)
    return ("query ReplyResolve($owner: String!, $name: String!) { repository(owner: $owner, name: $name) { "
            "isArchived issueOrPullRequest(number: " + str(number) + ") { __typename } "
            "discussion(number: " + str(number) + ") { id } } }")


def check_repo_agreement(parsed, repo_arg):
    """A URL selects its repository; a --repo that names another one is refused."""
    if parsed["kind"] == "url" and repo_arg:
        wanted = parsed["owner"] + "/" + parsed["repo"]
        if repo_arg.lower() != wanted.lower():
            raise ReplyError("--repo " + repo_arg + " does not match the repository in the URL (" + wanted
                             + "). Drop --repo or make it match.")


def resolve_repository(github, parsed, repo_arg):
    """Run gh repo view (as inbox.collect does, but keeping a non-default port); set the API host
    from the returned URL. collect has already refused a --repo that disagrees with a URL."""
    if parsed["kind"] == "url":
        args = ["repo", "view", parsed["host"] + "/" + parsed["owner"] + "/" + parsed["repo"]]
    else:
        args = ["repo", "view"] + ([repo_arg] if repo_arg else [])
    args += ["--json", "nameWithOwner,url"]
    try:
        repo = github.call(args)
    except InboxError as exc:
        if parsed["kind"] == "typed" and not repo_arg:
            raise ReplyError("Cannot tell which repository to use here; use --repo owner/name or the item URL. "
                             + str(exc)) from exc
        raise ReplyError("Cannot resolve the repository; check the name and your access. " + str(exc)) from exc
    repository, repo_url = repo.get("nameWithOwner"), repo.get("url")
    if (not isinstance(repository, str) or not re.fullmatch(REPO_PATTERN, repository)
            or not isinstance(repo_url, str)):
        raise ReplyError("Repository metadata is incomplete; check access or use --repo owner/name.")
    try:
        parts = urlsplit(repo_url)
        host = url_host(parts)
        if parts.scheme != "https" or not host:
            raise ValueError
    except ValueError:
        raise ReplyError("Repository URL is invalid; check repository access.") from None
    if parsed["kind"] == "url":
        # The approval names the repository the comment goes to; it must be the one in the URL.
        wanted = parsed["owner"] + "/" + parsed["repo"]
        if repository.lower() != wanted.lower() or host.lower() != parsed["host"].lower():
            raise ReplyError("The URL names " + wanted + " on " + parsed["host"] + ", but GitHub resolves it to "
                             + repository + " on " + host + " (renamed or moved?). Use the item's current URL.")
    github.host = host
    return repository


def _unattended_gate(repository):
    """Stop an unattended run when the repository's kill-switch is set.

    Refusals carry the resolver's one Error: line verbatim. Fail closed: the
    gate runs before any thread read, on the repository the arguments name
    when they name one, and again on the resolved repository when it differs.
    """
    if not repository:
        return
    try:
        posting_mode.unattended_gate(repository)
    except posting_mode.PostingModeError as exc:
        raise ReplyError("Error: " + str(exc)) from exc


def _gate_repository(parsed, repo_arg):
    """The repository the arguments already name, or None when they do not."""
    if parsed["kind"] == "url":
        return parsed["owner"] + "/" + parsed["repo"]
    return repo_arg or None


def resolve_type(github, repository, parsed):
    """Confirm the item exists with the requested type; refuse a mismatch with the correct form."""
    owner, name = repository.split("/")
    number = parsed["number"]
    response = github.graphql(resolve_query(number), {"owner": owner, "name": name})
    repo = response["data"].get("repository")
    if not isinstance(repo, dict):
        raise ReplyError("Cannot read " + repository + "; check the name and your access.")
    actual = None
    item = repo.get("issueOrPullRequest")
    if isinstance(item, dict):
        actual = {"Issue": "issue", "PullRequest": "pr"}.get(item.get("__typename"))
    discussion = repo.get("discussion")
    if actual is None and isinstance(discussion, dict) and discussion.get("id"):
        actual = "discussion"
    if actual is None:
        # Issues, pull requests and Discussions share one number sequence, so the
        # other field is always NOT_FOUND; only other errors are worth reporting.
        unexpected = [clean_text(str(error.get("message", "GraphQL error")))
                      for error in response.get("errors") or [] if error.get("type") != "NOT_FOUND"]
        if unexpected:
            raise ReplyError("Cannot read #" + str(number) + " in " + repository + ": " + "; ".join(unexpected)[:400])
        raise ReplyError("No issue, pull request or Discussion #" + str(number) + " in " + repository + ".")
    if actual != parsed["type"]:
        raise ReplyError("#" + str(number) + " in " + repository + " is " + TYPE_WORDS[actual] + ", not "
                         + TYPE_WORDS[parsed["type"]] + ": use " + actual + "#" + str(number) + " or its .../"
                         + URL_SECTIONS[actual] + "/" + str(number) + " URL.")
    return actual


# Thread reading ------------------------------------------------------------

def thread_query(kind, number, timeline=False):
    """Bounded detail read; integers (number, window sizes) are part of the query text."""
    head = ("id number title url updatedAt lastEditedAt body locked activeLockReason author " + ACTOR
            + " editor " + ACTOR)
    if kind == "discussion":
        fields = (head + " closed comments(last: " + str(DISCUSSION_WINDOW) + ") { " + PAGE_FIELDS
                  + " nodes { " + COMMENT_FIELDS + " replies(last: " + str(REPLY_WINDOW) + ") { " + PAGE_FIELDS
                  + " nodes { " + COMMENT_FIELDS + " } } } }")
    else:
        fields = (head + " state comments(last: " + str(CONVERSATION_WINDOW) + ") { " + PAGE_FIELDS
                  + " nodes { " + COMMENT_FIELDS + " } }")
        if kind == "pr":
            fields += (" reviews(last: " + str(REVIEW_WINDOW) + ") { " + PAGE_FIELDS
                       + " nodes { " + COMMENT_FIELDS + " submittedAt } }")
        if timeline:
            events = " ".join("... on " + name + " { id createdAt actor " + ACTOR + " }"
                              for name in EVENT_KINDS if kind == "pr" or name != "MergedEvent")
            fields += (" timelineItems(since: $since, first: " + str(TIMELINE_WINDOW) + ", itemTypes: ["
                       + TIMELINE_TYPES[kind] + "]) { nodes { __typename " + events + " } }")
    declarations = "$owner: String!, $name: String!" + (", $since: DateTime!" if timeline else "")
    return ("query ReplyThread_" + kind + "(" + declarations + ") { viewer { login } "
            "repository(owner: $owner, name: $name) { isArchived " + FIELDS[kind]
            + "(number: " + str(int(number)) + ") { " + fields + " } } }")


def _login(actor):
    return actor.get("login") if isinstance(actor, dict) and isinstance(actor.get("login"), str) else None


def _is_bot(actor):
    login = _login(actor) or ""
    return isinstance(actor, dict) and (actor.get("__typename") == "Bot" or login.lower().endswith("[bot]"))


def _bounded(text, limit, warnings, what):
    text = clean_text(text if isinstance(text, str) else "")
    if len(text) > limit:
        warnings.append(what + " has " + format(len(text), ",") + " characters; only the first "
                        + format(limit, ",") + " were read.")
        return text[:limit]
    return text


def _fragment(url):
    try:
        return urlsplit(url).fragment if isinstance(url, str) else ""
    except ValueError:
        return ""


def _connection(value, what, warnings):
    if (not isinstance(value, dict) or not isinstance(value.get("nodes"), list)
            or not isinstance(value.get("totalCount"), int) or isinstance(value.get("totalCount"), bool)):
        raise ReplyError("GitHub returned no readable " + what + "; try again.")
    nodes = [node for node in value["nodes"] if isinstance(node, dict) and isinstance(node.get("id"), str)]
    if len(nodes) != len(value["nodes"]):
        warnings.append("Some " + what + " could not be read.")
    total = value["totalCount"]
    if total > len(nodes):
        warnings.append("Only the latest " + str(len(nodes)) + " of " + str(total) + " " + what + " were read; "
                        + str(total - len(nodes)) + " earlier " + what + " were not.")
    return nodes, total


def _entry(node, warnings, what):
    url = node.get("url") if isinstance(node.get("url"), str) else None
    return {"id": node["id"], "url": url,
            "author": _login(node.get("author")), "author_is_bot": _is_bot(node.get("author")),
            "editor": _login(node.get("editor")), "editor_is_bot": _is_bot(node.get("editor")),
            # A review summary is published when submitted, which can be long after it was started.
            "created_at": node.get("submittedAt") or node.get("createdAt"),
            "last_edited_at": node.get("lastEditedAt"),
            "body": _bounded(node.get("body"), COMMENT_LIMIT, warnings, what + " " + (url or node["id"]))}


def normalize_thread(kind, node, archived=False):
    """Bounded, cleaned view of one item read by thread_query, with its timeline events."""
    if (not isinstance(node, dict) or not isinstance(node.get("id"), str)
            or not isinstance(node.get("number"), int) or not isinstance(node.get("url"), str)):
        raise ReplyError("GitHub returned an incomplete item; try again.")
    warnings = []
    raw_body = node.get("body") if isinstance(node.get("body"), str) else ""
    if kind == "discussion":
        state = "CLOSED" if node.get("closed") else "OPEN"
    else:
        state = node.get("state") if isinstance(node.get("state"), str) else None
    body = {"text": _bounded(raw_body, BODY_LIMIT, warnings, "The opening post"),
            "author": _login(node.get("author")), "author_is_bot": _is_bot(node.get("author")),
            "editor": _login(node.get("editor")), "editor_is_bot": _is_bot(node.get("editor")),
            "last_edited_at": node.get("lastEditedAt"),
            "sha256": hashlib.sha256(raw_body.encode("utf-8")).hexdigest()}
    what = "Discussion comments" if kind == "discussion" else "conversation comments"
    nodes, comment_total = _connection(node.get("comments"), what, warnings)
    comments, replies_total = [], {}
    for raw in nodes:
        entry = _entry(raw, warnings, "Comment")
        if kind == "discussion":
            reply_nodes, reply_total = _connection(raw.get("replies"),
                                                   "replies to " + (entry["url"] or entry["id"]), warnings)
            entry["replies"] = [_entry(item, warnings, "Reply") for item in reply_nodes]
            replies_total[entry["id"]] = reply_total
        comments.append(entry)
    reviews, review_total = [], 0
    if kind == "pr":
        review_nodes, review_total = _connection(node.get("reviews"), "review summaries", warnings)
        reviews = [_entry(item, warnings, "Review summary") for item in review_nodes]
    events = []
    timeline = node.get("timelineItems")
    for item in (timeline.get("nodes") if isinstance(timeline, dict) else None) or []:
        if isinstance(item, dict) and item.get("__typename") in EVENT_KINDS:
            events.append({"kind": EVENT_KINDS[item["__typename"]], "id": item.get("id"),
                           "author": _login(item.get("actor")), "author_is_bot": _is_bot(item.get("actor")),
                           "at": item.get("createdAt")})
    return {"type": kind, "id": node["id"], "number": node["number"],
            "title": clean_text(node.get("title") if isinstance(node.get("title"), str) else ""),
            "url": node["url"], "state": state, "updated_at": node.get("updatedAt"),
            "locked": bool(node.get("locked")),
            "lock_reason": node.get("activeLockReason") if isinstance(node.get("activeLockReason"), str) else None,
            "archived": bool(archived), "body": body, "comments": comments, "reviews": reviews,
            "totals": {"comments": comment_total, "reviews": review_total, "replies_by_comment_id": replies_total},
            "events": events, "warnings": warnings}


def read_thread(github, repository, kind, number, since=None):
    """One bounded read of the item; with since, also its title and state events after that time."""
    owner, name = repository.split("/")
    timeline = since is not None and kind != "discussion"
    variables = {"owner": owner, "name": name}
    if timeline:
        variables["since"] = canonical_time(since)
    response = github.graphql(thread_query(kind, number, timeline), variables)
    data = response["data"]
    viewer = _login(data.get("viewer"))
    if not viewer or not re.fullmatch(LOGIN_PATTERN, viewer):
        raise ReplyError("Cannot identify the authenticated user; run gh auth login --hostname "
                         + str(github.host) + ".")
    repo = data.get("repository")
    node = repo.get(FIELDS[kind]) if isinstance(repo, dict) else None
    if not isinstance(node, dict):
        raise ReplyError("Cannot read " + kind + "#" + str(number) + " in " + repository
                         + "; check that it still exists and that you have access.")
    live = normalize_thread(kind, node, archived=repo.get("isArchived"))
    if live["number"] != number:
        raise ReplyError("GitHub returned a different item than requested; try again.")
    live["viewer"] = viewer
    return live


def resolve_answering(live, anchor):
    """The comment the user answers, matched by its collected URL fragment, never guessed."""
    if not anchor:
        return None, []
    discussion = live["type"] == "discussion"
    for comment in live["comments"]:
        if _fragment(comment["url"]) == anchor:
            return {"comment_id": comment["id"], "url": comment["url"],
                    "parent_id": comment["id"] if discussion else None,
                    "parent_url": comment["url"] if discussion else None}, []
        for item in comment.get("replies") or []:
            if _fragment(item["url"]) == anchor:
                return {"comment_id": item["id"], "url": item["url"], "parent_id": comment["id"],
                        "parent_url": comment["url"]}, []
    for review in live["reviews"]:
        if _fragment(review["url"]) == anchor:
            return {"comment_id": review["id"], "url": review["url"], "parent_id": None, "parent_url": None}, []
    advice = ("Choose another comment or a new top-level comment." if discussion
              else "The reply still goes to the conversation.")
    return None, ["The selected comment #" + anchor + " is not among the comments read, so it was not used. "
                  + advice]


def _cut_short(live):
    """True when the read window did not hold every comment, reply or review summary."""
    totals = live["totals"]
    return (totals["comments"] > len(live["comments"]) or totals["reviews"] > len(live["reviews"])
            or any(totals["replies_by_comment_id"].get(comment["id"], 0) > len(comment.get("replies") or [])
                   for comment in live["comments"] if "replies" in comment))


def make_baseline(live):
    known = {}
    for comment in live["comments"]:
        known[comment["id"]] = comment["last_edited_at"]
        for item in comment.get("replies") or []:
            known[item["id"]] = item["last_edited_at"]
    for review in live["reviews"]:
        known[review["id"]] = review["last_edited_at"]
    totals = live["totals"]
    truncated = _cut_short(live)
    return {"at": live["updated_at"], "title": live["title"], "body_sha256": live["body"]["sha256"],
            "body_last_edited_at": live["body"]["last_edited_at"], "state": live["state"],
            "known": known, "totals": json.loads(json.dumps(totals)), "truncated": truncated}


def build_snapshot(host, repository, live, anchor=None, since=None, ignored=()):
    answering, answer_warnings = resolve_answering(live, anchor)
    body = {key: value for key, value in live["body"].items() if key != "sha256"}
    return {
        "schema_version": 1, "host": host, "repository": repository, "viewer": live["viewer"],
        "target": {"type": live["type"], "number": live["number"], "id": live["id"], "title": live["title"],
                   "url": live["url"], "state": live["state"], "anchor": anchor, "answering": answering},
        "flags": {"locked": live["locked"], "lock_reason": live["lock_reason"], "archived": live["archived"]},
        "thread": {"body": body, "comments": live["comments"], "reviews": live["reviews"], "totals": live["totals"]},
        "bounds": {"body_characters": BODY_LIMIT, "comment_characters": COMMENT_LIMIT,
                   "conversation_comments": CONVERSATION_WINDOW, "review_summaries": REVIEW_WINDOW,
                   "discussion_comments": DISCUSSION_WINDOW, "replies_per_comment": REPLY_WINDOW},
        "baseline": make_baseline(live),
        "since": canonical_time(since) if since else None,
        "since_changes": changes_since(live, since, live["viewer"], ignored) if since else [],
        "warnings": live["warnings"] + answer_warnings,
    }


# Change detection ----------------------------------------------------------

def _excluder(viewer, ignored):
    names = {login.lower() for login in ignored or () if login}
    if viewer:
        names.add(viewer.lower())

    def excluded(login, bot):
        if bot:
            return True
        if not login:
            return False
        return login.lower().endswith("[bot]") or login.lower() in names
    return excluded


def _change(kind, entry, author, at):
    return {"kind": kind, "id": entry["id"], "url": entry["url"], "author": author, "at": at,
            "edited_at": entry.get("last_edited_at"),
            "excerpt": clean_text(entry.get("body") or "")[:EXCERPT_LIMIT]}


def _editor(entry):
    if entry.get("editor"):
        return entry["editor"], entry.get("editor_is_bot", False)
    return entry.get("author"), entry.get("author_is_bot", False)


def _sorted(changes):
    return sorted(changes, key=lambda change: (change["kind"], change.get("id") or "",
                                               str(canonical_time(change.get("at")) or "")))


def _derived(kind, live, value):
    """A title or state change without an event: no actor, identified by its new value."""
    digest = hashlib.sha256(str(value).encode("utf-8")).hexdigest()[:12]
    change = {"kind": kind, "id": live["id"] + ":" + kind + ":" + digest, "url": live["url"],
              "author": None, "at": None}
    change["title" if kind == "title-changed" else "state"] = value
    return change


def detect_changes(baseline, live, viewer, ignored):
    """Changes since the baseline read by anyone but the viewer, bots and ignored authors.

    Labels are never read, so they never count. On a cut-short read, any update
    after the baseline is also reported as "the item was updated": the item's
    update time names only the latest change, so a visible change can never
    rule out an earlier hidden one (FR-011). Discussions have no timeline, so a
    title or state change there counts whoever made it.
    """
    excluded = _excluder(viewer, ignored)
    known = baseline.get("known") or {}
    totals = baseline.get("totals") or {}
    changes = []

    def visit(entry, noun):
        if entry["id"] not in known:
            if later(baseline.get("at"), entry["created_at"]):
                return  # older than the read: it slid into the window, it is not new
            if not excluded(entry["author"], entry["author_is_bot"]):
                changes.append(_change("new-" + noun, entry, entry["author"], entry["created_at"]))
        elif not same_instant(known[entry["id"]], entry["last_edited_at"]):
            who, bot = _editor(entry)
            if not excluded(who, bot):
                kind = "edited-reply" if noun == "reply" else "edited-comment"
                changes.append(_change(kind, entry, who, entry["last_edited_at"]))

    def beyond_window(name, live_total, base_total, entries):
        visible = sum(1 for entry in entries if entry["id"] not in known)
        if base_total is not None and live_total - base_total > visible:
            changes.append({"kind": "more-than-visible", "id": live["id"] + ":" + name + ":" + str(live_total),
                            "url": live["url"], "author": None, "at": None,
                            "count": live_total - base_total - visible})

    for comment in live["comments"]:
        visit(comment, "comment")
        for item in comment.get("replies") or []:
            visit(item, "reply")
        if "replies" in comment:
            base = (totals.get("replies_by_comment_id") or {}).get(comment["id"], 0)
            beyond_window("replies:" + comment["id"], live["totals"]["replies_by_comment_id"].get(comment["id"], 0),
                          base, comment["replies"])
    for review in live["reviews"]:
        visit(review, "review")
    beyond_window("comments", live["totals"]["comments"], totals.get("comments"), live["comments"])
    if live["type"] == "pr":
        beyond_window("reviews", live["totals"]["reviews"], totals.get("reviews"), live["reviews"])
    body = live["body"]
    if (not same_instant(baseline.get("body_last_edited_at"), body["last_edited_at"])
            or (baseline.get("body_sha256") and baseline["body_sha256"] != body["sha256"])):
        who, bot = _editor(body)
        if not excluded(who, bot):
            changes.append({"kind": "body-edited", "id": live["id"], "url": live["url"], "author": who,
                            "at": body["last_edited_at"], "excerpt": body["text"][:EXCERPT_LIMIT]})
    events = [event for event in live["events"] if later(event["at"], baseline.get("at"))]
    for kind, value in (("title-changed", live["title"]), ("state-changed", live["state"])):
        own = [event for event in events if event["kind"] == kind]
        for event in own:
            if not excluded(event["author"], event["author_is_bot"]):
                change = {"kind": kind, "id": event["id"], "url": live["url"], "author": event["author"],
                          "at": event["at"]}
                change["title" if kind == "title-changed" else "state"] = value
                changes.append(change)
        previous = baseline.get("title") if kind == "title-changed" else baseline.get("state")
        if not own and value != previous:
            changes.append(_derived(kind, live, value))
    # Either read may be the cut-short one: new activity can push older comments out of the window.
    cut_short = baseline.get("truncated") or _cut_short(live)
    # A visible change never explains the update here: an earlier hidden edit may sit behind it.
    if cut_short and later(live["updated_at"], baseline.get("at")):
        # Edits and replies outside the read window are invisible; say the item was updated.
        # Its time is part of the fingerprint: a further update needs a new look (FR-011).
        changes.append({"kind": "more-than-visible", "id": live["id"] + ":updated", "url": live["url"],
                        "author": None, "at": live["updated_at"], "count": None})
    return _sorted(changes)


def changes_since(live, time, viewer, ignored):
    """Timestamp-only changes after time (the issue hand-off), with the same exclusions."""
    excluded = _excluder(viewer, ignored)
    changes = []

    def visit(entry, noun):
        if later(entry["created_at"], time):
            if not excluded(entry["author"], entry["author_is_bot"]):
                changes.append(_change("new-" + noun, entry, entry["author"], entry["created_at"]))
        elif later(entry["last_edited_at"], time):
            who, bot = _editor(entry)
            if not excluded(who, bot):
                kind = "edited-reply" if noun == "reply" else "edited-comment"
                changes.append(_change(kind, entry, who, entry["last_edited_at"]))

    for comment in live["comments"]:
        visit(comment, "comment")
        for item in comment.get("replies") or []:
            visit(item, "reply")
    for review in live["reviews"]:
        visit(review, "review")
    for name, entries, total in (("comments", live["comments"], live["totals"]["comments"]),
                                 ("reviews", live["reviews"], live["totals"]["reviews"])):
        if total > len(entries) and entries and later(entries[0]["created_at"], time):
            changes.append({"kind": "more-than-visible", "id": live["id"] + ":" + name + ":" + str(total),
                            "url": live["url"], "author": None, "at": None, "count": total - len(entries)})
    body = live["body"]
    if later(body["last_edited_at"], time):
        who, bot = _editor(body)
        if not excluded(who, bot):
            changes.append({"kind": "body-edited", "id": live["id"], "url": live["url"], "author": who,
                            "at": body["last_edited_at"], "excerpt": body["text"][:EXCERPT_LIMIT]})
    for event in live["events"]:
        if later(event["at"], time) and not excluded(event["author"], event["author_is_bot"]):
            change = {"kind": event["kind"], "id": event["id"], "url": live["url"], "author": event["author"],
                      "at": event["at"]}
            if event["kind"] == "title-changed":
                change["title"] = live["title"]
            else:
                change["state"] = live["state"]
            changes.append(change)
    # Same rule as detect_changes (FR-011, FR-026): on a cut-short read, any update
    # after the hand-off time is also "the item was updated".
    if _cut_short(live) and later(live["updated_at"], time):
        changes.append({"kind": "more-than-visible", "id": live["id"] + ":updated", "url": live["url"],
                        "author": None, "at": live["updated_at"], "count": None})
    return _sorted(changes)


# Run directory -------------------------------------------------------------

def write_private(path, data, replace=True):
    """Write bytes with mode 0600: atomically through a temporary file, or as a new file."""
    path = Path(path)
    if not replace:
        try:
            with os.fdopen(os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as handle:
                handle.write(data)
        except OSError as exc:
            raise ReplyError("Cannot write " + path.name + ": " + clean_text(str(exc))) from exc
        return path
    try:
        handle, temporary = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp", dir=str(path.parent))
    except OSError as exc:
        raise ReplyError("Cannot write " + path.name + ": " + clean_text(str(exc))) from exc
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        os.replace(temporary, str(path))
    except BaseException as exc:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        if isinstance(exc, OSError):
            raise ReplyError("Cannot write " + path.name + ": " + clean_text(str(exc))) from exc
        raise
    return path


def write_json(path, value):
    return write_private(path, (json.dumps(value, ensure_ascii=True, indent=2) + "\n").encode("utf-8"))


def load_run(path):
    """The run directory and its snapshot, trusted only when this user's private (0700) directory."""
    run_dir = Path(path)
    try:
        info = os.lstat(str(run_dir))
    except OSError:
        info = None
    if (not run_dir.name.startswith(SNAPSHOT_PREFIX) or info is None or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise ReplyError("--run-dir must be the private directory reply.py collect created.")
    if (run_dir / SNAPSHOT_FILE).is_symlink():
        raise ReplyError("The run directory holds an unknown snapshot; collect again.")
    try:
        snapshot = json.loads((run_dir / SNAPSHOT_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ReplyError("Cannot read snapshot.json in the run directory; collect again.") from exc
    if (not isinstance(snapshot, dict) or snapshot.get("schema_version") != 1
            or not isinstance(snapshot.get("host"), str) or not HOST_PATTERN.fullmatch(snapshot["host"])):
        raise ReplyError("The run directory holds an unknown snapshot; collect again.")
    return run_dir, snapshot


def summary(run_dir, snapshot):
    target, draft = snapshot["target"], run_dir / "draft.md"
    return {"status": "collected", "run_dir": str(run_dir), "snapshot": str(run_dir / SNAPSHOT_FILE),
            "repository": snapshot["repository"], "type": target["type"], "number": target["number"],
            "title": target["title"], "url": target["url"],
            "answering": (target.get("answering") or {}).get("url"),
            "locked": snapshot["flags"]["locked"], "archived": snapshot["flags"]["archived"],
            "warnings": len(snapshot["warnings"]), "since_changes": len(snapshot["since_changes"]),
            "draft": str(draft) if draft.exists() else None}


# Subcommands ---------------------------------------------------------------

def collect(args, github):
    parsed = parse_target(args.target)
    draft = None
    if args.draft_file is not None:
        try:
            draft = Path(args.draft_file).read_bytes()
        except OSError as exc:
            raise ReplyError("Cannot read the draft file: " + clean_text(str(exc))) from exc
    check_repo_agreement(parsed, args.repo)
    named_repo = _gate_repository(parsed, args.repo)
    if args.unattended:
        # Before any network call, whenever the arguments already name the repository.
        _unattended_gate(named_repo)
    try:
        run_dir = Path(snapshot_directory(SNAPSHOT_PREFIX))
    except InboxError as exc:
        raise ReplyError(str(exc)) from exc
    try:
        repository = resolve_repository(github, parsed, args.repo)
        if args.unattended and (not named_repo or repository.lower() != named_repo.lower()):
            # Typed target without --repo, or a renamed repository: gate on the
            # canonical repository, still before any thread read.
            _unattended_gate(repository)
        kind = resolve_type(github, repository, parsed)
        live = read_thread(github, repository, kind, parsed["number"], since=args.since)
        snapshot = build_snapshot(github.host, repository, live, anchor=parsed.get("anchor"),
                                  since=args.since, ignored=args.ignore_author)
        snapshot["posting_flag"] = "markers" if args.markers else ("marker-free" if args.no_markers else None)
        snapshot["unattended"] = bool(args.unattended)
        write_json(run_dir / SNAPSHOT_FILE, snapshot)
        if draft is not None:
            write_private(run_dir / "draft.md", draft, replace=False)
        if args.assessment_file is not None:
            try:
                handed = Path(args.assessment_file).read_bytes()
            except OSError as exc:
                raise ReplyError("Cannot read the assessment file: " + clean_text(str(exc))) from exc
            write_private(run_dir / "assessment.json", handed, replace=False)
    except BaseException:
        shutil.rmtree(str(run_dir), ignore_errors=True)
        raise
    return 0, summary(run_dir, snapshot)


def refresh(args, github):
    run_dir, snapshot = load_run(args.run_dir)
    github.host = snapshot["host"]
    target = snapshot["target"]
    live = read_thread(github, snapshot["repository"], target["type"], target["number"])
    if live["id"] != target["id"]:
        raise ReplyError("The item is not the one read before; start reply again.")
    fresh = build_snapshot(snapshot["host"], snapshot["repository"], live, anchor=target.get("anchor"))
    # Run-scoped fields survive the rebuild; keep the list in one place with collect's.
    fresh["posting_flag"] = snapshot.get("posting_flag")
    fresh["unattended"] = bool(snapshot.get("unattended"))
    write_json(run_dir / SNAPSHOT_FILE, fresh)
    return 0, summary(run_dir, fresh)


def live_changes(github, snapshot, ignored):
    github.host = snapshot["host"]
    target = snapshot["target"]
    live = read_thread(github, snapshot["repository"], target["type"], target["number"],
                       since=snapshot["baseline"]["at"])
    if live["id"] != target["id"]:
        raise ReplyError("The item is not the one read before; start reply again.")
    if live["viewer"].lower() != str(snapshot["viewer"]).lower():
        raise ReplyError("The authenticated GitHub user changed since the thread was read; start reply again.")
    return detect_changes(snapshot["baseline"], live, snapshot["viewer"], ignored), live


def check(args, github):
    _, snapshot = load_run(args.run_dir)
    changes, _ = live_changes(github, snapshot, args.ignore_author)
    if changes:
        return 3, {"status": "changed", "changes": changes, "fingerprint": fingerprint(changes)}
    return 0, {"status": "fresh"}


def resolve_parent(snapshot, url):
    """Top-level Discussion comment id for a collected top-level or nested reply URL."""
    target = snapshot.get("target") or {}
    if target.get("type") != "discussion":
        raise ReplyError("--reply-to-url applies only to Discussions; issue and pull request replies "
                         "go to the conversation.")
    try:
        parts = urlsplit(url or "")
        base = urlsplit(target.get("url") or "")
    except ValueError:
        raise ReplyError("--reply-to-url is not a readable URL.") from None
    if (parts.hostname != base.hostname or parts.path.rstrip("/") != base.path.rstrip("/")
            or not re.fullmatch(r"discussioncomment-[1-9]\d*", parts.fragment or "")):
        raise ReplyError("--reply-to-url must be a comment URL of this Discussion, ending in #discussioncomment-N.")
    for comment in (snapshot.get("thread") or {}).get("comments") or []:
        if _fragment(comment.get("url")) == parts.fragment:
            return comment["id"]
        for item in comment.get("replies") or []:
            if _fragment(item.get("url")) == parts.fragment:
                return comment["id"]
    raise ReplyError("The comment #" + parts.fragment + " is not among the comments read for this Discussion; "
                     "choose a collected comment or post a new top-level comment.")


def search_comments(github, snapshot, node_id, connection):
    """The newest comments of an item (or the replies of a thread) for duplicate settling."""
    nodes = " { nodes { id url createdAt body author { login } } }"
    window = "(last: " + str(SEARCH_WINDOW) + ")"
    query = ("query ReplyDuplicateSearch($id: ID!) { node(id: $id) { __typename"
             " ... on Issue { comments" + window + nodes + " }"
             " ... on PullRequest { comments" + window + nodes + " }"
             " ... on Discussion { comments" + window + nodes + " }"
             " ... on DiscussionComment { replies" + window + nodes + " } } }")
    response = github.graphql(query, {"id": node_id})
    node = response["data"].get("node")
    found = (node.get(connection) or {}).get("nodes") if isinstance(node, dict) else None
    if not isinstance(found, list):
        raise ReplyError("GitHub returned no readable comments")
    return found


def find_duplicate(github, snapshot, attempt):
    """URL of the comment an earlier attempt created, or None when it created none.

    A match is a comment by the viewer with the attempted body hash that did not
    exist before the attempt: not among the ids read right before it and not
    created before the item's last update then. When the search window may not
    reach back to the attempt, it raises instead of answering None (FR-016).
    """
    reply_to = attempt.get("reply_to_id")
    node_id = reply_to or attempt.get("target_id")
    if not isinstance(node_id, str) or not isinstance(attempt.get("body_sha256"), str):
        raise ReplyError("the record of the earlier attempt is unreadable")
    before = attempt.get("item_updated_at_before")
    existing = set(attempt.get("existing_ids") or [])
    connection = "replies" if reply_to else "comments"
    found = search_comments(github, snapshot, node_id, connection)
    viewer = str(snapshot.get("viewer") or "").lower()
    for item in reversed(found):
        if not isinstance(item, dict) or not isinstance(item.get("body"), str):
            continue
        if (_login(item.get("author")) or "").lower() != viewer:
            continue
        if item.get("id") in existing or later(before, item.get("createdAt")):
            continue  # it existed before the attempt: an identical older comment is no proof
        text = item["body"]
        for candidate in (text, text.replace("\r\n", "\n").strip()):
            if hashlib.sha256(candidate.encode("utf-8")).hexdigest() == attempt["body_sha256"]:
                return item.get("url") if isinstance(item.get("url"), str) else snapshot["target"]["url"]
    if len(found) >= SEARCH_WINDOW:
        oldest = found[0].get("createdAt") if isinstance(found[0], dict) else None
        if parse_time(oldest) is None or parse_time(before) is None or later(oldest, before):
            raise ReplyError("more comments arrived since the attempt than the check can read")
    return None


def send(github, target, body, reply_to):
    """Exactly one mutation; variables travel as raw -f strings, so @ and = stay verbatim."""
    if target["type"] == "discussion":
        variables = {"discussionId": target["id"], "body": body}
        if reply_to:
            variables["replyToId"] = reply_to
        data = github.graphql(DISCUSSION_MUTATION, variables)["data"]
        comment = (data.get("addDiscussionComment") or {}).get("comment")
    else:
        data = github.graphql(COMMENT_MUTATION, {"subjectId": target["id"], "body": body})["data"]
        comment = (((data.get("addComment") or {}).get("commentEdge")) or {}).get("node")
    url = comment.get("url") if isinstance(comment, dict) else None
    return url if isinstance(url, str) else None


def post(args, github):
    """Post under a per-run lock, so overlapping calls can never send two comments."""
    run_dir, snapshot = load_run(args.run_dir)
    handle = os.open(str(run_dir / ".post.lock"), os.O_WRONLY | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return 4, {"status": "busy", "item_url": snapshot["target"]["url"],
                       "message": "Another post for this run is still running, so its outcome is not known yet. "
                                  "Do not clean up; run the identical post again once it has ended."}
        return _post(args, github, run_dir, snapshot)
    finally:
        os.close(handle)


def _record_of(snapshot):
    """The local record for this thread's repository and the viewer, or None (warning rides along)."""
    host = str(snapshot.get("host") or "github.com")
    repository = str(snapshot.get("repository") or "")
    viewer = str(snapshot.get("viewer") or "")
    try:
        return local_record.open_record(host, repository, viewer)
    except local_record.RecordError:
        return None


def _record_target(snapshot):
    target = snapshot["target"]
    return "%s/%s" % (target["type"], target["number"]), SURFACES.get(target["type"])


def _record_mode(snapshot):
    """The run's posting mode, resolved exactly like the command's header step."""
    try:
        return posting_mode.resolve(str(snapshot.get("repository") or ""), "reply",
                                    flag=snapshot.get("posting_flag"))["mode"]
    except (posting_mode.PostingModeError, OSError, ValueError):
        return "marker-free"


def _settle_comments(nodes):
    return [{"id": item.get("id"), "url": item.get("url"),
             "author": _login(item.get("author")), "createdAt": item.get("createdAt"),
             "body": item.get("body")}
            for item in nodes if isinstance(item, dict)]


def _with_record_warning(result, record):
    if record is not None and record.warning:
        result.setdefault("warning", record.warning)
    return result


def _post(args, github, run_dir, snapshot):
    target = snapshot["target"]
    posted_path, attempt_path = run_dir / "posted.json", run_dir / "attempt.json"
    if posted_path.exists():
        try:
            posted = json.loads(posted_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            posted = {}
        posted = posted if isinstance(posted, dict) else {}
        result = {"status": "already-posted", "url": posted.get("url") or target["url"],
                  "message": "This run already posted its reply; nothing was sent again."}
        for key in ("dashes_replaced", "whitespace_normalized", "earlier_text"):
            if key in posted:
                result[key] = posted[key]
        if posted.get("earlier_text"):
            result["message"] = "This run already posted an earlier version of the reply; nothing was sent again."
        if (run_dir / "posted.md").exists():
            result["posted_file"] = str(run_dir / "posted.md")
        return 0, result
    body_path = Path(args.body_file)
    # Only the approved text in the run directory can be posted: the name, the directory,
    # and the entry itself (no symlink) are checked, never what a link points to.
    if (body_path.name not in BODY_FILES or body_path.parent.resolve() != run_dir.resolve()
            or (run_dir / body_path.name).is_symlink()):
        raise ReplyError("--body-file must be reply.md or draft.md in the run directory.")
    body_path = run_dir / body_path.name
    try:
        text = body_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ReplyError("Cannot read the body file: " + clean_text(str(exc))) from exc
    body, dashes, normalized = prepare_body(text)
    if snapshot.get("unattended"):
        if not posting_mode.disclosure_safe(body):
            # Fail closed: the appended line would not render (an unclosed code fence
            # or an unbalanced HTML comment); an unattended post must not go out hidden.
            raise ReplyError("The draft would hide the disclosure line (an unclosed code fence or an "
                             "unbalanced HTML comment); nothing was posted. Close it and post again.")
        # Disclosure for a comment posted without a human approving the text: appended
        # here, after the mechanical fixes and never in the draft, as the final line,
        # separated by a blank line. Interactive posts never carry it.
        body = body + "\n\n" + DISCLOSURE_LINE
    if len(body) > GITHUB_BODY_LIMIT:
        raise ReplyError("The reply has " + format(len(body), ",") + " characters; GitHub accepts at most "
                         + format(GITHUB_BODY_LIMIT, ",") + ". Shorten it.")
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    # Duplicate and attempt matching spans posting modes: an unattended post carries
    # the disclosure line, an interactive post of the same text does not, so each
    # mode also matches the other mode's recorded form of the same body.
    if snapshot.get("unattended") and body.endswith("\n\n" + DISCLOSURE_LINE):
        dedup_variants = (body, body[:-(len(DISCLOSURE_LINE) + 2)])
    elif not snapshot.get("unattended"):
        dedup_variants = (body, body + "\n\n" + DISCLOSURE_LINE)
    else:
        dedup_variants = (body,)
    reply_to = resolve_parent(snapshot, args.reply_to_url) if args.reply_to_url else None
    github.host = snapshot["host"]
    record = _record_of(snapshot)
    item_id, surface = _record_target(snapshot)
    mode = _record_mode(snapshot)
    body_hashes = set()
    if surface is not None:
        for candidate in dedup_variants:
            body_hashes.add(hashlib.sha256(local_record.normalize(candidate).encode("utf-8")).hexdigest())
        # record_hash stays the hash of the body this run sends (what record.begin
        # stores, and what the finish and abandon filters below match); body_hashes
        # widens attempt matching across posting modes.
        record_hash = hashlib.sha256(local_record.normalize(body).encode("utf-8")).hexdigest()
    else:
        record_hash = None
    if record is not None and surface is not None:
        # A post of exactly this body on this item, recorded on this machine: never send again (FR-010).
        found_post = None
        for candidate in dedup_variants:
            found_post = record.posted(item_id, surface, candidate)
            if found_post is not None:
                break
        if found_post is not None:
            return 0, _with_record_warning(
                {"status": "already-posted", "url": found_post.get("url") or target["url"],
                 "message": "This reply was already posted on this item by an earlier cc-review run "
                            "on this machine; nothing was sent again."}, record)
    open_attempt = None
    if record is not None and surface is not None:
        attempts = record.open_attempts(item_id, surface)
        if snapshot.get("unattended"):
            # An overlapping run's in-flight attempt on this item (any body text) must
            # never let this run post a second answer: settle it, and fail closed when
            # nothing confirms it.
            foreign = [a for a in attempts if a.get("body_sha256") not in body_hashes]
            if foreign:
                newest = sorted(foreign, key=lambda a: str(a.get("started_at") or ""), reverse=True)[0]
                nodes = search_comments(github, snapshot, reply_to or target["id"],
                                        "replies" if reply_to else "comments")
                settled = record.settle(newest, _settle_comments(nodes))
                if settled is not None:
                    return 0, _with_record_warning(
                        {"status": "already-posted", "url": settled.get("url") or target["url"],
                         "message": "Another cc-review run already posted a reply on this item; "
                                    "nothing was sent again."}, record)
                return 4, _with_record_warning(
                    {"status": "unsettled", "item_url": target["url"], "started_at": newest.get("started_at"),
                     "message": "Another cc-review run has an open attempt to reply on this item, and it "
                                "cannot be confirmed. Nothing was sent. Check the item before posting."},
                    record)
        matches = [a for a in attempts if a.get("body_sha256") in body_hashes]
        if matches:
            open_attempt = sorted(matches, key=lambda a: str(a.get("started_at") or ""), reverse=True)[0]
    if open_attempt is not None and not attempt_path.exists():
        # An earlier run left the attempt open (its run directory may be gone): settle it with the
        # item's comments, and when nothing confirms it, the caller answers the question (FR-010).
        nodes = search_comments(github, snapshot, reply_to or target["id"],
                                "replies" if reply_to else "comments")
        settled = record.settle(open_attempt, _settle_comments(nodes))
        if settled is not None:
            return 0, _with_record_warning(
                {"status": "already-posted", "url": settled.get("url") or target["url"],
                 "message": "An earlier attempt had posted the reply; nothing was sent again.",
                 "dashes_replaced": dashes, "whitespace_normalized": normalized}, record)
        if args.earlier_attempt == "posted":
            record.settle_by_user(open_attempt)
            return 0, _with_record_warning(
                {"status": "already-posted", "url": target["url"],
                 "message": "The earlier attempt was confirmed as posted; nothing was sent again."},
                record)
        if args.earlier_attempt != "retry":
            return 4, _with_record_warning(
                {"status": "unsettled", "item_url": target["url"], "started_at": open_attempt.get("started_at"),
                 "message": "An earlier attempt to post this reply may have gone through, but no matching "
                            "comment was found. Nothing was sent. Check the item, then answer the question "
                            "this run asked."}, record)
        record.retry(open_attempt)
    if attempt_path.exists():
        try:
            attempt = json.loads(attempt_path.read_text(encoding="utf-8"))
            if not isinstance(attempt, dict):
                raise ReplyError("the record of the earlier attempt is unreadable")
            started = attempt.get("started_at")
            waited = time.time() - started if isinstance(started, (int, float)) else SETTLE_SECONDS
            if 0 <= waited < SETTLE_SECONDS:
                wait = int(SETTLE_SECONDS - waited) + 1
                return 4, {"status": "pending", "item_url": target["url"], "seconds": wait,
                           "message": "The earlier attempt was sent " + str(int(waited)) + " seconds ago, and "
                                      "GitHub may still be creating the comment. Nothing was sent now. Wait "
                                      + str(wait) + " seconds, then run the identical post again."}
            found = find_duplicate(github, snapshot, attempt)
        except (InboxError, ReplyError, OSError, ValueError) as exc:
            return 4, {"status": "unknown", "item_url": target["url"],
                       "message": "An earlier attempt to post may have succeeded, and it cannot be checked now ("
                                  + clean_text(str(exc)) + "). Open the item and check before posting again."}
        if found:
            record = {"url": found, "body_sha256": attempt["body_sha256"]}
            result = {"status": "already-posted", "url": found,
                      "message": "The earlier attempt had posted the reply; nothing was sent again."}
            if (run_dir / "posted.md").exists():
                result["posted_file"] = str(run_dir / "posted.md")  # the text that attempt sent
            if digest == attempt["body_sha256"]:
                record.update(dashes_replaced=dashes, whitespace_normalized=normalized)
                result.update(dashes_replaced=dashes, whitespace_normalized=normalized)
            else:
                record["earlier_text"] = result["earlier_text"] = True
                result["message"] = ("The earlier attempt had posted an earlier version of the reply; "
                                     "nothing was sent again.")
            try:
                write_json(posted_path, record)
            except ReplyError as exc:
                result["warning"] = ("The earlier comment exists, but the run directory could not record it ("
                                     + str(exc) + "). Do not post again.")
            return 0, result
    changes, live = live_changes(github, snapshot, args.ignore_author)
    if changes and args.accept != fingerprint(changes):
        return 3, {"status": "changed", "changes": changes, "fingerprint": fingerprint(changes)}
    posted_file = write_private(run_dir / "posted.md", body.encode("utf-8"))
    if reply_to:
        parent = next((comment for comment in live["comments"] if comment["id"] == reply_to), None) or {}
        existing = [item["id"] for item in parent.get("replies") or []]
    else:
        existing = [comment["id"] for comment in live["comments"]]
    write_json(attempt_path, {"body_sha256": digest, "target_id": target["id"], "reply_to_id": reply_to,
                              "item_updated_at_before": live["updated_at"], "existing_ids": existing,
                              "started_at": time.time()})
    if record is not None and surface is not None and open_attempt is None:
        # The attempt is written before the network call; retry refreshed an open one already.
        try:
            record.begin(item_id, surface, body, target=reply_to, command="reply",
                         run_id=run_dir.name, mode=mode)
        except local_record.RecordBusy as exc:
            raise ReplyError("Another cc-review run is posting this reply: " + str(exc)) from exc
        except local_record.RecordError:
            pass
    try:
        url = send(github, target, body, reply_to)
    except InboxError as exc:
        errors = getattr(exc, "graphql_errors", None)
        if errors and all(isinstance(error, dict) and error.get("type") in REFUSAL_TYPES for error in errors):
            # GitHub answered and refused (locked, archived, no permission): nothing exists to find.
            for path in (attempt_path, posted_file):
                try:
                    path.unlink()
                except OSError:
                    pass
            if record is not None and surface is not None:
                for stale in [a for a in record.open_attempts(item_id, surface)
                              if a.get("body_sha256") == record_hash]:
                    try:
                        record.abandon(stale)
                    except local_record.RecordError:
                        pass
            reasons = "; ".join(clean_text(str(error.get("message") or error["type"])) for error in errors)
            raise ReplyError("GitHub refused the comment: " + reasons[:400] + " Nothing was posted.") from exc
        raise ReplyError("Posting failed: " + str(exc) + " Nothing was retried. If the request reached GitHub, "
                         "the outcome is unknown: the next attempt first checks whether the comment exists.") from exc
    if url is None:
        # An answer without the new comment proves nothing; keep attempt.json so a retry checks first.
        raise ReplyError("GitHub's answer did not include the new comment, so the outcome is unknown. Nothing "
                         "was retried: the next attempt first checks whether the comment exists.")
    result = {"status": "posted", "url": url, "dashes_replaced": dashes,
              "whitespace_normalized": normalized, "posted_file": str(posted_file)}
    if record is not None and surface is not None:
        try:
            opens = [a for a in record.open_attempts(item_id, surface)
                     if a.get("body_sha256") == record_hash]
            if opens:
                record.finish(opens[0], post_id=url, url=url)
            assessment_path = run_dir / "assessment.json"
            if assessment_path.exists():
                try:
                    handed = json.loads(assessment_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    handed = None
                if isinstance(handed, dict) and isinstance(handed.get("assessment"), dict):
                    record.put_assessment(target["number"], handed["assessment"],
                                          label=handed.get("label"), fingerprint=handed.get("fingerprint"),
                                          comment_url=url, command="reply", run_id=run_dir.name, mode=mode)
        except local_record.RecordError:
            pass
    try:
        write_json(posted_path, {"url": url, "body_sha256": digest, "dashes_replaced": dashes,
                                 "whitespace_normalized": normalized})
    except ReplyError as exc:
        result["warning"] = ("The comment was posted, but the run directory could not record it ("
                             + str(exc) + "). Do not post again.")
    return 0, _with_record_warning(result, record)


COMMANDS = {"collect": collect, "refresh": refresh, "check": check, "post": post}


def parse_args(argv):
    parser = argparse.ArgumentParser(prog="reply.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", metavar="{collect,refresh,check,post}")
    commands.required = True

    def ignore(sub):
        sub.add_argument("--ignore-author", action="append", default=[], metavar="LOGIN",
                         help="treat this login like a bot for the change check (repeatable)")

    sub = commands.add_parser("collect", help="read the thread into a new private run directory")
    sub.add_argument("target", help="issue#N, pr#N, discussion#N, or the item URL")
    sub.add_argument("--repo", help="repository for typed references (owner/name)")
    sub.add_argument("--draft-file", help="start from this draft; copied to draft.md byte for byte")
    sub.add_argument("--since", help="also report changes after this time (ISO 8601 with a time zone)")
    sub.add_argument("--assessment-file",
                     help="assessment handed over from the issue command; recorded in the local record after posting")
    sub.add_argument("--markers", action="store_true",
                     help="posting mode flag of the invocation; reply.py itself ignores it")
    sub.add_argument("--no-markers", action="store_true",
                     help="posting mode flag of the invocation; reply.py itself ignores it")
    sub.add_argument("--unattended", action="store_true",
                     help="run the fixed unattended policy: kill-switch gate before any read,"
                          " disclosure line on the posted comment; excludes --draft-file")
    ignore(sub)
    for name, text in (("refresh", "read the thread again and replace the baseline"),
                       ("check", "diagnostic: compare the live thread with the baseline; never writes")):
        sub = commands.add_parser(name, help=text)
        sub.add_argument("--run-dir", required=True)
        if name == "check":
            ignore(sub)
    sub = commands.add_parser("post", help="post the approved body as exactly one comment")
    sub.add_argument("--run-dir", required=True)
    sub.add_argument("--body-file", required=True)
    sub.add_argument("--reply-to-url", help="Discussion comment to thread under (nested replies use their parent)")
    sub.add_argument("--accept", metavar="FINGERPRINT", help="post despite exactly these shown changes")
    sub.add_argument("--earlier-attempt", choices=("posted", "retry"),
                     help="the user's answer to the unsettled-attempt question (FR-010)")
    ignore(sub)
    args = parser.parse_args(argv)
    if getattr(args, "markers", False) and getattr(args, "no_markers", False):
        parser.error("use either --markers or --no-markers, not both.")
    if getattr(args, "unattended", False) and getattr(args, "draft_file", None) is not None:
        parser.error("--unattended and --draft-file exclude each other: the draft comes from the thread alone.")
    if getattr(args, "repo", None) is not None and (not re.fullmatch(REPO_PATTERN, args.repo)
                                                     or args.repo.split("/")[1] in (".", "..")):
        parser.error("--repo must be owner/name")
    if getattr(args, "since", None) is not None and parse_time(args.since) is None:
        parser.error("--since must be an ISO 8601 time with a time zone, for example 2026-11-28T09:00:00Z")
    if getattr(args, "accept", None) is not None and not re.fullmatch(r"[0-9a-f]{64}", args.accept):
        parser.error("--accept takes the fingerprint printed by check or post")
    args.ignore_author = [login.strip() for login in getattr(args, "ignore_author", []) if login.strip()]
    for login in args.ignore_author:
        if not re.fullmatch(LOGIN_PATTERN + r"(?:\[bot\])?", login):
            parser.error("--ignore-author takes a GitHub login, not " + json.dumps(login))
    return args


def main(argv=None):
    args = parse_args(argv)
    try:
        code, result = COMMANDS[args.command](args, GitHub())
    except (ReplyError, InboxError) as exc:
        code, result = 1, {"status": "error", "message": clean_text(str(exc))}
    except Exception as exc:  # never a traceback; the message names the failure
        code, result = 1, {"status": "error",
                           "message": "Unexpected failure (" + type(exc).__name__ + "): " + clean_text(str(exc))[:300]}
    print(json.dumps(result, ensure_ascii=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
