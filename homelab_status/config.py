"""Carga y validación de la configuración local."""
import json
import os
from dataclasses import dataclass

_HTTP_FIELDS = ("url", "expect")
# Campos de texto obligatorios de cada servicio.
SERVICE_FIELDS = {
    "immich": _HTTP_FIELDS,
    "jellyfin": _HTTP_FIELDS,
    "beszel": _HTTP_FIELDS,
    "adguard": ("dns_server", "dns_name"),
    "tailscale": ("exe",),
}
REQUIRED_SERVICES = tuple(SERVICE_FIELDS)
BESZEL_FIELDS = ("url", "email", "password", "system_name")


class ConfigError(Exception):
    """La configuración falta o no es válida. El mensaje nombra el campo, nunca su valor."""


@dataclass
class Config:
    port: int
    interval_seconds: int
    services: dict
    beszel: dict | None
    backup_log: str | None = None
    shutdown: dict | None = None
    state_file: str | None = None


def _require_texts(section, fields, label: str) -> None:
    if not isinstance(section, dict):
        raise ConfigError("'%s' debe ser un objeto." % label)
    for field in fields:
        value = section.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ConfigError("Falta '%s.%s' o no es un texto." % (label, field))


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

    if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
        raise ConfigError("'port' debe ser un entero entre 1 y 65535.")
    if not isinstance(interval, int) or isinstance(interval, bool) or interval < 1:
        raise ConfigError("'interval_seconds' debe ser un entero positivo.")
    if not isinstance(services, dict):
        raise ConfigError("Falta 'services'.")
    for name, fields in SERVICE_FIELDS.items():
        if name not in services:
            raise ConfigError("Falta el servicio '%s'." % name)
        _require_texts(services[name], fields, name)
    if beszel is not None:
        _require_texts(beszel, BESZEL_FIELDS, "beszel")

    backup_log = data.get("backup_log")
    if backup_log is not None and (not isinstance(backup_log, str) or not backup_log.strip()):
        raise ConfigError("'backup_log' debe ser un texto.")

    shutdown = data.get("shutdown")
    if shutdown is not None:
        hosts = shutdown.get("allowed_hosts") if isinstance(shutdown, dict) else None
        if (not isinstance(hosts, list) or not hosts
                or not all(isinstance(h, str) and h.strip() and not set(h) & set("/:") for h in hosts)):
            raise ConfigError("'shutdown.allowed_hosts' debe ser una lista de nombres de equipo, sin \"http\", puerto ni barras.")

    return Config(port=port, interval_seconds=interval, services=services, beszel=beszel,
                  backup_log=backup_log, shutdown=shutdown,
                  state_file=os.path.join(os.path.dirname(os.path.abspath(path)), "apagado-pendiente.txt"))
