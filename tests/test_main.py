import contextlib
import io
import os
import tempfile
import threading
import time
import unittest

from homelab_status.__main__ import main
from homelab_status.state import start_refresher


class MainTests(unittest.TestCase):
    def test_bad_config_returns_1_with_clear_message(self):
        err = io.StringIO()
        with tempfile.TemporaryDirectory(prefix="Ñandú-") as d:
            path = os.path.join(d, "config.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write("{mal")
            with contextlib.redirect_stderr(err):
                code = main(["--config", path])
        self.assertEqual(code, 1)
        self.assertIn("configuración", err.getvalue())
        self.assertNotIn("{mal", err.getvalue())

    def test_missing_config_file_returns_1(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["--config", "/no/existe/config.json"]), 1)


class RefresherTests(unittest.TestCase):
    def test_refresher_keeps_running_after_an_exception(self):
        calls = []

        class FakeState:
            def refresh(self):
                calls.append(1)
                if len(calls) == 1:
                    raise RuntimeError("fallo puntual")

        stop = threading.Event()
        thread = start_refresher(FakeState(), 0.01, stop)
        deadline = time.monotonic() + 2
        while len(calls) < 3 and time.monotonic() < deadline:
            time.sleep(0.01)
        stop.set()
        thread.join(2)
        self.assertGreaterEqual(len(calls), 3)
        self.assertFalse(thread.is_alive())


if __name__ == "__main__":
    unittest.main()
