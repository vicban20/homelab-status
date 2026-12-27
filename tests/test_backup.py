import os
import tempfile
import unittest

from homelab_status.backup import last_backup_date


class LastBackupTests(unittest.TestCase):
    def read(self, text, encoding="utf-8-sig"):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "copia.log")
            with open(path, "w", encoding=encoding) as f:
                f.write(text)
            return last_backup_date(path)

    def test_returns_date_of_last_successful_copy(self):
        self.assertEqual(self.read(
            "2026-12-01 10:00:00  Copia correcta. Nuevos: 3.\n"
            "2026-12-05 12:35:11  Copia correcta. Nuevos: 1222.\n"), "2026-12-05")

    def test_later_error_does_not_hide_last_success(self):
        self.assertEqual(self.read(
            "2026-12-05 12:35:11  Copia correcta.\n"
            "2026-12-20 09:00:00  ERROR: la Copia correcta no fue posible\n"), "2026-12-05")

    def test_only_errors_gives_none(self):
        self.assertIsNone(self.read("2026-12-05 09:38:49  ERROR: Immich no esta en marcha.\n"))

    def test_impossible_date_is_ignored(self):
        self.assertIsNone(self.read("2026-13-45 09:00:00  Copia correcta.\n"))

    def test_missing_file_gives_none(self):
        self.assertIsNone(last_backup_date("/no/existe/copia.log"))

    def test_large_log_still_finds_the_last_success(self):
        old = "2026-01-01 00:00:00  ERROR: relleno con eñes\n" * 5000
        self.assertEqual(self.read(old + "2026-12-05 12:35:11  Copia correcta.\n"), "2026-12-05")


if __name__ == "__main__":
    unittest.main()
