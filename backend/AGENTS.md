# Agent Instructions — Bizloop CRM backend

See `README.md` for the feature map and `../CLAUDE.md` for the workspace overview. Project rules live in
`../.specify/memory/constitution.md`; the most important ones:

- Every permission is enforced in the API (`core/permissions.py`, `core/scoping.py`) and covered by a test.
- Money is `DecimalField(14, 2)` in DZD; all money math goes through `finance/services.py`.
- Changes to records go through `core.audit.AuditMixin`; financial records are voided, never deleted.
- Lists must not do N+1 queries (`tests/test_platform.py::QueryCountTests`).
- Voice/AI output is a draft; it is never saved without the user confirming.

Commands: `.venv/bin/python manage.py test tests --parallel 1`, `manage.py runserver`, `manage.py run_scheduler`,
`manage.py bootstrap`. Format with `autopep8 --in-place --recursive .`.
