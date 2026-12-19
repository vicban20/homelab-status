"""Carga y validación de la configuración local."""
import json
from dataclasses import dataclass

REQUIRED_SERVICES = ("immich", "jellyfin", "beszel", "adguard", "tailscale")


class ConfigError(Exception):
    """La configuración falta o no es válida. El mensaje nunca incluye su contenido."""


@dataclass
class Config:
    port: int
    interval_seconds: int
    services: dict
    beszel: dict | None


def load_config(path: str) -> Config:
    try:
        with open(path, encoding="utf-8-sig") as f:  # tolera el BOM que añade PowerShell 5.1
            data = json.load(f)
    except (OSError, ValueError):
        raise ConfigError("No se pudo leer la configuración (falta o JSON mal formado).") from None

    if not isinstance(data, dict):
        raise ConfigError("La configuración debe ser un objeto JSON.")

    port = data.get("port")
    interval = data.get("interval_seconds")
    services = data.get("services")
    beszel = data.get("beszel")

    if not isinstance(port, int) or isinstance(port, bool):
        raise ConfigError("'port' debe ser un número entero.")
    if not isinstance(interval, int) or isinstance(interval, bool) or interval < 1:
        raise ConfigError("'interval_seconds' debe ser un entero positivo.")
    if not isinstance(services, dict) or any(name not in services for name in REQUIRED_SERVICES):
        raise ConfigError("Faltan servicios en 'services'.")
    if beszel is not None and not isinstance(beszel, dict):
        raise ConfigError("'beszel' debe ser un objeto.")

    return Config(port=port, interval_seconds=interval, services=services, beszel=beszel)
