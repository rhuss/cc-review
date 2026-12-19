"""Read new-side locations from GitHub unified patches."""
from dataclasses import dataclass
import json
import re
import sys


HEADER = re.compile(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?: |$)')


@dataclass
class Hunk:
    start: int
    end: int
    lines: dict
    added: set


def patch_hunks(patch):
    """Return hunks whose rows account for the full old and new ranges."""
    hunks = []
    current = None
    old_left = new_left = 0

    def complete():
        if current is not None and old_left == new_left == 0:
            hunks.append(current)

    for row in patch.split('\n'):
        header = HEADER.match(row)
        if header:
            complete()
            _, old_count, start, new_count = header.groups()
            old_left = int(old_count or 1)
            new_left = int(new_count or 1)
            start = int(start)
            current = Hunk(start, start + new_left - 1, {}, set())
        elif current is not None:
            prefix = row[:1]
            if prefix in {' ', '+'}:
                line = current.end + 1 - new_left
                current.lines[line] = row[1:]
                new_left -= 1
                if prefix == '+':
                    current.added.add(line)
            if prefix in {' ', '-'}:
                old_left -= 1
            if (old_left < 0 or new_left < 0
                    or (prefix not in {' ', '+', '-'} and row != r'\ No newline at end of file'
                        and not (row == '' and old_left == new_left == 0))):
                current = None
    complete()
    return hunks


def changed_range(hunks, start, end):
    """Use a new-side hunk range or a valid changed endpoint."""
    if type(start) is not int or type(end) is not int or not 0 < start <= end:
        return None
    for hunk in hunks:
        if hunk.start <= start <= end <= hunk.end and any(start <= n <= end for n in hunk.added):
            return start, end
    for line in (end, start):
        if any(line in hunk.added for hunk in hunks):
            return line, line
    candidates = {line for hunk in hunks for line in hunk.added if start <= line <= end}
    if len(candidates) == 1:
        line = candidates.pop()
        return line, line
    return None


def local_ranges(diff):
    """Retain the local review path-to-hunk-ranges representation."""
    ranges = {}
    path = None
    in_patch = False
    for row in diff:
        if row.startswith('diff --git '):
            path = None
            in_patch = False
        elif not in_patch and row.startswith('+++ b/'):
            path = row[6:].rstrip('\n')
        elif header := HEADER.match(row):
            in_patch = True
            if path:
                start = int(header[3])
                ranges.setdefault(path, []).append({'start': start, 'end': start + int(header[4] or 1) - 1})
    return ranges


if __name__ == '__main__':
    print(json.dumps(local_ranges(sys.stdin)))
