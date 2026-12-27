"""Apagar el equipo y cancelar el apagado, con shutdown.exe de Windows."""
import math
import os
import subprocess
import threading
import time

# Ruta completa: fuera de Windows no existe, así que allí nunca se apaga nada.
_SHUTDOWN_EXE = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "shutdown.exe")


# Códigos de shutdown.exe.
_NOTHING_PENDING = 1116
_ALREADY_SCHEDULED = 1190
_SHUTTING_DOWN_SECONDS = 120  # pasado el plazo, se sigue diciendo "apagando" este tiempo


class PowerControl:
    def __init__(self, run=subprocess.run, clock=time.time, delay: int = 60, state_file: str | None = None):
        self._run = run
        self._clock = clock
        self._delay = delay
        self._file = state_file  # recuerda el apagado pendiente si la app se reinicia
        self._lock = threading.Lock()
        self._deadline = self._load()

    def shutdown(self) -> bool:
        with self._lock:
            if self._pending() is not None:
                return True
            # Si Windows ya tenía uno programado, se muestra la cuenta para poder cancelarlo.
            if self._execute("/s", "/t", str(self._delay)) not in (0, _ALREADY_SCHEDULED):
                return False
            self._remember(self._clock() + self._delay)
            return True

    def cancel(self) -> bool:
        # Se intenta siempre: puede haber un apagado que la app no conoce.
        with self._lock:
            if self._execute("/a") not in (0, _NOTHING_PENDING):
                return False
            self._remember(None)
            return True

    def seconds_left(self) -> int | None:
        with self._lock:
            return self._pending()

    def shutting_down(self) -> bool:
        with self._lock:
            if self._deadline is None:
                return False
            return 0 <= self._clock() - self._deadline < _SHUTTING_DOWN_SECONDS

    def _pending(self) -> int | None:
        if self._deadline is None:
            return None
        left = math.ceil(self._deadline - self._clock())
        return left if left > 0 else None

    def _execute(self, *args) -> int | None:
        try:
            result = self._run([_SHUTDOWN_EXE, *args], capture_output=True, timeout=10,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError):
            return None
        return result.returncode

    def _load(self) -> float | None:
        if not self._file:
            return None
        try:
            with open(self._file, encoding="ascii") as f:
                deadline = float(f.read())
        except (OSError, ValueError):
            return None
        return deadline if deadline <= self._clock() + self._delay else None

    def _remember(self, deadline: float | None) -> None:
        self._deadline = deadline
        if not self._file:
            return
        try:
            if deadline is None:
                os.remove(self._file)
            else:
                with open(self._file, "w", encoding="ascii") as f:
                    f.write(repr(deadline))
        except OSError:
            pass  # sin archivo solo se pierde la cuenta atrás tras un reinicio
