from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from dashboard.repository import dashboard_snapshot

STATIC_DIR = Path(__file__).parent / "static"
CONTENT_TYPES = {".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8"}


class DashboardServer(ThreadingHTTPServer):
    allow_reuse_address = True


def serve(database_path: Path, host: str = "0.0.0.0", port: int = 8765) -> None:
    handler = _handler(database_path)
    server = DashboardServer((host, port), handler)
    print(f"Dashboard available at http://localhost:{port}", flush=True)
    server.serve_forever()


def _handler(database_path: Path):
    class DashboardHandler(BaseHTTPRequestHandler):
        def do_HEAD(self) -> None:
            path = urlparse(self.path).path
            if path == "/api/snapshot":
                self._send_headers("application/json; charset=utf-8")
                return
            file_path = STATIC_DIR / ("index.html" if path == "/" else path.lstrip("/"))
            if not file_path.is_file() or STATIC_DIR not in file_path.resolve().parents:
                self.send_error(404)
                return
            self._send_headers(CONTENT_TYPES.get(file_path.suffix, "text/html; charset=utf-8"), file_path.stat().st_size)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            if path == "/api/snapshot":
                selected_date = parse_qs(parsed.query).get("date", [None])[0]
                try:
                    self._send_json(dashboard_snapshot(database_path, selected_date))
                except ValueError as error:
                    self.send_error(400, str(error))
                return
            file_path = STATIC_DIR / ("index.html" if path == "/" else path.lstrip("/"))
            if not file_path.is_file() or STATIC_DIR not in file_path.resolve().parents:
                self.send_error(404)
                return
            body = file_path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", CONTENT_TYPES.get(file_path.suffix, "text/html; charset=utf-8"))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args) -> None:
            return

        def _send_json(self, payload) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode()
            self._send_headers("application/json; charset=utf-8", len(body))
            self.wfile.write(body)

        def _send_headers(self, content_type: str, content_length: int | None = None) -> None:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            if content_length is not None:
                self.send_header("Content-Length", str(content_length))
            self.end_headers()

    return DashboardHandler
