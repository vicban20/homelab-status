import json
import os
import re
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from homelab_status.state import StatusState
from tests.helpers import SERVICE_IDS, all_ok, make_config

METRICS = {"cpu": 12.3, "mem": 41.3, "temp": 47.2, "disk_free": 71.1}


def slow(seconds, value=True):
    def check():
        time.sleep(seconds)
        return value
    return check


class StatusStateTests(unittest.TestCase):
    def test_snapshot_before_first_refresh_is_checking(self):
        snap = StatusState(make_config(), checkers=all_ok(), metrics_fn=lambda: METRICS).snapshot()
        self.assertTrue(snap["checking"])
        self.assertIsNone(snap["checked_at"])
        self.assertIsNone(snap["metrics"])
        self.assertEqual([s["id"] for s in snap["services"]], SERVICE_IDS)
        self.assertTrue(all(s["ok"] is False for s in snap["services"]))

    def test_snapshot_after_refresh_has_results_and_utc_timestamp(self):
        state = StatusState(make_config(), checkers=all_ok(), metrics_fn=lambda: METRICS)
        state.refresh()
        snap = state.snapshot()
        self.assertFalse(snap["checking"])
        self.assertRegex(snap["checked_at"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
        self.assertTrue(all(s["ok"] for s in snap["services"]))
        self.assertEqual(snap["metrics"], METRICS)
        self.assertEqual([s["name"] for s in snap["services"]],
                         ["Immich", "Jellyfin", "AdGuard", "Beszel", "Tailscale"])

    def test_refresh_runs_checks_in_parallel(self):
        checkers = {name: slow(0.5) for name in SERVICE_IDS}
        state = StatusState(make_config(), checkers=checkers, metrics_fn=slow(0.5, METRICS))
        start = time.monotonic()
        state.refresh()
        self.assertLess(time.monotonic() - start, 1.5)

    def test_refresh_returns_by_round_timeout_when_a_check_hangs(self):
        checkers = all_ok()
        checkers["jellyfin"] = slow(3)
        state = StatusState(make_config(), checkers=checkers, metrics_fn=lambda: METRICS, round_timeout=0.5)
        start = time.monotonic()
        state.refresh()
        self.assertLess(time.monotonic() - start, 1.5)
        by_id = {s["id"]: s["ok"] for s in state.snapshot()["services"]}
        self.assertFalse(by_id["jellyfin"])
        self.assertTrue(by_id["immich"])
        self.assertEqual(state.snapshot()["metrics"], METRICS)

    def test_refresh_survives_check_that_raises(self):
        checkers = all_ok()

        def boom():
            raise RuntimeError("fallo interno con detalle")

        checkers["jellyfin"] = boom
        state = StatusState(make_config(), checkers=checkers, metrics_fn=lambda: METRICS)
        state.refresh()
        by_id = {s["id"]: s["ok"] for s in state.snapshot()["services"]}
        self.assertFalse(by_id["jellyfin"])
        self.assertTrue(by_id["immich"])

    def test_metrics_none_when_beszel_fails_but_services_still_checked(self):
        def boom():
            raise RuntimeError("beszel roto")

        state = StatusState(make_config(), checkers=all_ok(), metrics_fn=boom)
        state.refresh()
        snap = state.snapshot()
        self.assertIsNone(snap["metrics"])
        self.assertTrue(all(s["ok"] for s in snap["services"]))

    def test_snapshot_reports_last_backup_date(self):
        state = StatusState(make_config(), checkers=all_ok(), metrics_fn=lambda: None,
                            backup_fn=lambda: "2026-12-05")
        self.assertIsNone(state.snapshot()["last_backup"])
        state.refresh()
        self.assertEqual(state.snapshot()["last_backup"], "2026-12-05")

    def test_backup_date_is_read_from_the_configured_log(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "copia.log")
            with open(path, "w", encoding="utf-8") as f:
                f.write("2026-12-05 12:35:11  Copia correcta.\n")
            config = make_config()
            config.backup_log = path
            state = StatusState(config, checkers=all_ok(), metrics_fn=lambda: None)
            state.refresh()
        snap = state.snapshot()
        self.assertEqual(snap["last_backup"], "2026-12-05")
        self.assertNotIn("copia.log", json.dumps(snap))

    def test_snapshot_has_no_ip_or_path_or_secret(self):
        config = make_config(beszel={"url": "http://10.1.2.3:8090", "email": "yo@ejemplo.com",
                                     "password": "SECRETO", "system_name": "MiEquipoPrivado"})
        state = StatusState(config, checkers=all_ok(), metrics_fn=lambda: METRICS)
        state.refresh()
        text = json.dumps(state.snapshot())
        self.assertIsNone(re.search(r"\d+\.\d+\.\d+\.\d+", text))
        for forbidden in ("\\\\", "://", "SECRETO", "MiEquipoPrivado", "yo@ejemplo.com", "192.168"):
            self.assertNotIn(forbidden, text)

    def test_default_checkers_use_config_and_report_failures(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", "4")
                self.end_headers()
                self.wfile.write(b"pong")

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()

        def stop():
            server.shutdown()
            server.server_close()

        self.addCleanup(stop)
        port = server.server_address[1]
        config = make_config(services={
            "immich": {"url": "http://127.0.0.1:%d/x" % port, "expect": "pong"},
            "jellyfin": {"url": "http://127.0.0.1:%d/x" % port, "expect": "otra-cosa"},
            "beszel": {"url": "http://127.0.0.1:1/x", "expect": "healthy"},
            "adguard": {"dns_server": "127.0.0.1", "dns_name": "example.com"},
            "tailscale": {"exe": "/no/existe/tailscale"},
        })
        state = StatusState(config, check_timeout=0.5)
        state.refresh()
        snap = state.snapshot()
        by_id = {s["id"]: s["ok"] for s in snap["services"]}
        self.assertEqual(by_id, {"immich": True, "jellyfin": False, "adguard": False,
                                 "beszel": False, "tailscale": False})
        self.assertIsNone(snap["metrics"])  # sin sección beszel en la configuración


if __name__ == "__main__":
    unittest.main()
