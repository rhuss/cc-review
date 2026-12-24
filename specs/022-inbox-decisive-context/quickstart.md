# Quickstart: Inbox Decisive Context

## Tests

```bash
bash tests/run.sh test_inbox
```

Expected: 0 failed.

## Against real GitHub (read-only)

```bash
python3 -B review/core/scripts/inbox.py --repo ai-openshell/openshell
```

Take `snapshot` from the printed line, then:

```bash
# Items whose decisive text is incomplete, and why
jq '.items[] | select(.decisive_complete | not) | {type, number, decisive_missing}' SNAPSHOT
# Length and link of every decisive text of one item
jq '.items[] | select(.number == 4268) | .detail | [.. | objects | select(.decisive == true) | {url, characters: (.body | length)}]' SNAPSHOT
# No text outside the window is longer than before
jq '[.items[].detail | .. | objects | select(has("body") and .decisive != true) | .body | length] | max' SNAPSHOT
```

Expected: comments longer than 1,000 characters appear in the second output with their full length, and the last value is at most 2,000.

Then run the command itself (`/cc-review:inbox --repo ai-openshell/openshell`) and check that an incomplete item is `Uncertain` with "no recommendation". Do not use `--unattended` for this check: it posts.
