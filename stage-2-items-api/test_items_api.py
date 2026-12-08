"""Real-server integration tests for the stdlib file-backed CRUD JSON API."""

from __future__ import annotations

import http.client
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any

from items_api import ItemsHTTPServer, create_server


class _RunningServer:
    """Context manager that runs an ItemsHTTPServer on a real ephemeral port."""

    def __init__(self, store_path: Path) -> None:
        self.store_path = store_path
        self.server: ItemsHTTPServer | None = None
        self.thread: threading.Thread | None = None
        self.host: str = "127.0.0.1"
        self.port: int = 0

    def __enter__(self) -> "_RunningServer":
        self.server = create_server(
            host="127.0.0.1",
            port=0,
            store_path=self.store_path,
            quiet=True,
        )
        self.host, self.port = self.server.server_address[:2]
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.01},
            daemon=True,
        )
        self.thread.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
        if self.thread is not None:
            self.thread.join(timeout=5)


def _request(
    host: str,
    port: int,
    method: str,
    path: str,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, http.client.HTTPMessage, Any]:
    conn = http.client.HTTPConnection(host, port, timeout=5)
    try:
        req_headers = dict(headers or {})
        if body is not None and "Content-Type" not in req_headers:
            req_headers["Content-Type"] = "application/json"
        conn.request(method, path, body=body, headers=req_headers)
        resp = conn.getresponse()
        raw = resp.read()
        data = json.loads(raw.decode("utf-8"))
        return resp.status, resp.headers, data
    finally:
        conn.close()


def _json_request(
    host: str,
    port: int,
    method: str,
    path: str,
    payload: Any = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, http.client.HTTPMessage, Any]:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    return _request(host, port, method, path, body=body, headers=headers)


class TestItemsAPI(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.store_dir = Path(self.tmpdir.name)
        self.store_path = self.store_dir / "items_store.json"

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_happy_path_crud(self) -> None:
        with _RunningServer(self.store_path) as srv:
            # Initially empty
            status, headers, body = _json_request(srv.host, srv.port, "GET", "/items")
            self.assertEqual(status, 200)
            self.assertIn("application/json", headers.get("Content-Type", ""))
            self.assertEqual(body, {"items": []})

            # Create item
            status, _, created = _json_request(
                srv.host,
                srv.port,
                "POST",
                "/items",
                {"name": "  Widget  ", "description": "Standard widget"},
            )
            self.assertEqual(status, 201)
            item_id = created["id"]
            self.assertIsInstance(item_id, str)
            self.assertTrue(item_id)
            self.assertEqual(created["name"], "Widget")
            self.assertEqual(created["description"], "Standard widget")
            self.assertIn("created_at", created)
            self.assertIn("updated_at", created)

            # Read one
            status, _, fetched = _json_request(
                srv.host, srv.port, "GET", f"/items/{item_id}"
            )
            self.assertEqual(status, 200)
            self.assertEqual(fetched, created)

            # List items
            status, _, listed = _json_request(srv.host, srv.port, "GET", "/items")
            self.assertEqual(status, 200)
            self.assertEqual(listed, {"items": [created]})

            # Full update (PUT)
            status, _, updated = _json_request(
                srv.host,
                srv.port,
                "PUT",
                f"/items/{item_id}",
                {"name": "Gadget", "description": "Updated gadget"},
            )
            self.assertEqual(status, 200)
            self.assertEqual(updated["id"], item_id)
            self.assertEqual(updated["name"], "Gadget")
            self.assertEqual(updated["description"], "Updated gadget")
            self.assertEqual(updated["created_at"], created["created_at"])

            # Partial update (PATCH)
            status, _, patched = _json_request(
                srv.host,
                srv.port,
                "PATCH",
                f"/items/{item_id}",
                {"description": "Patched description"},
            )
            self.assertEqual(status, 200)
            self.assertEqual(patched["name"], "Gadget")
            self.assertEqual(patched["description"], "Patched description")

            # Delete item
            status, _, deleted = _json_request(
                srv.host, srv.port, "DELETE", f"/items/{item_id}"
            )
            self.assertEqual(status, 200)
            self.assertEqual(deleted, {"deleted": True, "id": item_id})

            # Reading deleted item returns 404 and list is empty
            status, _, err = _json_request(
                srv.host, srv.port, "GET", f"/items/{item_id}"
            )
            self.assertEqual(status, 404)
            self.assertIn("error", err)

            status, _, listed_after = _json_request(srv.host, srv.port, "GET", "/items")
            self.assertEqual(status, 200)
            self.assertEqual(listed_after, {"items": []})

    def test_invalid_inputs_rejected_cleanly_without_storing_bad_data(self) -> None:
        with _RunningServer(self.store_path) as srv:
            # Malformed JSON and invalid UTF-8
            for raw_body in (b"{not json", b"", b"\xff\xfe"):
                with self.subTest(raw_body=raw_body):
                    status, _, err = _request(
                        srv.host, srv.port, "POST", "/items", body=raw_body
                    )
                    self.assertEqual(status, 400)
                    self.assertIsInstance(err.get("error"), str)

            # Non-object JSON and invalid schemas
            bad_payloads: list[Any] = [
                [],
                "just a string",
                123,
                True,
                None,
                {},
                {"name": ""},
                {"name": "   "},
                {"name": 123},
                {"name": None},
                {"name": True},
                {"name": "Valid", "description": 42},
                {"name": "Valid", "description": None},
                {"name": "Valid", "extra": "unexpected"},
            ]
            for payload in bad_payloads:
                with self.subTest(payload=payload):
                    status, _, err = _json_request(
                        srv.host, srv.port, "POST", "/items", payload
                    )
                    self.assertEqual(status, 400)
                    self.assertIsInstance(err.get("error"), str)

            # NaN literal rejected cleanly
            status, _, err = _request(
                srv.host, srv.port, "POST", "/items", body=b'{"name": NaN}'
            )
            self.assertEqual(status, 400)
            self.assertIn("error", err)

            # Missing resources (404)
            for method in ("GET", "PUT", "PATCH", "DELETE"):
                with self.subTest(missing_method=method):
                    payload = {"name": "Nope"} if method in ("PUT", "PATCH") else None
                    status, _, err = _json_request(
                        srv.host, srv.port, method, "/items/does-not-exist", payload
                    )
                    self.assertEqual(status, 404)
                    self.assertIn("error", err)

            # Invalid routes (404)
            for bad_path in ("/", "/other", "/items/", "/items/a/b"):
                with self.subTest(bad_path=bad_path):
                    status, _, err = _json_request(
                        srv.host, srv.port, "GET", bad_path
                    )
                    self.assertEqual(status, 404)
                    self.assertIn("error", err)

            # Disallowed methods (405)
            for method, path in (
                ("DELETE", "/items"),
                ("PUT", "/items"),
                ("PATCH", "/items"),
                ("POST", "/items/abc"),
            ):
                with self.subTest(disallowed=(method, path)):
                    status, headers, err = _json_request(
                        srv.host, srv.port, method, path, {"name": "X"}
                    )
                    self.assertEqual(status, 405)
                    self.assertTrue(headers.get("Allow"))
                    self.assertIn("error", err)

            # Confirm no bad records were stored
            status, _, listed = _json_request(srv.host, srv.port, "GET", "/items")
            self.assertEqual(status, 200)
            self.assertEqual(listed, {"items": []})

    def test_idempotent_create_and_key_validation(self) -> None:
        with _RunningServer(self.store_path) as srv:
            # Empty / whitespace idempotency keys rejected
            for bad_key in ("", "   "):
                with self.subTest(bad_key=bad_key):
                    status, _, err = _json_request(
                        srv.host,
                        srv.port,
                        "POST",
                        "/items",
                        {"name": "Item A"},
                        headers={"Idempotency-Key": bad_key},
                    )
                    self.assertEqual(status, 400)
                    self.assertIn("error", err)

            # First create with Idempotency-Key
            status1, _, item1 = _json_request(
                srv.host,
                srv.port,
                "POST",
                "/items",
                {"name": "Idempotent Item", "description": "Once only"},
                headers={"Idempotency-Key": "create-001"},
            )
            self.assertEqual(status1, 201)

            # Duplicate create with same key and identical payload
            status2, _, item2 = _json_request(
                srv.host,
                srv.port,
                "POST",
                "/items",
                {"name": "Idempotent Item", "description": "Once only"},
                headers={"Idempotency-Key": "create-001"},
            )
            self.assertEqual(status2, 201)
            self.assertEqual(item2, item1)

            # Conflicting payload with same key returns 409 Conflict
            status_conflict, _, conflict_err = _json_request(
                srv.host,
                srv.port,
                "POST",
                "/items",
                {"name": "Different Item", "description": "Once only"},
                headers={"Idempotency-Key": "create-001"},
            )
            self.assertEqual(status_conflict, 409)
            self.assertIn("error", conflict_err)

            # Distinct key creates a second distinct record
            status3, _, item3 = _json_request(
                srv.host,
                srv.port,
                "POST",
                "/items",
                {"name": "Idempotent Item", "description": "Once only"},
                headers={"Idempotency-Key": "create-002"},
            )
            self.assertEqual(status3, 201)
            self.assertNotEqual(item3["id"], item1["id"])

            # Exactly two records exist
            status_list, _, listed = _json_request(srv.host, srv.port, "GET", "/items")
            self.assertEqual(status_list, 200)
            self.assertEqual(len(listed["items"]), 2)
            self.assertEqual([i["id"] for i in listed["items"]], [item1["id"], item3["id"]])

    def test_restart_persistence_including_idempotency(self) -> None:
        with _RunningServer(self.store_path) as srv1:
            status, _, item1 = _json_request(
                srv1.host,
                srv1.port,
                "POST",
                "/items",
                {"name": "Persistent Alpha", "description": "Survives restart"},
                headers={"Idempotency-Key": "persist-key-1"},
            )
            self.assertEqual(status, 201)

            status, _, item2 = _json_request(
                srv1.host,
                srv1.port,
                "POST",
                "/items",
                {"name": "Temporary Beta"},
            )
            self.assertEqual(status, 201)

            status, _, updated1 = _json_request(
                srv1.host,
                srv1.port,
                "PUT",
                f"/items/{item1['id']}",
                {"name": "Persistent Alpha v2", "description": "Updated before stop"},
            )
            self.assertEqual(status, 200)

            status, _, _ = _json_request(
                srv1.host, srv1.port, "DELETE", f"/items/{item2['id']}"
            )
            self.assertEqual(status, 200)

        # Store file exists on disk and no temp files remain
        self.assertTrue(self.store_path.exists())
        leftover_tmps = [p for p in self.store_dir.iterdir() if p.name.endswith(".tmp")]
        self.assertEqual(leftover_tmps, [])

        # Start a brand new server instance pointing at the same file
        with _RunningServer(self.store_path) as srv2:
            status, _, listed = _json_request(srv2.host, srv2.port, "GET", "/items")
            self.assertEqual(status, 200)
            self.assertEqual(listed, {"items": [updated1]})

            status, _, fetched = _json_request(
                srv2.host, srv2.port, "GET", f"/items/{item1['id']}"
            )
            self.assertEqual(status, 200)
            self.assertEqual(fetched, updated1)

            status, _, missing = _json_request(
                srv2.host, srv2.port, "GET", f"/items/{item2['id']}"
            )
            self.assertEqual(status, 404)
            self.assertIn("error", missing)

            # Idempotency key from before restart still replays and prevents duplicate creation
            status, _, replayed = _json_request(
                srv2.host,
                srv2.port,
                "POST",
                "/items",
                {"name": "Persistent Alpha", "description": "Survives restart"},
                headers={"Idempotency-Key": "persist-key-1"},
            )
            self.assertEqual(status, 201)
            self.assertEqual(replayed, item1)

            status, _, conflict = _json_request(
                srv2.host,
                srv2.port,
                "POST",
                "/items",
                {"name": "Conflicting After Restart", "description": "Survives restart"},
                headers={"Idempotency-Key": "persist-key-1"},
            )
            self.assertEqual(status, 409)
            self.assertIn("error", conflict)

            status, _, listed_after = _json_request(srv2.host, srv2.port, "GET", "/items")
            self.assertEqual(status, 200)
            self.assertEqual(len(listed_after["items"]), 1)

    def test_stdlib_only_imports(self) -> None:
        import ast

        repo_dir = Path(__file__).resolve().parent
        allowed_local = {"items_api"}
        stdlib = sys.stdlib_module_names
        for filename in ("items_api.py", "test_items_api.py"):
            tree = ast.parse((repo_dir / filename).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertIn(top, stdlib | allowed_local)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    top = node.module.split(".")[0]
                    self.assertIn(top, stdlib | allowed_local)


if __name__ == "__main__":
    unittest.main()
