import json
import os
import tempfile
import unittest

from homelab_status.config import ConfigError, load_config

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVICES = {"immich", "jellyfin", "beszel", "adguard", "tailscale"}


def _write(directory, name, text):
    path = os.path.join(directory, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


class LoadConfigTests(unittest.TestCase):
    def test_loads_example_config(self):
        cfg = load_config(os.path.join(ROOT, "config.example.json"))
        self.assertEqual(cfg.port, 8081)
        self.assertEqual(cfg.interval_seconds, 10)
        self.assertEqual(set(cfg.services), SERVICES)

    def test_missing_file_raises_configerror(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ConfigError):
                load_config(os.path.join(d, "no-existe.json"))

    def test_malformed_json_raises_configerror(self):
        with tempfile.TemporaryDirectory() as d:
            path = _write(d, "mala.json", "{esto no es json")
            with self.assertRaises(ConfigError) as ctx:
                load_config(path)
            self.assertNotIn("esto no es json", str(ctx.exception))

    def test_missing_service_raises_configerror(self):
        with tempfile.TemporaryDirectory() as d:
            path = _write(d, "c.json", json.dumps(
                {"port": 8081, "interval_seconds": 10, "services": {"immich": {}}}))
            with self.assertRaises(ConfigError):
                load_config(path)

    def test_reads_config_saved_with_utf8_bom(self):
        # PowerShell 5.1 guarda JSON con BOM (Set-Content -Encoding UTF8).
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "config.json")
            data = {"port": 8081, "interval_seconds": 10, "services": {name: {} for name in SERVICES}}
            with open(path, "wb") as f:
                f.write(b"\xef\xbb\xbf" + json.dumps(data).encode("utf-8"))
            self.assertEqual(load_config(path).port, 8081)

    def test_reads_utf8_path_and_content(self):
        with tempfile.TemporaryDirectory(prefix="Ñandú-") as d:
            data = {
                "port": 8081,
                "interval_seconds": 10,
                "services": {name: {} for name in SERVICES},
                "beszel": {"url": "http://127.0.0.1:8090", "email": "a@b.c",
                           "password": "contraseña", "system_name": "Mini PC ñ"},
            }
            path = _write(d, "config.json", json.dumps(data, ensure_ascii=False))
            cfg = load_config(path)
            self.assertEqual(cfg.beszel["system_name"], "Mini PC ñ")


if __name__ == "__main__":
    unittest.main()
