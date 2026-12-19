# Data Model: CI Inline Reviews

| Entity | Fields | Rules |
|---|---|---|
| Review proposal | Existing terminal state, reason and assessment body, optional findings | Allowed only in CI review. Apply existing size limits plus a joint review text budget so the GitHub review can contain fallback text. |
| Finding | Severity, comment body, optional path, end line and start line, optional prior thread ID and current evidence | Positive integer coordinates. The publisher checks all anchors. Out-of-diff findings retain their text in the body. |
| Diff location | File path, right-side hunk range, added lines within it | Use a validated range with an added line, or a valid single changed line. Deleted paths and unprovable locations cannot receive inline findings. |
| Prior discussion | Thread ID, open state, root ID, root author and evidence, parent review identity and commit | A carryover must refer to the unchanged open root of an existing CI result on an earlier head and cite current patch evidence for the same concern. |
| Submission | Head, COMMENT event, body and inline findings | Deduplicate with existing CI review identity and preserve prior status comment compatibility. |

A valid finding becomes one of an inline thread, a visible fallback, or a link to a verified open discussion. Rejected anchors move to the fallback only when GitHub establishes the rejection. A missing or moved head stops publication.
