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


if __name__ == "__main__":
    unittest.main()
