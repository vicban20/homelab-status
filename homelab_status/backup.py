"""Fecha de la última copia de fotos, leída del registro de la copia. Solo sale la fecha."""
import re
from datetime import date

# Línea de éxito: "AAAA-MM-DD HH:MM:SS  Copia correcta. ..."
_SUCCESS = re.compile(r"^\ufeff?(\d{4}-\d{2}-\d{2}) \d{2}:\d{2}:\d{2}\s+Copia correcta")
_TAIL_BYTES = 262144


def last_backup_date(path: str) -> str | None:
    """Fecha (AAAA-MM-DD) de la última copia correcta, o None si no se puede saber."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - _TAIL_BYTES))
            lines = f.read().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return None
    for line in reversed(lines):
        match = _SUCCESS.match(line)
        if match:
            try:
                return date.fromisoformat(match.group(1)).isoformat()
            except ValueError:
                continue
    return None
