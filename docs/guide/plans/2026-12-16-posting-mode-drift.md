# Guide drift note: posted marker modes (pending /guide:evolve)

The posting-mode change (spec 018) updated two guide pages in place with the rest of the change,
because the described output changed on the same commit:

- `docs/guide/docs/using/ci.md` ("Issue assessments"): the three-layer description became the
  reply, the collapsed summary and recommendation block, and the bare `<!-- cc-review:assessment -->`
  line; the hidden JSON layer is gone.
- `docs/guide/docs/using/inbox-and-issue.md` (step 2): the marker-free default renders the reply
  only; `--markers` adds the collapsed block and the hidden line; the `### Assessment` description
  is gone.

A future `/guide:evolve` run should re-verify these two pages against the sources they cite
(`docs/CI.md`, `review/core/templates/issue-assessment.md`, `review/core/scripts/assessment.py`)
and regenerate any claims or citations that drifted, including the posting-mode configuration
(`~/.cc-review/config.yml`, `--markers`/`--no-markers`, the first-line header) which the guide
does not describe yet.
