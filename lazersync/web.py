"""The local web page and the small API behind it."""

import json
import logging
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__
from .engine import Engine
from .settings import Settings, schema

log = logging.getLogger(__name__)

HOST = "127.0.0.1"
MAX_BODY = 64 * 1024
FOLDER = Path(__file__).parent
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/preview.js": ("preview.js", "text/javascript; charset=utf-8"),
}


class WebServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # On Windows, reuse would let two copies share the port

    def __init__(self, port: int, settings: Settings, engine: Engine):
        super().__init__((HOST, port), Handler)
        self.settings = settings
        self.engine = engine
        self.url = f"http://{HOST}:{self.server_port}"
        self.allowed_hosts = {f"{HOST}:{self.server_port}", f"localhost:{self.server_port}"}

    def handle_error(self, request, client_address) -> None:
        if not isinstance(sys.exc_info()[1], ConnectionError):  # The page was closed or reloaded
            super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    server: WebServer
    protocol_version = "HTTP/1.1"

    def do_GET(self) -> None:
        if not self._is_trusted():
            return
        if self.path in FILES:
            name, content_type = FILES[self.path]
            self._send((FOLDER / name).read_bytes(), content_type)
        elif self.path == "/api/settings":
            self._send_json({"version": __version__, "schema": schema(), "values": self.server.settings.values()})
        elif self.path == "/api/status":
            self._send_json(self.server.engine.status())
        else:
            self._send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:
        if not self._is_trusted():
            return
        try:
            changes = self._read_json()
            if self.path == "/api/settings":
                self.server.settings.update(changes)
            elif self.path == "/api/reset":
                self.server.settings.reset_look()
            elif self.path == "/api/refresh-audio":
                self.server.engine.refresh_audio()
            else:
                self._send_error(HTTPStatus.NOT_FOUND, "Not found")
                return
        except ValueError as error:
            self._send_error(HTTPStatus.BAD_REQUEST, str(error))
            return
        self._send_json(self.server.settings.values())

    def _is_trusted(self) -> bool:
        """Refuses requests made by other websites open in the same browser."""
        origin = self.headers.get("Origin")
        allowed = self.server.allowed_hosts
        if self.headers.get("Host") in allowed and (origin is None or origin.removeprefix("http://") in allowed):
            return True
        self.close_connection = True
        self._send_error(HTTPStatus.FORBIDDEN, "Forbidden")
        return False

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        if not 0 <= length <= MAX_BODY:
            self.close_connection = True
            raise ValueError("Request is too large")
        body = self.rfile.read(length)
        if self.headers.get_content_type() != "application/json":
            raise ValueError("Expected JSON")
        data = json.loads(body)
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object")
        return data

    def _send_json(self, data: dict) -> None:
        self._send(json.dumps(data).encode(), "application/json")

    def _send_error(self, status: HTTPStatus, message: str) -> None:
        self._send(json.dumps({"error": message}).encode(), "application/json", status)

    def _send(self, body: bytes, content_type: str, status: HTTPStatus = HTTPStatus.OK) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:
        log.debug(format, *args)
