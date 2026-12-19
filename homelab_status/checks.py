"""Comprobaciones de servicios. Ninguna lanza excepciones: ante cualquier fallo devuelven False."""
import json
import os
import random
import socket
import struct
import subprocess
import urllib.error
import urllib.request

# Sin proxies del sistema: todas las comprobaciones son locales.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
_MAX_BODY = 65536


def check_http(url: str, expect: str, timeout: float = 3.0) -> bool:
    """True solo si responde 200 y `expect` aparece en el cuerpo."""
    try:
        with _OPENER.open(url, timeout=timeout) as resp:
            if resp.status != 200:
                return False
            body = resp.read(_MAX_BODY).decode("utf-8", errors="replace")
        return expect in body
    except urllib.error.HTTPError as err:
        err.close()
        return False
    except Exception:
        return False


def _dns_query(name: str, qid: int) -> bytes:
    header = struct.pack("!HHHHHH", qid, 0x0100, 1, 0, 0, 0)
    labels = b"".join(bytes([len(p)]) + p.encode("ascii") for p in name.strip(".").split("."))
    return header + labels + b"\x00" + struct.pack("!HH", 1, 1)  # tipo A, clase IN


def check_dns(server: str, name: str, timeout: float = 3.0, port: int = 53) -> bool:
    """True si el servidor DNS responde a la misma consulta, sin error y con al menos una respuesta."""
    try:
        qid = random.randrange(0x10000)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout)
            sock.sendto(_dns_query(name, qid), (server, port))
            data, _ = sock.recvfrom(1024)
        if len(data) < 12:
            return False
        rid, flags, _qd, ancount, _ns, _ar = struct.unpack("!HHHHHH", data[:12])
        return rid == qid and bool(flags & 0x8000) and (flags & 0x000F) == 0 and ancount >= 1
    except Exception:
        return False


def check_tailscale(exe: str, timeout: float = 3.0) -> bool:
    """True solo si `tailscale status --json` indica BackendState == "Running"."""
    try:
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        proc = subprocess.run(
            [exe, "status", "--json"], capture_output=True, timeout=timeout, creationflags=flags
        )
        if proc.returncode != 0:
            return False
        return json.loads(proc.stdout.decode("utf-8", errors="replace")).get("BackendState") == "Running"
    except Exception:
        return False
