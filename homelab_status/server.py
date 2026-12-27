"""Servidor HTTP: estado (JSON), páginas estáticas y apagado. Solo localhost."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from homelab_status.config import Config
from homelab_status.power import PowerControl
from homelab_status.state import StatusState

HOST = "127.0.0.1"
_STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
_PAGES = {"/": "home.html", "/index.html": "home.html", "/estado": "status.html"}
_CSP = ("default-src 'none'; connect-src 'self'; style-src 'unsafe-inline'; "
        "script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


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

    def _send_json(self, status: int, data: dict) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _power_status(self) -> dict:
        power = self.server.power
        return {"enabled": power is not None,
                "seconds_left": power.seconds_left() if power else None,
                "shutting_down": power.shutting_down() if power else False}

    def _from_own_page(self) -> bool:
        """Frena órdenes lanzadas por otras webs abiertas en el navegador."""
        host = self.headers.get("Host", "").lower()
        origin = self.headers.get("Origin", "").lower()
        name = host.rsplit(":", 1)[0] if ":" in host else host
        return (self.headers.get("X-Homelab") == "1"
                and origin in ("http://" + host, "https://" + host)
                and name in self.server.allowed_hosts)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/status":
            self._send_json(200, self.server.state.snapshot())
        elif path == "/api/power":
            self._send_json(200, self._power_status())
        elif path in _PAGES:
            try:
                with open(os.path.join(_STATIC, _PAGES[path]), "rb") as f:
                    body = f.read()
            except OSError:
                self._send(404, b"No encontrado", "text/plain; charset=utf-8")
                return
            self._send(200, body, "text/html; charset=utf-8", {"Content-Security-Policy": _CSP})
        else:
            self._send(404, b"No encontrado", "text/plain; charset=utf-8")

    def _method_not_allowed(self):
        self._send(405, b"Metodo no permitido", "text/plain; charset=utf-8", {"Allow": "GET"})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        actions = {"/api/shutdown": ("shutdown", "No se pudo apagar"),
                   "/api/shutdown/cancel": ("cancel", "No se pudo cancelar")}
        if path not in actions:
            self._method_not_allowed()
            return
        power = self.server.power
        if power is None:
            self._send(404, b"No encontrado", "text/plain; charset=utf-8")
        elif not self._from_own_page():
            self._send(403, b"Prohibido", "text/plain; charset=utf-8")
        else:
            method, error = actions[path]
            if getattr(power, method)():
                self._send_json(200, self._power_status())
            else:
                self._send_json(500, {"error": error})

    do_PUT = do_DELETE = do_PATCH = do_HEAD = do_OPTIONS = _method_not_allowed

    def log_message(self, *args):
        pass  # sin registro de peticiones: no se guardan direcciones de clientes


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # En Windows, SO_REUSEADDR permite enlazar un puerto que otro proceso ya está usando
    # (dos instancias a la vez, sin error). Solo se activa donde su efecto es seguro.
    allow_reuse_address = os.name != "nt"


def make_server(config: Config, state: StatusState, power=None) -> ThreadingHTTPServer:
    server = _Server((HOST, config.port), Handler)
    server.state = state
    # Sin sección "shutdown" en la configuración no hay forma de apagar, se pase lo que se pase.
    server.power = (power or PowerControl(state_file=config.state_file)) if config.shutdown else None
    hosts = config.shutdown["allowed_hosts"] if config.shutdown else []
    server.allowed_hosts = {h.strip().lower() for h in hosts}
    return server
