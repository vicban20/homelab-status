"""Lectura HTTP con tiempo total limitado, compartida por las comprobaciones y el cliente de Beszel."""
import time
import urllib.error
import urllib.request

# Sin proxies del sistema: todo es local.
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
MAX_BODY = 65536


def read_body(resp, limit: int, timeout: float) -> bytes:
    """Lee hasta `limit` bytes sin superar `timeout` segundos en total.

    El `timeout` de urllib se aplica a cada lectura del socket, no al total: un servidor que envía
    un byte cada pocos segundos mantendría la lectura abierta indefinidamente.
    """
    deadline = time.monotonic() + timeout
    chunks, total = [], 0
    while total < limit:
        if time.monotonic() > deadline:
            raise TimeoutError("tiempo total agotado")
        chunk = resp.read1(min(4096, limit - total))
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
    return b"".join(chunks)


def fetch_ok(request, timeout: float, limit: int = MAX_BODY) -> bytes:
    """Devuelve el cuerpo de una respuesta 200. Lanza una excepción en cualquier otro caso."""
    try:
        with OPENER.open(request, timeout=timeout) as resp:
            if resp.status != 200:
                raise OSError("estado inesperado")
            return read_body(resp, limit, timeout)
    except urllib.error.HTTPError as err:
        err.close()
        raise
