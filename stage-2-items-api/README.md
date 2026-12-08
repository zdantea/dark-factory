# stage-2 — items CRUD JSON API

Built by the factory (practice run 2, 2026-12-08). Verified commit `46d28b0abd89efdee25540b6cbbe191e77d3a7a6` in the factory shared repository.

Stdlib-only HTTP JSON API with file-backed store, input validation, and idempotent create (`Idempotency-Key`).

Run: `python3 items_api.py --host 127.0.0.1 --port 8000 --store items.json`
Tests: `python3 -m unittest discover -v`
