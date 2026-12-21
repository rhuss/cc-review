# Contract: CI Review Publishing

## Model proposal

- `status`, `reason`, and the review assessment `body` continue to use the coordinator contract.
- `findings` is an optional bounded array for review only. Entries carry `severity` (`Critical`, `Important`, `Minor` or `Notable`), `body`, and optional `path`, `line`, `start_line`, `prior_thread_id` and `evidence`. `line` is the proposed end of a new-side range.
- A prior thread ID is a proposal, never a request to mutate a discussion. Evidence is literal current diff code supporting the same concern.

## GitHub review

- Submit one `COMMENT` review at the explicitly reviewed commit. Each valid inline item has `path`, `line`, `side: RIGHT` and `body`, plus `start_line` and `start_side` for supported ranges.
- The body includes the overall assessment, actionable fallbacks and verified continuation links, then the existing check status and result identity.
- A repeated publication recovers an existing deployed or earlier-format review with the matching identity. A closed PR or moved head blocks a new write. A definitive bad anchor may trigger one new request after discovery and revalidation.
- Sticky status shows the review operation and run links. Existing sticky summary text survives updates for PRs that already have it.
