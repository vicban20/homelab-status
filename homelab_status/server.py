"""Servidor HTTP: /api/status (JSON) y la página estática. Solo GET, solo localhost."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from homelab_status.config import Config
from homelab_status.state import StatusState

HOST = "127.0.0.1"
_INDEX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "index.html")
_CSP = ("default-src 'none'; connect-src 'self'; style-src 'unsafe-inline'; "
        "script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'")


class Handler(BaseHTTPRequestHandler):
    server_version = "HomelabStatus"
    sys_version = ""

    def _send(self, status: int, body: bytes, content_type: str, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/status":
            body = json.dumps(self.server.state.snapshot(), ensure_ascii=False).encode("utf-8")
            self._send(200, body, "application/json; charset=utf-8")
        elif path in ("/", "/index.html"):
            try:
                with open(_INDEX, "rb") as f:
                    body = f.read()
            except OSError:
                self._send(404, b"No encontrado", "text/plain; charset=utf-8")
                return
            self._send(200, body, "text/html; charset=utf-8", {"Content-Security-Policy": _CSP})
        else:
            self._send(404, b"No encontrado", "text/plain; charset=utf-8")

    def _method_not_allowed(self):
        self._send(405, b"Metodo no permitido", "text/plain; charset=utf-8", {"Allow": "GET"})

    do_POST = do_PUT = do_DELETE = do_PATCH = do_HEAD = do_OPTIONS = _method_not_allowed

    def log_message(self, *args):
        pass  # sin registro de peticiones: no se guardan direcciones de clientes


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # En Windows, SO_REUSEADDR permite enlazar un puerto que otro proceso ya está usando
    # (dos instancias a la vez, sin error). Solo se activa donde su efecto es seguro.
    allow_reuse_address = os.name != "nt"


def make_server(config: Config, state: StatusState) -> ThreadingHTTPServer:
    server = _Server((HOST, config.port), Handler)
    server.state = state
    return server
