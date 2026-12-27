import os
import subprocess
import tempfile
import types
import unittest

from homelab_status.power import PowerControl


class FakeRun:
    def __init__(self):
        self.calls = []
        self.returncode = 0
        self.error = None

    def __call__(self, args, **kwargs):
        self.calls.append(args)
        self.kwargs = kwargs
        if self.error:
            raise self.error
        return types.SimpleNamespace(returncode=self.returncode)


class PowerControlTests(unittest.TestCase):
    def setUp(self):
        self.run = FakeRun()
        self.now = [1000.0]
        self.power = PowerControl(run=self.run, clock=lambda: self.now[0])

    def test_shutdown_runs_once_with_60s(self):
        self.assertTrue(self.power.shutdown())
        self.assertTrue(self.power.shutdown())
        self.assertEqual(len(self.run.calls), 1)
        self.assertEqual(self.run.calls[0][1:], ["/s", "/t", "60"])
        self.assertTrue(self.run.calls[0][0].endswith("shutdown.exe"))

    def test_seconds_left_counts_down_and_expires(self):
        self.assertIsNone(self.power.seconds_left())
        self.power.shutdown()
        self.now[0] += 20
        self.assertEqual(self.power.seconds_left(), 40)
        self.now[0] += 41
        self.assertIsNone(self.power.seconds_left())

    def test_cancel_always_runs_abort(self):
        self.assertTrue(self.power.cancel())
        self.assertEqual(self.run.calls[0][1:], ["/a"])

    def test_cancel_clears_the_countdown(self):
        self.power.shutdown()
        self.assertTrue(self.power.cancel())
        self.assertIsNone(self.power.seconds_left())

    def test_failed_command_returns_false_and_keeps_state(self):
        self.run.returncode = 1
        self.assertFalse(self.power.shutdown())
        self.assertIsNone(self.power.seconds_left())
        self.run.returncode, self.run.error = 0, OSError("no existe")
        self.assertFalse(self.power.shutdown())
        self.assertIsNone(self.power.seconds_left())
        self.run.error = None
        self.assertTrue(self.power.shutdown())
        self.run.returncode = 1
        self.assertFalse(self.power.cancel())
        self.assertEqual(self.power.seconds_left(), 60)

    def test_cancel_with_nothing_pending_in_windows_is_success(self):
        self.power.shutdown()
        self.run.returncode = 1116
        self.assertTrue(self.power.cancel())
        self.assertIsNone(self.power.seconds_left())

    def test_already_scheduled_in_windows_shows_countdown(self):
        self.run.returncode = 1190
        self.assertTrue(self.power.shutdown())
        self.assertEqual(self.power.seconds_left(), 60)

    def test_shutting_down_for_a_while_after_the_deadline(self):
        self.assertFalse(self.power.shutting_down())
        self.power.shutdown()
        self.assertFalse(self.power.shutting_down())
        self.now[0] += 61
        self.assertTrue(self.power.shutting_down())
        self.now[0] += 120
        self.assertFalse(self.power.shutting_down())

    def test_pending_shutdown_survives_a_restart_until_cancelled(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "pendiente.txt")
            make = lambda: PowerControl(run=self.run, clock=lambda: self.now[0], state_file=path)
            make().shutdown()
            self.now[0] += 10
            restarted = make()
            self.assertEqual(restarted.seconds_left(), 50)
            self.assertTrue(restarted.cancel())
            self.assertIsNone(make().seconds_left())

    def test_runs_without_opening_a_window(self):
        self.power.shutdown()
        self.assertEqual(self.run.kwargs.get("creationflags"), getattr(subprocess, "CREATE_NO_WINDOW", 0))


if __name__ == "__main__":
    unittest.main()
