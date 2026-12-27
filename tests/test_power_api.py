import http.client
import json
import threading
import unittest

from homelab_status.server import make_server
from homelab_status.state import StatusState
from tests.helpers import all_ok, make_config

GOOD = {"Host": "panel.test", "Origin": "http://panel.test", "X-Homelab": "1"}


class FakePower:
    def __init__(self):
        self.calls = []
        self.ok = True
        self.left = None

    def shutdown(self):
        self.calls.append("shutdown")
        if self.ok:
            self.left = 60
        return self.ok

    def cancel(self):
        self.calls.append("cancel")
        if self.ok:
            self.left = None
        return self.ok

    def seconds_left(self):
        return self.left

    def shutting_down(self):
        return False


class PowerApiTests(unittest.TestCase):
    shutdown_config = {"allowed_hosts": ["Panel.test"]}

    def setUp(self):
        config = make_config(shutdown=self.shutdown_config)
        state = StatusState(config, checkers=all_ok(), metrics_fn=lambda: None)
        self.power = FakePower()
        self.server = make_server(config, state, power=self.power)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01},
                         daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, headers=GOOD):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=2)
        try:
            conn.request(method, path, headers=headers)
            resp = conn.getresponse()
            return resp.status, resp.read()
        finally:
            conn.close()


class EnabledTests(PowerApiTests):
    def test_good_post_shuts_down(self):
        status, body = self.request("POST", "/api/shutdown")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"enabled": True, "seconds_left": 60, "shutting_down": False})
        self.assertEqual(self.power.calls, ["shutdown"])

    def test_host_with_port_and_uppercase_is_accepted(self):
        headers = {"Host": "PANEL.test:80", "Origin": "http://PANEL.test:80", "X-Homelab": "1"}
        self.assertEqual(self.request("POST", "/api/shutdown", headers)[0], 200)

    def test_rejects_bad_requests(self):
        bad = {
            "sin cabecera": {"Host": "panel.test", "Origin": "http://panel.test"},
            "sin origen": {"Host": "panel.test", "X-Homelab": "1"},
            "otro origen": dict(GOOD, Origin="http://otra.test"),
            "otro equipo": dict(GOOD, Host="otra.test", Origin="http://otra.test"),
        }
        for name, headers in bad.items():
            for path in ("/api/shutdown", "/api/shutdown/cancel"):
                with self.subTest(name=name, path=path):
                    self.assertEqual(self.request("POST", path, headers)[0], 403)
        self.assertEqual(self.power.calls, [])

    def test_get_on_shutdown_path_is_404_and_runs_nothing(self):
        self.assertEqual(self.request("GET", "/api/shutdown")[0], 404)
        self.assertEqual(self.power.calls, [])

    def test_get_power(self):
        _, body = self.request("GET", "/api/power")
        self.assertEqual(json.loads(body), {"enabled": True, "seconds_left": None, "shutting_down": False})

    def test_cancel(self):
        self.power.left = 30
        status, body = self.request("POST", "/api/shutdown/cancel")
        self.assertEqual(status, 200)
        self.assertIsNone(json.loads(body)["seconds_left"])

    def test_command_failure_is_generic_500(self):
        self.power.ok = False
        for path, message in (("/api/shutdown", "No se pudo apagar"),
                              ("/api/shutdown/cancel", "No se pudo cancelar")):
            status, body = self.request("POST", path)
            self.assertEqual(status, 500)
            self.assertEqual(json.loads(body), {"error": message})


class DisabledTests(PowerApiTests):
    shutdown_config = None

    def test_disabled_returns_404_and_enabled_false(self):
        for path in ("/api/shutdown", "/api/shutdown/cancel"):
            self.assertEqual(self.request("POST", path)[0], 404)
        _, body = self.request("GET", "/api/power")
        self.assertEqual(json.loads(body), {"enabled": False, "seconds_left": None, "shutting_down": False})
        self.assertEqual(self.power.calls, [])


del PowerApiTests

if __name__ == "__main__":
    unittest.main()
