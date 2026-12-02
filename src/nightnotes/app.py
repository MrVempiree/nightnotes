"""HTTP server for nightnotes: serves the web UI and the JSON REST API."""

from __future__ import annotations

import argparse
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import api
from .db import Database
from .ratelimit import LoginRateLimiter

WEB_DIR = Path(__file__).resolve().parents[2] / "web"
STATIC_FILES = {"index.html", "style.css", "app.js"}

# Cap on JSON request bodies: notes cap at 20 KB of body text, so 1 MiB is
# generous — it only stops a client from making the server read unbounded
# bytes (or block waiting for a huge Content-Length that never arrives).
MAX_JSON_BODY_BYTES = 1_000_000

# One limiter per server process, shared by the login route.
LOGIN_LIMITER = LoginRateLimiter()

# Sent on every response (JSON and static files alike). The app serves only
# its own first-party files, so a strict same-origin CSP is safe here.
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; base-uri 'self'; frame-ancestors 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def _note_id_from_path(path: str) -> int | None:
    parts = [p for p in path.split("/") if p]
    if len(parts) == 3 and parts[0] == "api" and parts[1] == "notes":
        try:
            return int(parts[2])
        except ValueError:
            return None
    return None


class NightnotesHandler(BaseHTTPRequestHandler):
    db: Database  # injected by make_server

    # -- helpers -----------------------------------------------------------
    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        for name, value in SECURITY_HEADERS.items():
            self.send_header(name, value)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_static(self, name: str) -> None:
        target = WEB_DIR / name
        if not target.is_file():
            self._send_json(404, {"error": "Not found."})
            return
        body = target.read_bytes()
        content_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
        self.send_response(200)
        for header_name, value in SECURITY_HEADERS.items():
            self.send_header(header_name, value)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        # A non-numeric Content-Length used to raise ValueError out of the
        # handler (uncaught — the connection died with no response), and
        # there was no cap on how much body the server would read.
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return {}
        if length <= 0 or length > MAX_JSON_BODY_BYTES:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    def _token(self) -> str | None:
        header = self.headers.get("Authorization") or ""
        if header.startswith("Bearer "):
            return header[7:].strip()
        return None

    # -- routing ------------------------------------------------------------
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path in ("/", "/index.html"):
            self._send_static("index.html")
        elif path.lstrip("/") in STATIC_FILES:
            self._send_static(path.lstrip("/"))
        elif path == "/api/me":
            self._send_json(*api.me(self.db, self._token()))
        elif path == "/api/notes":
            query = parse_qs(parsed.query).get("q", [None])[0]
            self._send_json(*api.list_notes(self.db, self._token(), query))
        elif (note_id := _note_id_from_path(path)) is not None:
            self._send_json(*api.get_note(self.db, self._token(), note_id))
        else:
            self._send_json(404, {"error": "Not found."})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/register":
            self._send_json(*api.register(self.db, self._read_json()))
        elif path == "/api/login":
            self._send_json(*api.login(self.db, self._read_json(), LOGIN_LIMITER))
        elif path == "/api/logout":
            self._send_json(*api.logout(self.db, self._token()))
        elif path == "/api/notes":
            self._send_json(*api.create_note(self.db, self._token(), self._read_json()))
        else:
            self._send_json(404, {"error": "Not found."})

    def do_PUT(self) -> None:
        path = urlparse(self.path).path
        note_id = _note_id_from_path(path)
        if note_id is not None:
            self._send_json(
                *api.update_note(self.db, self._token(), note_id, self._read_json())
            )
        else:
            self._send_json(404, {"error": "Not found."})

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path
        note_id = _note_id_from_path(path)
        if note_id is not None:
            self._send_json(*api.delete_note(self.db, self._token(), note_id))
        else:
            self._send_json(404, {"error": "Not found."})

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        pass  # keep the console quiet


def make_server(host: str, port: int, db_path: str) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (NightnotesHandler,), {"db": Database(db_path)})
    return ThreadingHTTPServer((host, port), handler)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="nightnotes", description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", default="nightnotes.db")
    args = parser.parse_args(argv)
    server = make_server(args.host, args.port, args.db)
    print(f"nightnotes listening on http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
