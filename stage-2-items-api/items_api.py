"""Standard-library-only file-backed HTTP CRUD JSON API for items."""

from __future__ import annotations

import argparse
import copy
import json
import os
import tempfile
import threading
import urllib.parse
import uuid
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Sequence

MAX_BODY_BYTES = 1_048_576  # 1 MiB
_ALLOWED_ITEM_FIELDS = frozenset({"name", "description"})


class ApiError(Exception):
    """HTTP API error mapped to a clean 4xx/5xx JSON response."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = int(status)
        self.message = message


class ValidationError(ApiError):
    """Raised when request input fails validation (HTTP 400)."""

    def __init__(self, message: str) -> None:
        super().__init__(HTTPStatus.BAD_REQUEST, message)


class NotFoundError(ApiError):
    """Raised when a requested resource does not exist (HTTP 404)."""

    def __init__(self, message: str) -> None:
        super().__init__(HTTPStatus.NOT_FOUND, message)


class ConflictError(ApiError):
    """Raised on idempotency key payload conflict (HTTP 409)."""

    def __init__(self, message: str) -> None:
        super().__init__(HTTPStatus.CONFLICT, message)


def _utc_now() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _reject_json_constant(constant: str) -> Any:
    raise ValueError(f"invalid JSON constant: {constant}")


def parse_json_object(raw_body: bytes) -> dict[str, Any]:
    """Decode UTF-8 JSON bytes and require a JSON object."""
    if not raw_body:
        raise ValidationError("request body must be a JSON object")
    try:
        text = raw_body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValidationError("request body must be valid UTF-8") from exc
    try:
        parsed = json.loads(text, parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, ValueError) as exc:
        raise ValidationError(f"malformed JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValidationError("JSON body must be an object")
    return parsed


def _validate_name(value: Any) -> str:
    if not isinstance(value, str):
        raise ValidationError("field 'name' must be a non-empty string")
    trimmed = value.strip()
    if not trimmed:
        raise ValidationError("field 'name' must be a non-empty string")
    return trimmed


def _validate_description(value: Any) -> str:
    if not isinstance(value, str):
        raise ValidationError("field 'description' must be a string")
    return value


def _check_allowed_fields(payload: dict[str, Any]) -> None:
    unknown = sorted(set(payload.keys()) - _ALLOWED_ITEM_FIELDS)
    if unknown:
        raise ValidationError(f"unknown field(s): {', '.join(unknown)}")


def validate_create_or_put_payload(payload: dict[str, Any]) -> tuple[str, str]:
    """Validate a full item payload for POST or PUT."""
    _check_allowed_fields(payload)
    if "name" not in payload:
        raise ValidationError("field 'name' is required")
    name = _validate_name(payload["name"])
    description = (
        _validate_description(payload["description"])
        if "description" in payload
        else ""
    )
    return name, description


def validate_patch_payload(payload: dict[str, Any]) -> dict[str, str]:
    """Validate a partial item payload for PATCH."""
    _check_allowed_fields(payload)
    if not payload:
        raise ValidationError("PATCH body must include at least one updatable field")
    updates: dict[str, str] = {}
    if "name" in payload:
        updates["name"] = _validate_name(payload["name"])
    if "description" in payload:
        updates["description"] = _validate_description(payload["description"])
    return updates


class ItemStore:
    """Thread-safe, atomically persisted JSON file store for items and idempotency keys."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._lock = threading.RLock()
        self._items: dict[str, dict[str, Any]] = {}
        self._idempotency: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if not self.path.exists():
                self._items = {}
                self._idempotency = {}
                return
            raw = self.path.read_text(encoding="utf-8")
            if not raw.strip():
                self._items = {}
                self._idempotency = {}
                return
            data = json.loads(raw, parse_constant=_reject_json_constant)
            if not isinstance(data, dict):
                raise ValueError("store file root must be a JSON object")
            items = data.get("items", {})
            idempotency = data.get("idempotency", {})
            if not isinstance(items, dict) or not isinstance(idempotency, dict):
                raise ValueError("store file 'items' and 'idempotency' must be objects")
            self._items = copy.deepcopy(items)
            self._idempotency = copy.deepcopy(idempotency)

    def _write_state(
        self,
        items: dict[str, dict[str, Any]],
        idempotency: dict[str, dict[str, Any]],
    ) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"items": items, "idempotency": idempotency}
        tmp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.path.parent,
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                delete=False,
            ) as tmp:
                tmp_path = tmp.name
                json.dump(payload, tmp, indent=2, sort_keys=True)
                tmp.write("\n")
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(tmp_path, self.path)
            tmp_path = None
        finally:
            if tmp_path is not None:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

    def create_item(
        self,
        name: str,
        description: str,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Create an item, honoring an optional Idempotency-Key."""
        with self._lock:
            canonical_payload = {"name": name, "description": description}
            if idempotency_key is not None and idempotency_key in self._idempotency:
                existing = self._idempotency[idempotency_key]
                if existing.get("payload") != canonical_payload:
                    raise ConflictError(
                        "Idempotency-Key already used with a different request payload"
                    )
                return copy.deepcopy(existing["response"])

            item_id = uuid.uuid4().hex
            while item_id in self._items:
                item_id = uuid.uuid4().hex

            now = _utc_now()
            item = {
                "id": item_id,
                "name": name,
                "description": description,
                "created_at": now,
                "updated_at": now,
            }

            next_items = copy.deepcopy(self._items)
            next_items[item_id] = copy.deepcopy(item)
            next_idempotency = copy.deepcopy(self._idempotency)
            if idempotency_key is not None:
                next_idempotency[idempotency_key] = {
                    "payload": canonical_payload,
                    "response": copy.deepcopy(item),
                }

            self._write_state(next_items, next_idempotency)
            self._items = next_items
            self._idempotency = next_idempotency
            return copy.deepcopy(item)

    def list_items(self) -> list[dict[str, Any]]:
        """Return all stored items."""
        with self._lock:
            return [copy.deepcopy(item) for item in self._items.values()]

    def get_item(self, item_id: str) -> dict[str, Any]:
        """Return one item by ID or raise NotFoundError."""
        with self._lock:
            if item_id not in self._items:
                raise NotFoundError(f"item {item_id!r} not found")
            return copy.deepcopy(self._items[item_id])

    def replace_item(self, item_id: str, name: str, description: str) -> dict[str, Any]:
        """Replace an existing item's mutable fields (PUT)."""
        with self._lock:
            if item_id not in self._items:
                raise NotFoundError(f"item {item_id!r} not found")
            next_items = copy.deepcopy(self._items)
            updated = next_items[item_id]
            updated["name"] = name
            updated["description"] = description
            updated["updated_at"] = _utc_now()
            self._write_state(next_items, self._idempotency)
            self._items = next_items
            return copy.deepcopy(updated)

    def patch_item(self, item_id: str, updates: dict[str, str]) -> dict[str, Any]:
        """Partially update an existing item (PATCH)."""
        with self._lock:
            if item_id not in self._items:
                raise NotFoundError(f"item {item_id!r} not found")
            next_items = copy.deepcopy(self._items)
            updated = next_items[item_id]
            updated.update(updates)
            updated["updated_at"] = _utc_now()
            self._write_state(next_items, self._idempotency)
            self._items = next_items
            return copy.deepcopy(updated)

    def delete_item(self, item_id: str) -> dict[str, Any]:
        """Delete an existing item or raise NotFoundError."""
        with self._lock:
            if item_id not in self._items:
                raise NotFoundError(f"item {item_id!r} not found")
            next_items = copy.deepcopy(self._items)
            del next_items[item_id]
            self._write_state(next_items, self._idempotency)
            self._items = next_items
            return {"deleted": True, "id": item_id}


class ItemsHTTPServer(ThreadingHTTPServer):
    """Threaded HTTP server carrying an ItemStore instance."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        store: ItemStore,
        *,
        quiet: bool = False,
    ) -> None:
        self.store = store
        self.quiet = quiet
        super().__init__(server_address, ItemsRequestHandler)


class ItemsRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler for the /items JSON CRUD API."""

    server: ItemsHTTPServer

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        if not getattr(self.server, "quiet", False):
            super().log_message(format, *args)

    def send_error(
        self,
        code: int,
        message: str | None = None,
        explain: str | None = None,
    ) -> None:
        self._send_json(code, {"error": message or HTTPStatus(code).phrase})

    def _send_json(
        self,
        status: int,
        payload: dict[str, Any],
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        body = (json.dumps(payload) + "\n").encode("utf-8")
        self.send_response(int(status))
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        if extra_headers:
            for header_name, header_value in extra_headers.items():
                self.send_header(header_name, header_value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _parse_route(self) -> tuple[str, str | None]:
        path = urllib.parse.urlsplit(self.path).path
        if path == "/items":
            return "collection", None
        if path.startswith("/items/"):
            rest = path[len("/items/") :]
            if not rest or "/" in rest:
                return "not_found", None
            item_id = urllib.parse.unquote(rest)
            if not item_id:
                return "not_found", None
            return "item", item_id
        return "not_found", None

    def _read_body_bytes(self) -> bytes:
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            return b""
        try:
            length = int(raw_len.strip())
        except ValueError as exc:
            raise ValidationError("invalid Content-Length header") from exc
        if length < 0:
            raise ValidationError("Content-Length must be non-negative")
        if length > MAX_BODY_BYTES:
            raise ApiError(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                f"request body exceeds {MAX_BODY_BYTES} bytes",
            )
        if length == 0:
            return b""
        data = self.rfile.read(length)
        if len(data) != length:
            raise ValidationError("incomplete request body")
        return data

    def _read_idempotency_key(self) -> str | None:
        keys = self.headers.get_all("Idempotency-Key")
        if not keys:
            return None
        if len(keys) > 1:
            raise ValidationError("multiple Idempotency-Key headers are not allowed")
        key = keys[0].strip()
        if not key:
            raise ValidationError("Idempotency-Key header must not be empty")
        return key

    def _method_not_allowed(self, allowed: Sequence[str]) -> None:
        self._send_json(
            HTTPStatus.METHOD_NOT_ALLOWED,
            {"error": f"method {self.command} not allowed for this route"},
            extra_headers={"Allow": ", ".join(allowed)},
        )

    def _handle_request(self, method: str) -> None:
        route_kind, item_id = self._parse_route()
        if route_kind == "not_found":
            raise NotFoundError("route not found")

        store = self.server.store

        if route_kind == "collection":
            if method == "GET":
                self._send_json(HTTPStatus.OK, {"items": store.list_items()})
                return
            if method == "POST":
                idempotency_key = self._read_idempotency_key()
                payload = parse_json_object(self._read_body_bytes())
                name, description = validate_create_or_put_payload(payload)
                item = store.create_item(
                    name, description, idempotency_key=idempotency_key
                )
                self._send_json(HTTPStatus.CREATED, item)
                return
            self._method_not_allowed(("GET", "POST"))
            return

        assert item_id is not None
        if method == "GET":
            self._send_json(HTTPStatus.OK, store.get_item(item_id))
            return
        if method == "PUT":
            payload = parse_json_object(self._read_body_bytes())
            name, description = validate_create_or_put_payload(payload)
            self._send_json(
                HTTPStatus.OK, store.replace_item(item_id, name, description)
            )
            return
        if method == "PATCH":
            payload = parse_json_object(self._read_body_bytes())
            updates = validate_patch_payload(payload)
            self._send_json(HTTPStatus.OK, store.patch_item(item_id, updates))
            return
        if method == "DELETE":
            self._send_json(HTTPStatus.OK, store.delete_item(item_id))
            return
        self._method_not_allowed(("GET", "PUT", "PATCH", "DELETE"))

    def _dispatch(self, method: str) -> None:
        try:
            self._handle_request(method)
        except ApiError as exc:
            self._send_json(exc.status, {"error": exc.message})
        except Exception:  # pragma: no cover - defensive fallback
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "internal server error"},
            )

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PUT(self) -> None:
        self._dispatch("PUT")

    def do_PATCH(self) -> None:
        self._dispatch("PATCH")

    def do_DELETE(self) -> None:
        self._dispatch("DELETE")


def create_server(
    host: str = "127.0.0.1",
    port: int = 0,
    store_path: str | Path = "items_store.json",
    *,
    quiet: bool = False,
) -> ItemsHTTPServer:
    """Instantiate an ItemsHTTPServer backed by the given file path."""
    store = ItemStore(store_path)
    return ItemsHTTPServer((host, port), store, quiet=quiet)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint to run the file-backed HTTP CRUD JSON API server."""
    parser = argparse.ArgumentParser(
        description="Run the standard-library file-backed CRUD JSON API."
    )
    parser.add_argument("--host", default="127.0.0.1", help="Bind host address.")
    parser.add_argument("--port", type=int, default=8000, help="Bind port (0=ephemeral).")
    parser.add_argument(
        "--store",
        default=os.environ.get("ITEMS_STORE_PATH", "items_store.json"),
        help="Path to the JSON store file.",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress HTTP access logs on stderr.",
    )
    args = parser.parse_args(argv)
    server = create_server(
        host=args.host, port=args.port, store_path=args.store, quiet=args.quiet
    )
    bound_host, bound_port = server.server_address[:2]
    print(f"Listening on http://{bound_host}:{bound_port} (store: {args.store})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
