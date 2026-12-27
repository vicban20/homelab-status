"""Ronda de comprobaciones, caché en memoria y JSON público."""
import threading
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timezone

from homelab_status.backup import last_backup_date
from homelab_status.beszel import fetch_metrics
from homelab_status.checks import check_dns, check_http, check_tailscale
from homelab_status.config import Config

# (id, nombre público fijo), en el orden en que se muestran.
SERVICES = (
    ("immich", "Immich"),
    ("jellyfin", "Jellyfin"),
    ("adguard", "AdGuard"),
    ("beszel", "Beszel"),
    ("tailscale", "Tailscale"),
)


def _default_checkers(config: Config, timeout: float) -> dict:
    s = config.services
    return {
        "immich": lambda: check_http(s["immich"]["url"], s["immich"]["expect"], timeout),
        "jellyfin": lambda: check_http(s["jellyfin"]["url"], s["jellyfin"]["expect"], timeout),
        "beszel": lambda: check_http(s["beszel"]["url"], s["beszel"]["expect"], timeout),
        "adguard": lambda: check_dns(s["adguard"]["dns_server"], s["adguard"]["dns_name"], timeout),
        "tailscale": lambda: check_tailscale(s["tailscale"]["exe"], timeout),
    }


def _default_metrics_fn(config: Config, timeout: float):
    b = config.beszel
    if not b:
        return lambda: None
    return lambda: fetch_metrics(b["url"], b["email"], b["password"], b["system_name"], timeout)


def _default_backup_fn(config: Config):
    if not config.backup_log:
        return lambda: None
    return lambda: last_backup_date(config.backup_log)


def _safe(fn, default):
    try:
        return fn()
    except Exception:
        return default


class StatusState:
    def __init__(self, config: Config, checkers: dict | None = None, metrics_fn=None,
                 check_timeout: float = 3.0, round_timeout: float | None = None, backup_fn=None):
        # Tope de la ronda entera: red de seguridad por si una comprobación no respeta su propio límite.
        self._round_timeout = check_timeout + 2 if round_timeout is None else round_timeout
        self._checkers = checkers or _default_checkers(config, check_timeout)
        self._metrics_fn = metrics_fn or _default_metrics_fn(config, check_timeout)
        self._backup_fn = backup_fn or _default_backup_fn(config)
        self._lock = threading.Lock()
        self._results = {sid: False for sid, _ in SERVICES}
        self._metrics = None
        self._last_backup = None
        self._checked_at = None

    def refresh(self) -> None:
        """Ejecuta todas las comprobaciones en paralelo y guarda el resultado.

        Lo que no termine dentro del tope de la ronda cuenta como caído o sin datos.
        """
        pool = ThreadPoolExecutor(max_workers=len(SERVICES) + 2)
        try:
            futures = {sid: pool.submit(_safe, self._checkers[sid], False) for sid, _ in SERVICES}
            metrics_future = pool.submit(_safe, self._metrics_fn, None)
            backup_future = pool.submit(_safe, self._backup_fn, None)
            done, _pending = wait([*futures.values(), metrics_future, backup_future],
                                  timeout=self._round_timeout)
            results = {sid: fut in done and fut.result() is True for sid, fut in futures.items()}
            metrics = metrics_future.result() if metrics_future in done else None
            last_backup = backup_future.result() if backup_future in done else None
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
        with self._lock:
            self._results = results
            self._metrics = metrics
            self._last_backup = last_backup
            self._checked_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def snapshot(self) -> dict:
        """Estado público. Solo nombres fijos, ok/caído, cifras y la hora de comprobación."""
        with self._lock:
            return {
                "checked_at": self._checked_at,
                "checking": self._checked_at is None,
                "services": [{"id": sid, "name": name, "ok": self._results[sid]} for sid, name in SERVICES],
                "metrics": dict(self._metrics) if self._metrics else None,
                "last_backup": self._last_backup,
            }


def start_refresher(state, interval_seconds: float, stop: threading.Event) -> threading.Thread:
    """Hilo que llama a state.refresh() cada `interval_seconds` hasta que `stop` se activa."""
    def loop():
        while not stop.is_set():
            try:
                state.refresh()
            except Exception:
                pass
            stop.wait(interval_seconds)

    thread = threading.Thread(target=loop, name="refresher", daemon=True)
    thread.start()
    return thread
