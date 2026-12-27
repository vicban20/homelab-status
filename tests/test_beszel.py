import copy
import json
import os
import socket
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from homelab_status.beszel import fetch_metrics, to_public_metrics

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "fixtures", "beszel_system.json"), encoding="utf-8") as _f:
    FIXTURE = json.load(_f)
SYSTEM = FIXTURE["items"][0]["name"]
EXPECTED = {"cpu": 12.3, "mem": 41.3, "temp": 47.2, "disk_free": 71.1,
            "extra_disks": [{"name": "D", "free": 84.9}]}


def pocketbase(records=None, login_status=200, records_body=None):
    """Servidor falso con el login y la lista de sistemas de PocketBase."""
    records = FIXTURE if records is None else records

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status, body):
            data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            creds = json.loads(self.rfile.read(length))
            if self.path == "/api/collections/users/auth-with-password":
                if login_status == 200 and creds == {"identity": "ro@example.com", "password": "clave"}:
                    self._send(200, {"token": "tok-123", "record": {}})
                else:
                    self._send(login_status if login_status != 200 else 400,
                               {"message": "detalle interno secreto"})
            else:
                self._send(404, {})

        def do_GET(self):
            if not self.path.startswith("/api/collections/systems/records"):
                return self._send(404, {})
            if self.headers.get("Authorization") != "tok-123":
                return self._send(401, {"message": "no autorizado"})
            self._send(200, records_body if records_body is not None else records)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    return server, "http://127.0.0.1:%d" % server.server_address[1]


def stop(server):
    server.shutdown()
    server.server_close()


class ToPublicMetricsTests(unittest.TestCase):
    def test_to_public_metrics_from_fixture(self):
        self.assertEqual(to_public_metrics(FIXTURE["items"][0]["info"]), EXPECTED)

    def test_disk_free_is_100_minus_used(self):
        info = {"cpu": 1, "mp": 2, "dp": 99.95, "dt": 40}
        self.assertEqual(to_public_metrics(info)["disk_free"], round(100 - 99.95, 1))

    def test_to_public_metrics_without_temperature_gives_none(self):
        info = {"cpu": 1.0, "mp": 2.0, "dp": 3.0}
        self.assertIsNone(to_public_metrics(info)["temp"])
        info["dt"] = 0
        self.assertIsNone(to_public_metrics(info)["temp"])

    def test_extra_disks_only_expose_drive_letters(self):
        # Un nombre personalizado de disco no debe publicarse.
        info = {"cpu": 1, "mp": 2, "dp": 3,
                "efs": {"E:": 50, "D:": 10, "Fotos de Ana": 5, "/mnt/privado": 1, "F:": "x"}}
        self.assertEqual(to_public_metrics(info)["extra_disks"],
                         [{"name": "D", "free": 90.0}, {"name": "E", "free": 50.0}])

    def test_without_extra_disks_gives_empty_list(self):
        for efs in (None, [], "D:"):
            info = {"cpu": 1, "mp": 2, "dp": 3, "efs": efs}
            self.assertEqual(to_public_metrics(info)["extra_disks"], [])

    def test_missing_required_field_raises_valueerror(self):
        with self.assertRaises(ValueError):
            to_public_metrics({"cpu": 1.0, "mp": 2.0})


class FetchMetricsTests(unittest.TestCase):
    def fetch(self, url, password="clave"):
        return fetch_metrics(url, "ro@example.com", password, SYSTEM, timeout=1.0)

    def test_fetch_metrics_ok(self):
        server, url = pocketbase()
        self.addCleanup(stop, server)
        self.assertEqual(self.fetch(url), EXPECTED)

    def test_fetch_metrics_none_on_login_rejected(self):
        server, url = pocketbase()
        self.addCleanup(stop, server)
        self.assertIsNone(self.fetch(url, password="otra"))

    def test_fetch_metrics_none_on_unexpected_shape(self):
        server, url = pocketbase(records_body={"algo": "inesperado"})
        self.addCleanup(stop, server)
        self.assertIsNone(self.fetch(url))

    def test_fetch_metrics_none_on_garbage_response(self):
        server, url = pocketbase(records_body=b"<html>no es json</html>")
        self.addCleanup(stop, server)
        self.assertIsNone(self.fetch(url))

    def test_fetch_metrics_none_when_system_not_found(self):
        server, url = pocketbase(records={"items": []})
        self.addCleanup(stop, server)
        self.assertIsNone(self.fetch(url))

    def test_fetch_metrics_none_when_system_is_down(self):
        down = copy.deepcopy(FIXTURE)
        down["items"][0]["status"] = "down"
        server, url = pocketbase(records=down)
        self.addCleanup(stop, server)
        self.assertIsNone(self.fetch(url))

    def test_fetch_metrics_none_when_server_down(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        self.assertIsNone(self.fetch("http://127.0.0.1:%d" % port))


if __name__ == "__main__":
    unittest.main()
