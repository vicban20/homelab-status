"""Apagar el equipo y cancelar el apagado, con shutdown.exe de Windows."""
import math
import os
import subprocess
import threading
import time

# Ruta completa: fuera de Windows no existe, así que allí nunca se apaga nada.
_SHUTDOWN_EXE = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "shutdown.exe")


class PowerControl:
    def __init__(self, run=subprocess.run, clock=time.monotonic, delay: int = 60):
        self._run = run
        self._clock = clock
        self._delay = delay
        self._lock = threading.Lock()
        self._deadline = None

    def shutdown(self) -> bool:
        with self._lock:
            if self._pending() is not None:
                return True
            if not self._execute("/s", "/t", str(self._delay)):
                return False
            self._deadline = self._clock() + self._delay
            return True

    def cancel(self) -> bool:
        # Se intenta siempre: tras reiniciar la app puede haber un apagado que ya no recuerda.
        with self._lock:
            if not self._execute("/a"):
                return False
            self._deadline = None
            return True

    def seconds_left(self) -> int | None:
        with self._lock:
            return self._pending()

    def _pending(self) -> int | None:
        if self._deadline is None:
            return None
        left = math.ceil(self._deadline - self._clock())
        return left if left > 0 else None

    def _execute(self, *args) -> bool:
        try:
            result = self._run([_SHUTDOWN_EXE, *args], capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return False
        return result.returncode == 0
