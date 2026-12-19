# Research: CI Inline Reviews

## Structured finding output

**Decision.** Accept a bounded list of proposals with severity and review text, a possible new-side location and an optional earlier-thread reference with current evidence. Keep the assessment in the existing body field. A missing list is an empty list for compatibility.

**Rationale.** File references embedded in Markdown do not reliably distinguish concerns, evidence and locations. Existing local finding concepts supply the vocabulary without imposing the local interactive draft state on CI.

## Diff anchors

**Decision.** Parse unified diff hunk sections from the GitHub snapshots. Share the hunk header interpretation with the local diff adapter. CI checks the right-side rows and requires the range to include an added line, with a single changed line as a fallback when a range crosses hunks.

**Rationale.** GitHub takes repository path and line-based review locations. A hunk header defines right-side bounds. A deletion makes no new-side line. Use the API filename as CI's current filename, including on renamed files. [GitHub review endpoint](https://docs.github.com/en/rest/pulls/reviews#create-a-review-for-a-pull-request)

## Prior discussions and retries

**Decision.** Require the same unchanged open CI-authored root in both observations, a parent review carrying the existing cc-review result identity on an earlier head, and concrete current patch evidence matching the proposed location. Let the model assess whether the behavior matches. The publisher checks identity, freshness and evidence. Use the root comment's native discussion link.

**Rationale.** A bot login can be shared and line positions can change. A new per-comment marker would add no reliable evidence about semantic equivalence.

**Decision.** Keep one COMMENT review mutation. Reconcile a failed or uncertain submission by querying reviews once before any additional post. A diagnostic that explicitly identifies an anchor rejection enables a single fallback. A generic HTTP 422 alone does not. Recheck the PR head and open state before sending the fallback. [GitHub REST error handling](https://docs.github.com/en/rest/using-the-rest-api/troubleshooting-the-rest-api#validation-failed)
