import json
import os
import tempfile
import unittest

from homelab_status.config import ConfigError, load_config

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVICES = {"immich", "jellyfin", "beszel", "adguard", "tailscale"}


def valid_services():
    return {
        "immich": {"url": "http://127.0.0.1:2283/p", "expect": "pong"},
        "jellyfin": {"url": "http://127.0.0.1:8096/h", "expect": "Healthy"},
        "beszel": {"url": "http://127.0.0.1:8090/h", "expect": "healthy"},
        "adguard": {"dns_server": "x", "dns_name": "example.com"},
        "tailscale": {"exe": "tailscale"},
    }


def valid_beszel():
    return {"url": "http://127.0.0.1:8090", "email": "a@b.c", "password": "p", "system_name": "s"}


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

    def _load(self, **overrides):
        data = {"port": 8081, "interval_seconds": 10, "services": valid_services(), "beszel": valid_beszel()}
        data.update(overrides)
        with tempfile.TemporaryDirectory() as d:
            return load_config(_write(d, "c.json", json.dumps(data)))

    def test_shutdown_section_is_optional(self):
        self.assertIsNone(self._load().shutdown)
        section = {"allowed_hosts": ["panel.test"]}
        self.assertEqual(self._load(shutdown=section).shutdown, section)

    def test_bad_allowed_hosts_raises(self):
        for section in ({}, {"allowed_hosts": []}, {"allowed_hosts": "panel.test"},
                        {"allowed_hosts": [1]}, {"allowed_hosts": [" "]}, [],
                        {"allowed_hosts": ["http://panel.test"]}, {"allowed_hosts": ["panel.test:8081"]},
                        {"allowed_hosts": ["panel.test/"]}):
            with self.subTest(section=section):
                with self.assertRaises(ConfigError):
                    self._load(shutdown=section)

    def test_pending_shutdown_file_lives_next_to_the_config(self):
        self.assertEqual(os.path.basename(self._load().state_file), "apagado-pendiente.txt")

    def test_valid_config_loads(self):
        self.assertEqual(self._load().beszel["system_name"], "s")

    def test_service_without_required_fields_raises(self):
        services = valid_services()
        services["immich"] = {}
        with self.assertRaises(ConfigError):
            self._load(services=services)

    def test_service_set_to_null_raises(self):
        services = valid_services()
        services["adguard"] = None
        with self.assertRaises(ConfigError):
            self._load(services=services)

    def test_service_field_with_wrong_type_raises(self):
        services = valid_services()
        services["tailscale"] = {"exe": 5}
        with self.assertRaises(ConfigError):
            self._load(services=services)

    def test_incomplete_beszel_section_raises(self):
        with self.assertRaises(ConfigError):
            self._load(beszel={"url": "http://127.0.0.1:8090", "email": "a@b.c"})

    def test_beszel_section_is_optional(self):
        self.assertIsNone(self._load(beszel=None).beszel)

    def test_backup_log_is_optional(self):
        self.assertIsNone(self._load().backup_log)
        self.assertEqual(self._load(backup_log="copia.log").backup_log, "copia.log")

    def test_backup_log_with_wrong_type_raises(self):
        for bad in (5, "", ["x"]):
            with self.assertRaises(ConfigError):
                self._load(backup_log=bad)

    def test_port_out_of_range_raises(self):
        for bad in (0, 70000, -1):
            with self.subTest(port=bad):
                with self.assertRaises(ConfigError):
                    self._load(port=bad)

    def test_error_message_names_the_field_but_not_its_value(self):
        services = valid_services()
        services["immich"] = {"url": "http://SECRETO.interno", "expect": 5}
        with self.assertRaises(ConfigError) as ctx:
            self._load(services=services)
        self.assertIn("immich", str(ctx.exception))
        self.assertNotIn("SECRETO", str(ctx.exception))

    def test_reads_config_saved_with_utf8_bom(self):
        # PowerShell 5.1 guarda JSON con BOM (Set-Content -Encoding UTF8).
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "config.json")
            data = {"port": 8081, "interval_seconds": 10, "services": valid_services()}
            with open(path, "wb") as f:
                f.write(b"\xef\xbb\xbf" + json.dumps(data).encode("utf-8"))
            self.assertEqual(load_config(path).port, 8081)

    def test_reads_utf8_path_and_content(self):
        with tempfile.TemporaryDirectory(prefix="Ñandú-") as d:
            data = {
                "port": 8081,
                "interval_seconds": 10,
                "services": valid_services(),
                "beszel": {"url": "http://127.0.0.1:8090", "email": "a@b.c",
                           "password": "contraseña", "system_name": "Mini PC ñ"},
            }
            path = _write(d, "config.json", json.dumps(data, ensure_ascii=False))
            cfg = load_config(path)
            self.assertEqual(cfg.beszel["system_name"], "Mini PC ñ")


if __name__ == "__main__":
    unittest.main()
