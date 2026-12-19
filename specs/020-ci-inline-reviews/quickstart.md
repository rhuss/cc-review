# Quickstart: Verify CI Inline Reviews

1. Run `python3 -B tests/test_ci.py` and the focused diff parser tests. The fake GitHub should record one COMMENT review with inline and fallback findings, a commit pin, and no new status summary.
2. Exercise a second head with a verified open thread and a new finding. Confirm the new review links the earlier root and creates only the new thread. The automatic triage fixture should leave the CI root untouched.
3. Verify that a moved head, a repeated review, an ambiguous publication response and a definitive anchor rejection take the distinct recovery paths covered by the tests.
4. Run `make test` and `make validate`. These checks use repository fixtures and do not publish reviews externally.
