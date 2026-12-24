#!/usr/bin/env python3
"""Collect a read-only, bounded repository inbox snapshot using authenticated gh.

The snapshot is written to snapshot.json in a new private directory under
$TMPDIR (else /tmp), outside the invoking checkout. Standard output carries
only a one-line JSON summary naming that file, never the snapshot itself.
Needs network access to the GitHub API.

Contextual assessment uses commands/inbox.md; PR action eligibility is shared.
The --auto and --unattended run-mode flags are echoed in the summary (both given:
unattended); the command flow decides the behavior.
Requires Python 3.9+ and gh; reviewer state is read without creating any paths.
"""

import argparse
from datetime import date, datetime, timedelta, timezone
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unicodedata
from urllib.parse import urlsplit

from pr_actions import add_recorded_reviews, normalize_pr, assess_pr
from reviewer_activity import load_activity, recorded_reviews
import posting_mode


TYPES = ("pr", "issue", "discussion")
DETAIL_COLLECTION_TIMEOUT_SECONDS = 120
LABELS_PER_ITEM = 20
LABEL_EVENTS_PER_ITEM = 20
LINKED_ISSUES_PER_PR = 10
REPOSITORY_LABELS_PER_PAGE = 100
REPOSITORY_LABEL_PAGES = 5
LABEL_FIELDS = ("labels", "labelEvents", "linkedIssues")
DECISIVE_WINDOW_RULE = (
    "Texts by people that decide who acts next are kept whole: every comment, reply and review text the user wrote,"
    " the conversation from the user's latest comment on (all of it, with the description, when the user never"
    " commented), and unresolved review threads the user wrote in. Bot text and everything else keep the"
    " character limits, a description the user wrote and then commented on included.")
PERMISSIONS = ("ADMIN", "MAINTAIN", "WRITE", "TRIAGE", "MODERATE", "READ")
# GitHub still answers with deprecated aliases on some hosts.
PERMISSION_ALIASES = {"TRIAGE_PLUS": "MODERATE"}
REPO_PATTERN = r"[A-Za-z0-9][A-Za-z0-9_-]*/[A-Za-z0-9_.-]+"
REASONS = {
    "pr": {"authored": "author", "assigned": "assignee", "mentioned": "mentions",
           "commented": "commenter", "reviewed": "reviewed-by", "review_requested": "review-requested",
           "team_review_requested": "team-review-requested-user"},
    "issue": {"authored": "author", "assigned": "assignee", "mentioned": "mentions", "commented": "commenter"},
    # Discussion search returns no matches for mentions: (and involves: covers only
    # author and commenter), so mentions are a known coverage limit.
    "discussion": {"authored": "author", "commented": "commenter"},
}
KNOWN_LIMITS = {
    "discussion": "Discussions where you were only @-mentioned are not discovered; "
                  "GitHub Discussion search does not support mentions.",
}
TYPENAMES = {"pr": "PullRequest", "issue": "Issue", "discussion": "Discussion"}
SNAPSHOT_PREFIX = "cc-review-inbox."
SNAPSHOT_FILE = "snapshot.json"
STALE_SNAPSHOT_SECONDS = 12 * 3600
NETWORK_FAILURE = re.compile(r"error connecting to|could not resolve host|no such host|dial tcp"
                             r"|connection refused|network is unreachable", re.I)
NETWORK_HINT = (" GitHub was unreachable. If this runs in a sandbox without network access,"
                " rerun the same command unchanged with network permission.")


class InboxError(Exception):
    """An actionable collection failure, safe to show without a traceback."""


def clean_text(value):
    """Keep readable text and line breaks while removing terminal/display controls."""
    value = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", value)
    return "".join(c for c in value if c in "\n\t" or unicodedata.category(c) not in ("Cc", "Cf"))


def gh_failure(stderr, fallback):
    """Shortened gh error text, with a sandbox hint when the network was unreachable."""
    message = clean_text(stderr or "").strip()[:400] or fallback
    if NETWORK_FAILURE.search(message):
        message += NETWORK_HINT
    return message


def checkout_root():
    try:
        result = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True,
                                text=True, timeout=5, check=False)
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        return None
    root = result.stdout.strip()
    return os.path.realpath(root) if not result.returncode and root else None


def sweep_stale_snapshots(base, prefix):
    """Reclaim snapshot dirs orphaned by earlier runs that ended before their clean-up.

    A tour can span several turns, so clean-up is not always reached (an error
    mid-report, an abandoned tour, a fresh shell that lost the path).
    """
    cutoff = time.time() - STALE_SNAPSHOT_SECONDS
    try:
        names = os.listdir(base)
    except OSError:
        return
    for name in names:
        if not name.startswith(prefix):
            continue
        path = os.path.join(base, name)
        try:
            info = os.lstat(path)
            if stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and info.st_mtime < cutoff:
                shutil.rmtree(path)
        except OSError:
            continue


def snapshot_directory(prefix):
    """Create a private (0700) directory under $TMPDIR or /tmp, outside the invoking checkout."""
    base = os.path.realpath(os.environ.get("TMPDIR") or "/tmp")
    if not os.path.isdir(base):
        raise InboxError("Cannot resolve the temporary directory.")
    root = checkout_root()
    if root and (base == root or base.startswith(root.rstrip(os.sep) + os.sep)):
        raise InboxError("TMPDIR must be outside the invoking checkout.")
    sweep_stale_snapshots(base, prefix)
    try:
        return tempfile.mkdtemp(prefix=prefix, dir=base)
    except OSError as exc:
        raise InboxError("Cannot create a private snapshot directory: " + clean_text(str(exc))) from exc


def save_snapshot(directory, snapshot):
    path = os.path.join(directory, SNAPSHOT_FILE)
    try:
        handle = os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8")
        with handle:
            json.dump(snapshot, handle, ensure_ascii=True, indent=2)
            handle.write("\n")
    except OSError as exc:
        raise InboxError("Cannot write the snapshot: " + clean_text(str(exc))) from exc
    return path


def run_collector(label, prefix, collect_snapshot, summarize):
    """Write the snapshot to a private file and print only a compact summary line.

    Keeping the snapshot off standard output means a harness that truncates
    command output can never cut it short; the agent reads the file instead.
    """
    try:
        directory = snapshot_directory(prefix)
    except InboxError as exc:
        print(label + ": " + str(exc), file=sys.stderr)
        return 1
    try:
        snapshot = collect_snapshot()
        path = save_snapshot(directory, snapshot)
    except BaseException as exc:
        shutil.rmtree(directory, ignore_errors=True)
        if not isinstance(exc, InboxError):
            raise
        print(label + ": " + str(exc), file=sys.stderr)
        return 1
    summary = {"snapshot_dir": directory, "snapshot": path}
    summary.update(summarize(snapshot))
    print(json.dumps(summary, ensure_ascii=True))
    return 0


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", help="GitHub repository in owner/name form (default: current repo)")
    parser.add_argument("--type", action="append", dest="type_filters", metavar="TYPES",
                        help="comma-separated pr,issue,discussion; repeat to combine (default: all)")
    parser.add_argument("--limit", type=int, default=10, help="items per type, 1..100 (default: 10)")
    parser.add_argument("--since", metavar="YYYY-MM-DD", help="updated-since date for all selected types")
    parser.add_argument("--auto", action="store_true",
                        help="cc-review records the action per attention item and asks one confirmation")
    parser.add_argument("--unattended", action="store_true",
                        help="run the whole sweep with no human; implies the --auto decision")
    args = parser.parse_args(argv)
    if args.auto and args.unattended:
        # --unattended implies the auto-decision: both flags behave as unattended (FR-016).
        args.auto = False
    if args.repo is not None and (not re.fullmatch(REPO_PATTERN, args.repo)
                      or args.repo.split("/")[1] in (".", "..")):
        parser.error("--repo must be owner/name")
    if not 1 <= args.limit <= 100:
        parser.error("--limit must be between 1 and 100")
    if args.since is not None:
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.since):
                raise ValueError
            date.fromisoformat(args.since)
        except ValueError:
            parser.error("--since must be a valid YYYY-MM-DD calendar date")
    selected = []
    for selection in args.type_filters or []:
        for kind in selection.split(","):
            kind = kind.strip()
            if kind not in TYPES:
                parser.error("--type accepts only pr, issue, discussion (no empty entries)")
            if kind not in selected:
                selected.append(kind)
    args.types = selected or list(TYPES)
    return args


class GitHub:
    def __init__(self):
        self.host = None

    def call(self, args, deadline=None):
        timeout = 30
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise InboxError("Detail collection deadline reached; remaining items have incomplete context.")
            timeout = min(timeout, remaining)
        try:
            result = subprocess.run(["gh", *args], capture_output=True, text=True,
                                    encoding="utf-8", errors="replace",
                                    timeout=timeout, check=False)
        except FileNotFoundError as exc:
            raise InboxError("gh is required; install GitHub CLI and run gh auth login.") from exc
        except subprocess.TimeoutExpired as exc:
            if deadline is not None and timeout < 30:
                message = "Detail collection deadline reached; this and remaining items may have incomplete context."
            else:
                message = "GitHub request timed out after " + format(timeout, "g") + " seconds; try again later."
            raise InboxError(message) from exc
        except OSError as exc:
            raise InboxError("Could not execute gh: " + clean_text(str(exc))) from exc
        try:
            value = json.loads(result.stdout, strict=False)
        except (ValueError, TypeError) as exc:
            raise InboxError(gh_failure(result.stderr, "gh returned invalid JSON; check authentication"
                                                       " and try again.")) from exc
        if not isinstance(value, dict):
            raise InboxError("gh returned an unexpected response; expected an object.")
        errors = value.get("errors") or []
        if not isinstance(errors, list) or any(not isinstance(error, dict) for error in errors):
            raise InboxError("GitHub returned an invalid error response.")
        # GraphQL can return useful data and errors together, with gh exiting 1.
        usable_data = isinstance(value.get("data"), dict) and any(
            v is not None for v in value["data"].values())
        if result.returncode and not (value.get("errors") and usable_data):
            failure = InboxError(gh_failure(result.stderr, "GitHub request failed."))
            # GitHub answered with GraphQL errors and no data: callers can tell a refusal
            # from a transport failure whose outcome is unknown.
            failure.graphql_errors = list(errors) if errors and not usable_data else None
            raise failure
        if value.get("errors") and not usable_data:
            errors = "; ".join(clean_text(str(e.get("message", "GraphQL error"))) for e in value["errors"])
            raise InboxError(errors[:400])
        return value

    def graphql(self, query, variables=None, deadline=None):
        args = ["api", "--hostname", self.host, "graphql", "-f", "query=" + query]
        for key, value in (variables or {}).items():
            args.extend(["-f", key + "=" + str(value)])
        response = self.call(args, deadline=deadline)
        if not isinstance(response.get("data"), dict):
            raise InboxError("GitHub returned an invalid GraphQL data response.")
        return response


def search_query(kind, repository, login, since):
    """Separate search matches preserve provenance, including manual reviews."""
    reasons = REASONS[kind]
    declarations = ", ".join("$q_" + reason + ": String!" for reason in reasons)
    search_type = "DISCUSSION" if kind == "discussion" else "ISSUE"
    count_field = "discussionCount" if kind == "discussion" else "issueCount"
    fields = "id number title url updatedAt author { login } "
    fields += "closed" if kind == "discussion" else "state"
    if kind == "pr":
        fields += " isDraft"
    selections, variables = [], {}
    for reason, qualifier in reasons.items():
        parts = ["repo:" + repository]
        if kind != "discussion":
            parts += ["is:" + kind, "is:open"]
        parts.append(qualifier + ":" + login)
        if since:
            parts.append("updated:>=" + since)
        parts.append("sort:updated-desc")
        variables["q_" + reason] = " ".join(parts)
        selections.append(reason + ": search(query: $q_" + reason + ", type: " + search_type
                          + ", first: 100) { " + count_field + " pageInfo { hasNextPage } "
                          + "nodes { __typename ... on " + TYPENAMES[kind] + " { " + fields + " } } }")
    return "query InboxSearch_" + kind + "(" + declarations + ") { " + " ".join(selections) + " }", variables


def discover(kind, repository, login, since, limit, github):
    source = {"type": kind, "status": "unavailable", "discovered": 0,
              "selected": 0, "queries": [], "warnings": []}
    query, variables = search_query(kind, repository, login, since)
    try:
        response = github.graphql(query, variables)
    except InboxError as exc:
        source["warnings"].append(str(exc))
        return source, []
    data = response.get("data") or {}
    for error in response.get("errors") or []:
        source["warnings"].append("Partial search: " + clean_text(str(error.get("message", "GraphQL error"))))
    candidates, succeeded = {}, 0
    count_field = "discussionCount" if kind == "discussion" else "issueCount"
    for reason in REASONS[kind]:
        connection = data.get(reason)
        if not isinstance(connection, dict) or not isinstance(connection.get("nodes"), list):
            source["warnings"].append("Could not read " + reason + " matches.")
            continue
        nodes = connection["nodes"]
        total = connection.get(count_field)
        page = connection.get("pageInfo")
        if (not isinstance(total, int) or isinstance(total, bool) or total < 0
                or not isinstance(page, dict) or not isinstance(page.get("hasNextPage"), bool)):
            source["warnings"].append(reason + ": invalid search counts or pagination; matches were not trusted.")
            continue
        succeeded += 1
        incomplete = page["hasNextPage"] or total > len(nodes)
        query = {"reason": reason, "total": total, "incomplete": incomplete, "absence_proven_after": None}
        source["queries"].append(query)
        if incomplete:
            source["warnings"].append(reason + ": discovery limited to 100 matches; additional matches may be omitted.")
        readable = len(source["warnings"])
        for node in nodes:
            if not isinstance(node, dict) or node.get("__typename") != TYPENAMES[kind]:
                source["warnings"].append(reason + ": a missing or unexpected item type was omitted.")
                continue
            if (not isinstance(node.get("id"), str) or not node["id"]
                    or not isinstance(node.get("number"), int) or isinstance(node["number"], bool)
                    or node["number"] < 1 or not isinstance(node.get("title"), str)
                    or not isinstance(node.get("url"), str) or not isinstance(node.get("updatedAt"), str)
                    or (node.get("author") is not None and not isinstance(node["author"], dict))):
                source["warnings"].append(reason + ": invalid item metadata was omitted.")
                continue
            if kind != "discussion" and node.get("state") != "OPEN":
                continue
            entry = candidates.get(node["id"])
            if entry is None:
                entry = {"id": node["id"], "type": kind, "number": node["number"],
                         "title": clean_text(node.get("title") or "Untitled"), "url": node.get("url", ""),
                         "author": (node.get("author") or {}).get("login"),
                         "state": node.get("state") or ("CLOSED" if node.get("closed") else "OPEN"),
                         "is_draft": bool(node.get("isDraft")), "updated_at": node.get("updatedAt") or "",
                         "reasons": [], "detail": None, "context_complete": False,
                         "decisive_complete": False,
                         "decisive_missing": ["Conversation details have not been collected."],
                         "warnings": ["Conversation details have not been collected."]}
                candidates[node["id"]] = entry
            if reason not in entry["reasons"]:
                entry["reasons"].append(reason)
        if len(source["warnings"]) == readable:
            # Matches arrive most recently updated first: an item updated after the oldest returned
            # match (any item, when nothing was cut) would be here if the search matched it.
            query["absence_proven_after"] = "" if not incomplete else min(
                (node["updatedAt"] for node in nodes), default=None)
    if not succeeded:
        return source, []
    entries = sorted(candidates.values(), key=lambda e: (e["updated_at"], e["number"]), reverse=True)
    source["discovered"] = len(entries)
    if len(entries) > limit:
        source["warnings"].append("Showing " + str(limit) + " of " + str(len(entries))
                                  + " discovered items; remaining items are omitted (maximum --limit: 100 per type).")
    entries = entries[:limit]
    source["selected"] = len(entries)
    source["status"] = "partial" if source["warnings"] else "ok"
    return source, entries


def detail_query(kind):
    actor = "author { login __typename }"
    comment = "id databaseId body url createdAt updatedAt " + actor
    page = "totalCount pageInfo { hasNextPage hasPreviousPage }"
    labels = "labels(first: " + str(LABELS_PER_ITEM) + ") { " + page + " nodes { name description } }"
    common = "id number title url updatedAt body " + actor
    comments = "comments(last: 20) { " + page + " nodes { " + comment + " } }"
    if kind == "pr":
        fields = (common + " state isDraft headRefOid reviewDecision " + comments
                  + " assignees(first: 100) { " + page + " nodes { login } }"
                  + " reviewRequests(first: 100) { " + page
                  + " nodes { requestedReviewer { __typename ... on User { login } ... on Team { name slug } } } }"
                  + " reviews(last: 20) { " + page + " nodes { body url submittedAt " + actor
                  + " state commit { oid committedDate } inlineComments: comments { totalCount } } }"
                  + " reviewThreads(last: 20) { " + page
                  + " nodes { id isResolved isOutdated path line"
                  + " rootComment: comments(first: 1) { nodes { " + comment
                  + " originalCommit { oid } pullRequestReview { databaseId body author { login } commit { oid } } } }"
                  + " comments(last: 10) { " + page
                  + " nodes { " + comment + " originalCommit { oid }"
                  + " pullRequestReview { databaseId body author { login } commit { oid } } } } } }"
                  + " commits(last: 20) { " + page
                  + " nodes { commit { oid committedDate url messageHeadline statusCheckRollup { state } } } }")
    elif kind == "discussion":
        fields = (common + " closed isAnswered category { isAnswerable } answer { " + comment + " }"
                  + " comments(last: 20) { " + page + " nodes { " + comment
                  + " replies(last: 10) { " + page + " nodes { " + comment + " } } } }")
    else:
        fields = common + " state " + comments + " assignees(first: 100) { " + page + " nodes { login } }"
    # Label facts come from a second alias of the same node in the same request. GitHub
    # nulls the nearest nullable parent of a failing non-null field (timelineItems is
    # non-null), which is then this alias and never the conversation itself.
    facts = labels
    if kind != "discussion":
        # last: keeps the most recent label events, so a fresh stale label is never cut off.
        # filteredCount: on pull requests totalCount counts every timeline item despite itemTypes.
        facts += (" labelEvents: timelineItems(itemTypes: [LABELED_EVENT], last: " + str(LABEL_EVENTS_PER_ITEM)
                  + ") { filteredCount " + page + " nodes { ... on LabeledEvent { createdAt actor { login __typename }"
                  + " label { name } } } }")
    if kind == "pr":
        facts += (" linkedIssues: closingIssuesReferences(first: " + str(LINKED_ISSUES_PER_PR) + ") { " + page
                  + " nodes { number url state repository { nameWithOwner } " + labels + " } }")
    return ("query InboxDetail_" + kind + "($id: ID!) { node(id: $id) { __typename ... on "
            + TYPENAMES[kind] + " { " + fields + " } }"
            + " labelFacts: node(id: $id) { __typename ... on " + TYPENAMES[kind] + " { " + facts + " } } }")


def connection_total(value):
    """The connection's item count: filteredCount where GitHub provides it, else totalCount."""
    filtered = value.get("filteredCount")
    return filtered if isinstance(filtered, int) and not isinstance(filtered, bool) else value.get("totalCount")


def is_bot(actor):
    """The same test as reply.py: GitHub calls the account a Bot, or its login ends in [bot]."""
    login = actor.get("login") if isinstance(actor, dict) else None
    return isinstance(actor, dict) and (actor.get("__typename") == "Bot"
                                        or isinstance(login, str) and login.lower().endswith("[bot]"))


def written_by(entry, login):
    author = entry.get("author")
    name = author.get("login") if isinstance(author, dict) else None
    return isinstance(name, str) and name.lower() == login.lower()


def read_nodes(connection, needs_body=True):
    """(usable nodes, nodes were lost, more nodes exist), or None when the connection is unreadable."""
    nodes = connection.get("nodes") if isinstance(connection, dict) else None
    if not isinstance(nodes, list):
        return None
    usable = [entry for entry in nodes if isinstance(entry, dict)
              and (not needs_body or isinstance(entry.get("body"), str))]
    page, total = connection.get("pageInfo"), connection.get("totalCount")
    more = (not isinstance(page, dict) or bool(page.get("hasPreviousPage") or page.get("hasNextPage"))
            or not isinstance(total, int) or total > len(nodes))
    return usable, len(usable) < len(nodes), more


def decisive_window(node, kind, viewer, reasons, searched):
    """Select the texts that decide who acts next (spec 022).

    node is the raw conversation answer, reasons are the item's discovery reasons, and searched
    the reasons whose search would have returned this item. Returns the nodes whose body stays
    whole and plain sentences naming what the window needs but the collector did not read. Decided
    from authors, times and the resolved state only, never from text or cc-review markers.
    """
    missing, conversation, gaps = [], [], []

    def may_have(*names):
        return any(name in reasons or name not in searched for name in names)

    def converse(connection, what, time_field="createdAt"):
        """Add a connection to the conversation; return its nodes and whether more exist (None: unreadable)."""
        found = read_nodes(connection)
        if found is None:
            missing.append("The " + what + " could not be read.")
            return [], None
        entries, lost, more = found
        if lost:
            missing.append("Some " + what + " could not be read.")
        timed = [(entry.get(time_field) or "", entry) for entry in entries]
        conversation.extend(timed)
        if more:
            # Collected with last: N, so only nodes older than the oldest collected one are unread.
            # A pending review has no time and says nothing about that age.
            gaps.append((what, min((at for at, _ in timed if at), default=None)))
        return entries, more

    comments, more = converse(node.get("comments"), "comments")
    unread_comments = bool(more)
    if kind == "discussion":
        for entry in comments:
            _, more = converse(entry.get("replies"), "replies to " + link_of([entry]))
            unread_comments = unread_comments or bool(more)
        answer = node.get("answer")
        if isinstance(answer, dict) and isinstance(answer.get("body"), str):
            conversation.append((answer.get("createdAt") or "", answer))
        elif answer is not None or node.get("isAnswered") is True:
            missing.append("The accepted answer could not be read.")
    own_comments = [at for at, entry in conversation if written_by(entry, viewer)]
    collected = len(conversation)
    reviews, unread_reviews = [], False
    if kind == "pr":
        reviews, unread_reviews = converse(node.get("reviews"), "review summaries", "submittedAt")

    whole = [entry for _, entry in conversation if written_by(entry, viewer)]
    if own_comments:
        anchor = max(own_comments)
        # An entry without a time cannot be ruled out, so it belongs to the window.
        whole.extend(entry for at, entry in conversation if not at or at >= anchor)
        missing.extend("Some " + what + " after your latest comment may not have been collected."
                       for what, oldest in gaps if oldest is None or oldest > anchor)
    else:
        whole.extend(entry for _, entry in conversation)
        if not unread_comments or not may_have("commented"):
            whole.append(node)  # Never commented: the description is part of the window.
            if not isinstance(node.get("body"), str):
                missing.append("The description could not be read.")
        elif "commented" in reasons:
            missing.append("GitHub lists you as a commenter, but none of the collected comments ("
                           + str(collected) + ") is yours: your latest comment may be missing.")
        else:
            missing.append("Earlier comments were not collected, and whether you wrote one of them"
                           " could not be checked.")
    if kind == "pr":
        if unread_reviews and may_have("reviewed") and not any(written_by(entry, viewer) for entry in reviews):
            missing.append("Earlier review summaries were not collected, and one of them may be yours.")
        whole.extend(decisive_thread_texts(node.get("reviewThreads"), viewer, reviews, unread_reviews,
                                           may_have("reviewed", "commented"), missing))
    return [entry for entry in whole if not is_bot(entry.get("author"))], list(dict.fromkeys(missing))


def link_of(entries):
    return next((clean_text(entry["url"]) for entry in entries if isinstance(entry.get("url"), str)),
                "an entry without a link")


def decisive_thread_texts(connection, viewer, reviews, unread_reviews, may_have_reviewed, missing):
    """The decisive nodes of a pull request's review threads; adds what is unread to missing.

    unread_reviews is None when the reviews could not be read at all.
    """
    found = read_nodes(connection, needs_body=False)
    if found is None:
        missing.append("The review threads could not be read.")
        return []
    threads, lost, more_threads = found
    if lost:
        missing.append("Some review threads could not be read.")
    parts, own = [], set()
    for thread in threads:
        root, comments = (thread.get(name) if isinstance(thread.get(name), dict) else {}
                          for name in ("rootComment", "comments"))
        roots, nodes = ([entry for entry in part.get("nodes") or [] if isinstance(entry, dict)]
                        for part in (root, comments))
        total = comments.get("totalCount")
        seen = len(nodes) + bool(roots and roots[0].get("id") not in [entry.get("id") for entry in nodes])
        unread = (not isinstance(total, int) or total > seen
                  or any(not isinstance(entry.get("body"), str) for entry in roots + nodes))
        own.update(entry.get("id") for entry in roots + nodes if written_by(entry, viewer))
        parts.append((thread, roots + nodes, unread))
    # Every inline comment belongs to a review by its author. With all reviews read, their counts
    # say how many inline comments the user wrote; otherwise any unread one may be the user's.
    if unread_reviews is False:
        counts = [entry["inlineComments"].get("totalCount") if isinstance(entry.get("inlineComments"), dict) else None
                  for entry in reviews if written_by(entry, viewer)]
        own_unread = any(not isinstance(count, int) for count in counts) or sum(counts) > len(own)
    else:
        own_unread = bool(own) or may_have_reviewed or any(written_by(entry, viewer) for entry in reviews)
    if more_threads and own_unread:
        missing.append("Some review threads were not collected, and you may have written in one of them.")
    whole, summaries = [], {entry["body"] for entry in reviews if written_by(entry, viewer)}
    for thread, entries, unread in parts:
        joined = any(written_by(entry, viewer) for entry in entries)
        resolved = thread.get("isResolved") is True
        whole.extend(entry for entry in entries if written_by(entry, viewer) or joined and not resolved)
        if unread and not resolved and (joined or own_unread):
            missing.append("Some comments of the review thread " + link_of(entries) + " were not collected"
                           + ("." if joined else ", and you may have written one of them."))
        for entry in entries:
            # The same summary is repeated in every comment of its review: keep one copy whole.
            summary = entry.get("pullRequestReview")
            if (isinstance(summary, dict) and written_by(summary, viewer) and isinstance(summary.get("body"), str)
                    and summary["body"] not in summaries):
                summaries.add(summary["body"])
                whole.append(summary)
    return whole


def normalize_detail(value, whole=()):
    """Sanitize and shorten a raw answer; the body of each node in whole is kept and flagged decisive."""
    warnings = []
    decisive, kept = {id(entry) for entry in whole}, set()

    def visit(current, path):
        connection_name = path.rsplit(".", 1)[-1]
        if connection_name in ("comments", "replies", "reviews", "commits", "reviewThreads", "reviewRequests",
                               "assignees") + LABEL_FIELDS:
            if (not isinstance(current, dict) or not isinstance(current.get("nodes"), list)
                    or not isinstance(current.get("totalCount"), int)
                    or not isinstance(current.get("pageInfo"), dict)):
                warnings.append(path + ": activity or its coverage metadata is unavailable.")
        if isinstance(current, dict):
            if "nodes" in current and not isinstance(current["nodes"], list):
                warnings.append(path + ": activity is unavailable.")
            elif isinstance(current.get("nodes"), list) and connection_name != "rootComment":
                page = current.get("pageInfo")
                if not isinstance(page, dict):
                    page = {}
                    warnings.append(path + ": pagination is unavailable.")
                total = connection_total(current)
                if (page.get("hasNextPage") or page.get("hasPreviousPage")
                        or (isinstance(total, int) and total > len(current["nodes"]))):
                    warnings.append(path + ": activity is truncated; earlier or later entries were not inspected.")
            keep = id(current) in decisive and isinstance(current.get("body"), str)
            if keep:
                kept.add(path + ".body")
            result = {key: visit(val, path + "." + key) for key, val in current.items()}
            return dict(result, decisive=True) if keep else result
        if isinstance(current, list):
            if path.endswith(".nodes") and any(val is None for val in current):
                warnings.append(path + ": some activity is unavailable.")
            return [visit(val, path + "[" + str(i) + "]") for i, val in enumerate(current)]
        if isinstance(current, str):
            text = clean_text(current)
            if path not in kept and path.rsplit(".", 1)[-1] in ("body", "messageHeadline", "title", "path"):
                cap = 2000 if path == "detail.body" else 1000
                if len(text) > cap:
                    warnings.append(path + ": text truncated to " + str(cap) + " characters.")
                    return text[:cap]
            return text
        return current

    return visit(value, "detail"), warnings


def read_connection(container, name, path, warnings):
    """Pop a connection; return its nodes and whether nothing was cut off.

    normalize_detail already warns about present but malformed connections.
    """
    if name not in container:
        warnings.append(path + ": not returned; treated as unavailable.")
        return [], False
    value = container.pop(name)
    if not isinstance(value, dict) or not isinstance(value.get("nodes"), list):
        return [], False
    page, total = value.get("pageInfo"), connection_total(value)
    complete = (isinstance(page, dict) and not page.get("hasNextPage") and not page.get("hasPreviousPage")
                and isinstance(total, int) and not isinstance(total, bool) and total <= len(value["nodes"]))
    return value["nodes"], complete


def label_nodes(nodes, path, warnings, raw_names=None):
    """Sanitized labels; raw_names, when given, receives each kept label's unsanitized name in order."""
    labels = []
    for index, node in enumerate(nodes):
        if node is None:
            continue
        if not isinstance(node, dict) or not isinstance(node.get("name"), str):
            warnings.append(path + ".nodes[" + str(index) + "]: a malformed label was skipped.")
            continue
        description = node.get("description")
        labels.append({"name": clean_text(node["name"]),
                       "description": clean_text(description) if isinstance(description, str) else None})
        if raw_names is not None:
            raw_names.append(node["name"])
    return labels


def cleaned(value):
    return clean_text(value) if isinstance(value, str) else None


def attach_label_facts(entry, facts, repository, warnings):
    """Record current labels with their most recent adding event and, for a PR, its linked closing issues.

    facts is the raw labelFacts answer: events join labels on their unsanitized names (two names
    can differ only in characters clean_text removes), and every recorded value is sanitized here.
    Facts only: no triage state, close date, or acceptance verdict.
    """
    nodes, complete = read_connection(facts, "labels", "detail.labels", warnings)
    raw_names = []
    labels = label_nodes(nodes, "detail.labels", warnings, raw_names)
    entry["labels_complete"] = complete and len(labels) == len(nodes)
    latest, gap = {}, -1
    if entry["type"] == "discussion":
        entry["label_events_complete"] = True  # Discussions keep no label events.
    else:
        events, events_complete = read_connection(facts, "labelEvents", "detail.labelEvents", warnings)
        for index, event in enumerate(events):
            if event is None:
                # normalize_detail warns; the unreadable event may be a newer addition of any label.
                events_complete, gap = False, index
                continue
            label = event.get("label") if isinstance(event, dict) else None
            if isinstance(event, dict) and label is None:
                continue  # A deleted label has no name and is no current label.
            name = label.get("name") if isinstance(label, dict) else None
            created = event.get("createdAt") if isinstance(event, dict) else None
            if not isinstance(name, str) or not isinstance(created, str):
                warnings.append("detail.labelEvents.nodes[" + str(index) + "]: a malformed label event was skipped.")
                events_complete, gap = False, index
                continue
            if name not in latest or created >= latest[name][1]["createdAt"]:
                latest[name] = (index, event)
        entry["label_events_complete"] = events_complete
    for label, raw_name in zip(labels, raw_names):
        index, event = latest.get(raw_name, (-1, {}))
        if index < gap:
            event = {}  # Events arrive oldest first: a newer adding event may be the unreadable one.
        actor = event.get("actor") if isinstance(event.get("actor"), dict) else {}
        label.update(added_at=cleaned(event.get("createdAt")), added_by=cleaned(actor.get("login")),
                     added_by_type=cleaned(actor.get("__typename")))
    entry["labels"] = labels
    if entry["type"] != "pr":
        return
    nodes, complete = read_connection(facts, "linkedIssues", "detail.linkedIssues", warnings)
    linked = []
    for index, node in enumerate(nodes):
        path = "detail.linkedIssues.nodes[" + str(index) + "]"
        number = node.get("number") if isinstance(node, dict) else None
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            if node is not None:
                warnings.append(path + ": a malformed linked issue was skipped.")
            continue
        issue_repository = node.get("repository")
        name = cleaned(issue_repository.get("nameWithOwner") if isinstance(issue_repository, dict) else None)
        issue_nodes, issue_complete = read_connection(node, "labels", path + ".labels", warnings)
        issue_labels = label_nodes(issue_nodes, path + ".labels", warnings)
        linked.append({"number": number, "url": cleaned(node.get("url")), "state": cleaned(node.get("state")),
                       "repository": name,
                       "same_repository": bool(name and repository and name.lower() == repository.lower()),
                       "labels": issue_labels, "labels_complete": issue_complete and len(issue_labels) == len(issue_nodes)})
    entry["linked_issues"] = linked
    entry["linked_issues_complete"] = complete and len(linked) == len(nodes)


def attach_assessment(entry, raw, context):
    value = dict(entry, detail=raw, host=context["host"])
    evidence = normalize_pr(value, "inbox", context["repository"], context["user"])
    evidence["handled_complete"] = context["handled_complete"]
    add_recorded_reviews(evidence, context["recorded"](evidence["number"], evidence["reviews"]))
    entry["assessment"] = assess_pr(evidence, context["handled"])


def hydrate(entry, github, repository, viewer, deadline=None, action_context=None, searched=()):
    try:
        response = github.graphql(detail_query(entry["type"]), {"id": entry["id"]}, deadline=deadline)
        data = response.get("data") or {}
        node = data.get("node")
        if (not isinstance(node, dict) or node.get("__typename") != TYPENAMES[entry["type"]]
                or node.get("id") != entry["id"]):
            # The label-facts alias can survive alone; keep GitHub's reason for the lost conversation.
            reasons = "; ".join(clean_text(str(error.get("message", "GraphQL error")))
                                for error in response.get("errors") or [])
            raise InboxError(reasons[:400] or "Conversation is unavailable or the item type changed.")
        if entry["type"] == "pr" and action_context:
            # Fingerprints must use original bodies and exact identities,
            # before display sanitization or the 1000-character body cap.
            attach_assessment(entry, node, action_context)
        whole, missing = decisive_window(node, entry["type"], viewer, entry["reasons"], searched)
        detail, warnings = normalize_detail(node, whole)
        warnings.extend("decisive text: " + sentence for sentence in missing)
        required = {"body": str, "comments": dict}
        if entry["type"] == "pr":
            required.update(headRefOid=str, reviews=dict, reviewThreads=dict, commits=dict, reviewRequests=dict)
        if entry["type"] == "discussion":
            required.update(closed=bool, category=dict)
            # GitHub returns isAnswered: null for categories that cannot be answered.
            category = node.get("category")
            if not isinstance(category, dict) or category.get("isAnswerable") is not False:
                required["isAnswered"] = bool
        warnings.extend("detail." + name + ": required context is unavailable."
                        for name, expected in required.items() if not isinstance(node.get(name), expected))
        label_warnings = []
        for error in response.get("errors") or []:
            message = "Partial detail: " + clean_text(str(error.get("message", "GraphQL error")))
            path = error.get("path")
            if isinstance(path, list) and path[:1] == ["labelFacts"]:
                field = path[1] if len(path) > 1 and path[1] in LABEL_FIELDS else "labels"
                label_warnings.append("detail." + field + ": " + message)
            else:
                warnings.append(message)
        facts = data.get("labelFacts")
        if isinstance(facts, dict) and facts.get("__typename") == TYPENAMES[entry["type"]]:
            # Coverage warnings only: attach_label_facts joins on raw names and sanitizes what it records.
            label_warnings.extend(normalize_detail(facts)[1])
        else:
            facts = {}  # attach_label_facts reports each label connection as unavailable.
        # Label gaps do not make the conversation context incomplete: they are reported per
        # path and through the *_complete flags, which inbox.md uses to qualify label rules.
        entry.update(detail=detail, context_complete=not warnings,
                     decisive_complete=not missing, decisive_missing=missing)
        attach_label_facts(entry, facts, repository, label_warnings)
        entry["warnings"] = warnings + label_warnings
    except InboxError as exc:
        # The raw error stays in the warnings; decisive_missing is quoted in one-line plan entries.
        late = "deadline" in str(exc)
        entry.update(detail=None, context_complete=False, warnings=["Could not read conversation: " + str(exc)],
                     decisive_complete=False, decisive_missing=["The conversation " + (
                         "was not read before the time limit." if late else "could not be read.")])
        if entry["type"] == "pr" and action_context:
            attach_assessment(entry, None, action_context)
    if entry.get("assessment"):
        for action in ("review", "triage"):
            if not entry["assessment"][action]["complete"]:
                entry["warnings"].append(action + ": " + entry["assessment"][action]["reason"])
                entry["context_complete"] = False


def collect_repository_context(github, repository):
    """Read the viewer's permission and the repository label set; failures become warnings, never errors."""
    owner, name = repository.split("/", 1)
    query = ("query InboxRepository($owner: String!, $name: String!, $cursor: String) {"
             " repository(owner: $owner, name: $name) { viewerPermission"
             " labels(first: " + str(REPOSITORY_LABELS_PER_PAGE) + ", after: $cursor,"
             " orderBy: {field: NAME, direction: ASC}) { totalCount pageInfo { hasNextPage endCursor }"
             " nodes { name description } } } }")
    context = {"viewer_permission": None, "labels": [], "labels_total": None, "labels_complete": False}
    warnings, cursor = [], None
    for page_number in range(REPOSITORY_LABEL_PAGES):
        variables = {"owner": owner, "name": name}
        if cursor:
            variables["cursor"] = cursor
        try:
            response = github.graphql(query, variables)
        except InboxError as exc:
            what = "label set or permission is unavailable: " if page_number == 0 else "later labels are unavailable: "
            warnings.append(what + str(exc))
            break
        warnings.extend("partial data: " + clean_text(str(error.get("message", "GraphQL error")))
                        for error in response.get("errors") or [])
        data = response["data"].get("repository")
        if not isinstance(data, dict):
            warnings.append("repository data is unavailable.")
            break
        if page_number == 0:
            permission = data.get("viewerPermission")
            permission = PERMISSION_ALIASES.get(permission, permission) if isinstance(permission, str) else None
            if permission in PERMISSIONS:
                context["viewer_permission"] = permission
            else:
                warnings.append("viewer permission is unavailable or unknown.")
        labels = data.get("labels")
        if not isinstance(labels, dict) or not isinstance(labels.get("nodes"), list):
            warnings.append("label set is unavailable.")
            break
        if any(node is None for node in labels["nodes"]):
            warnings.append("some labels are unavailable.")
        context["labels"].extend(label_nodes(labels["nodes"], "labels", warnings))
        total = labels.get("totalCount")
        if isinstance(total, int) and not isinstance(total, bool):
            context["labels_total"] = total
        page = labels.get("pageInfo") if isinstance(labels.get("pageInfo"), dict) else {}
        cursor = page.get("endCursor")
        if page.get("hasNextPage") is False:
            context["labels_complete"] = (context["labels_total"] is not None
                                          and len(context["labels"]) >= context["labels_total"])
            if not context["labels_complete"]:
                warnings.append("label set is incomplete; some labels were not returned.")
            break
        if page.get("hasNextPage") is not True or not isinstance(cursor, str) or not cursor:
            warnings.append("label set pagination is unavailable; later labels were not read.")
            break
    else:
        warnings.append("label set limited to " + str(REPOSITORY_LABELS_PER_PAGE * REPOSITORY_LABEL_PAGES)
                        + " labels; later labels were not read.")
    return context, ["repository: " + warning for warning in warnings]


def collect(args, github, now=None):
    now = now or datetime.now(timezone.utc)
    if args.unattended and args.repo:
        # The kill-switch gate, run by the collector itself so a refusal can never be
        # talked around: before any network call when --repo already names the target.
        try:
            posting_mode.unattended_gate(args.repo)
        except posting_mode.PostingModeError as exc:
            raise InboxError("Error: " + str(exc)) from exc
    repo_args = ["repo", "view"]
    if args.repo:
        repo_args.append(args.repo)
    repo_args.extend(["--json", "nameWithOwner,url,hasDiscussionsEnabled"])
    try:
        repo = github.call(repo_args)
    except InboxError as exc:
        raise InboxError("Cannot resolve repository; use --repo owner/name and check access. " + str(exc)) from exc
    repository = repo.get("nameWithOwner")
    repo_url = repo.get("url")
    if not isinstance(repository, str) or not re.fullmatch(REPO_PATTERN, repository) or not isinstance(repo_url, str):
        raise InboxError("Repository metadata is incomplete; check access or use --repo owner/name.")
    try:
        parsed = urlsplit(repo_url)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError
    except ValueError as exc:
        raise InboxError("Repository URL is invalid; check repository access.") from exc
    github.host = parsed.hostname
    if args.unattended and (not args.repo or repository.lower() != args.repo.lower()):
        # No --repo (the context resolved the target), or a renamed repository: gate
        # on the canonical repository, before any collection or thread read.
        try:
            posting_mode.unattended_gate(repository)
        except posting_mode.PostingModeError as exc:
            raise InboxError("Error: " + str(exc)) from exc
    try:
        identity = github.graphql("query InboxIdentity { viewer { login } }")
        viewer = identity["data"].get("viewer")
        login = viewer.get("login") if isinstance(viewer, dict) else None
        if not isinstance(login, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", login):
            raise InboxError("authenticated username is unavailable")
    except InboxError as exc:
        raise InboxError("Cannot identify the authenticated user; run gh auth login --hostname "
                         + github.host + ". " + str(exc)) from exc
    repository_context, repository_warnings = collect_repository_context(github, repository)
    discussion_since = args.since or (now.date() - timedelta(days=90)).isoformat()
    handled, state_warnings = load_activity(github.host, repository, login) if "pr" in args.types else ({}, [])
    action_context = dict(host=github.host, repository=repository, user=login,
                          handled=handled, handled_complete=not state_warnings,
                          recorded=recorded_reviews(github.host, repository, login, state_warnings))
    snapshot = {
        "schema_version": 1, "repository": repository, "repository_url": repo["url"],
        "host": github.host, "user": login, "collected_at": now.isoformat(),
        "scope": {"auto": args.auto, "unattended": args.unattended,
                  "types": args.types, "limit_per_type": args.limit, "since": args.since,
                  "discussion_since": discussion_since, "pr_issue_state": "open",
                  "discovery_limit_per_reason": 100,
                  "pr_actions": {"review_mode": "default", "include_review_drafts": False,
                                 "include_triage_drafts": True, "bulk_default_limit": 10,
                                 "selection": "eligibility within collected candidates; bulk orders oldest updates first"},
                  "detail_collection_timeout_seconds": DETAIL_COLLECTION_TIMEOUT_SECONDS,
                  "known_limits": [KNOWN_LIMITS[kind] for kind in args.types if kind in KNOWN_LIMITS],
                  "detail_bounds": {"activity": 20, "replies": 10, "body_characters": 2000,
                                    "activity_body_characters": 1000,
                                    "decisive_window": DECISIVE_WINDOW_RULE, "people": 100,
                                    "labels": LABELS_PER_ITEM, "label_events": LABEL_EVENTS_PER_ITEM,
                                    "linked_issues": LINKED_ISSUES_PER_PR,
                                    "repository_labels": REPOSITORY_LABELS_PER_PAGE * REPOSITORY_LABEL_PAGES}},
        "repository_context": repository_context,
        "sources": [], "items": [], "warnings": list(state_warnings) + repository_warnings,
    }
    detail_deadline = None
    for kind in args.types:
        if kind == "discussion" and repo.get("hasDiscussionsEnabled") is False:
            source = {"type": kind, "status": "unavailable", "discovered": 0, "selected": 0,
                      "queries": [], "warnings": ["Discussions are disabled for this repository."]}
            entries = []
        else:
            since = discussion_since if kind == "discussion" else args.since
            source, entries = discover(kind, repository, login, since, args.limit, github)
        for entry in entries:
            searched = {query["reason"] for query in source["queries"]
                        if query["absence_proven_after"] is not None
                        and entry["updated_at"] > query["absence_proven_after"]}
            if detail_deadline is None:
                detail_deadline = time.monotonic() + DETAIL_COLLECTION_TIMEOUT_SECONDS
            hydrate(entry, github, repository, login, deadline=detail_deadline,
                    action_context=action_context, searched=searched)
            snapshot["warnings"].extend(kind + " #" + str(entry["number"]) + ": " + warning
                                        for warning in entry["warnings"])
        snapshot["sources"].append(source)
        snapshot["items"].extend(entries)
        snapshot["warnings"].extend(kind + ": " + warning for warning in source["warnings"])
    # The local record is read with the first assessed pull request
    snapshot["warnings"].extend(w for w in state_warnings if w not in snapshot["warnings"])
    if not any(source["status"] != "unavailable" for source in snapshot["sources"]):
        raise InboxError("No selected item type could be read. " + "; ".join(snapshot["warnings"]))
    return snapshot


def summarize(snapshot):
    return {"repository": snapshot["repository"], "user": snapshot["user"],
            "auto": snapshot["scope"]["auto"], "unattended": snapshot["scope"]["unattended"],
            "sources": {source["type"]: {"status": source["status"], "selected": source["selected"]}
                        for source in snapshot["sources"]},
            "items": len(snapshot["items"]), "warnings": len(snapshot["warnings"])}


def main(argv=None):
    args = parse_args(argv)
    return run_collector("inbox", SNAPSHOT_PREFIX, lambda: collect(args, GitHub()), summarize)


if __name__ == "__main__":
    sys.exit(main())
