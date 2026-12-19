"""Cliente de solo lectura de Beszel (API de PocketBase). Nunca lanza excepciones ni devuelve texto del servidor."""
import json
import urllib.parse
import urllib.request

# Sin proxies del sistema: Beszel está en la propia máquina.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
_MAX_BODY = 1_000_000


def _number(value) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("campo numérico esperado")
    return float(value)


def to_public_metrics(info: dict) -> dict:
    """Convierte el `info` de un sistema de Beszel en las cifras públicas. ValueError si falta algo."""
    cpu = _number(info.get("cpu"))
    mem = _number(info.get("mp"))
    disk_used = _number(info.get("dp"))
    temp = info.get("dt")
    has_temp = isinstance(temp, (int, float)) and not isinstance(temp, bool) and temp > 0
    temp_value = round(float(temp), 1) if has_temp else None
    return {
        "cpu": round(cpu, 1),
        "mem": round(mem, 1),
        "temp": temp_value,
        "disk_free": round(100 - disk_used, 1),
    }


def _request_json(req: urllib.request.Request, timeout: float) -> dict:
    with _OPENER.open(req, timeout=timeout) as resp:
        return json.loads(resp.read(_MAX_BODY).decode("utf-8"))


def fetch_metrics(base_url: str, email: str, password: str, system_name: str, timeout: float = 3.0) -> dict | None:
    """Inicia sesión con un usuario de solo lectura y devuelve las cifras del sistema, o None ante cualquier fallo."""
    try:
        base = base_url.rstrip("/")
        login = urllib.request.Request(
            base + "/api/collections/users/auth-with-password",
            data=json.dumps({"identity": email, "password": password}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        token = _request_json(login, timeout)["token"]
        if not isinstance(token, str) or not token:
            return None

        flt = '(name="%s")' % system_name.replace("\\", "\\\\").replace('"', '\\"')
        query = urllib.parse.urlencode({"perPage": 1, "filter": flt})
        listing = urllib.request.Request(
            base + "/api/collections/systems/records?" + query,
            headers={"Authorization": token},
        )
        items = _request_json(listing, timeout)["items"]
        for item in items:
            if item.get("name") == system_name:
                if item.get("status") != "up":
                    return None
                return to_public_metrics(item["info"])
        return None
    except Exception:
        return None
