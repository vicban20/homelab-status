import http.client
import json
import threading
import unittest

from homelab_status.server import make_server
from homelab_status.state import StatusState
from tests.helpers import all_ok, make_config


class ServerTests(unittest.TestCase):
    def setUp(self):
        config = make_config(port=0)
        self.state = StatusState(config, checkers=all_ok(), metrics_fn=lambda: None)
        self.server = make_server(config, self.state)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01},
                         daemon=True).start()
        self.addCleanup(self._stop)
        self.port = self.server.server_address[1]

    def _stop(self):
        self.server.shutdown()
        self.server.server_close()

    def request(self, method, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=2)
        try:
            conn.request(method, path)
            resp = conn.getresponse()
            return resp.status, dict(resp.getheaders()), resp.read()
        finally:
            conn.close()

    def test_second_server_on_same_port_fails(self):
        # En Windows SO_REUSEADDR permitiria dos instancias en el mismo puerto.
        config = make_config(port=self.port)
        with self.assertRaises(OSError):
            make_server(config, self.state)

    def test_binds_only_localhost(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_get_api_status_returns_json_200_even_before_first_refresh(self):
        status, headers, body = self.request("GET", "/api/status")
        self.assertEqual(status, 200)
        self.assertIn("application/json", headers["Content-Type"])
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        data = json.loads(body)
        self.assertTrue(data["checking"])
        self.assertEqual(len(data["services"]), 5)

    def test_get_api_status_after_refresh(self):
        self.state.refresh()
        _, _, body = self.request("GET", "/api/status?x=1")
        self.assertFalse(json.loads(body)["checking"])

    def test_non_get_methods_return_405(self):
        for method in ("POST", "PUT", "DELETE", "PATCH"):
            with self.subTest(method=method):
                status, headers, _ = self.request(method, "/api/status")
                self.assertEqual(status, 405)
                self.assertEqual(headers["Allow"], "GET")

    def test_unknown_path_404_without_echoing_it(self):
        status, _, body = self.request("GET", "/secreto/ruta")
        self.assertEqual(status, 404)
        self.assertNotIn(b"secreto", body)

    def test_path_traversal_is_404(self):
        status, _, _ = self.request("GET", "/static/../config.py")
        self.assertEqual(status, 404)

    def test_root_is_home_and_estado_is_status_page(self):
        _, _, home = self.request("GET", "/")
        self.assertIn(b"Mi homelab", home)
        status, headers, body = self.request("GET", "/estado")
        self.assertEqual(status, 200)
        self.assertIn("Content-Security-Policy", headers)
        self.assertIn(b'id="services"', body)

    def test_pages_cannot_be_framed(self):
        for path in ("/", "/estado"):
            _, headers, _ = self.request("GET", path)
            self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])

    def test_root_serves_index_html(self):
        status, headers, body = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers["Content-Type"])
        self.assertIn("Content-Security-Policy", headers)
        self.assertIn(b"<html", body.lower())


if __name__ == "__main__":
    unittest.main()
