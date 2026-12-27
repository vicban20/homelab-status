from homelab_status.config import Config

SERVICE_IDS = ["immich", "jellyfin", "adguard", "beszel", "tailscale"]


def make_config(port=0, services=None, beszel=None, shutdown=None):
    """Configuración de prueba. Los valores incluyen IPs y credenciales para comprobar que no se filtran."""
    default = {
        "immich": {"url": "http://127.0.0.1:2283/api/server/ping", "expect": "pong"},
        "jellyfin": {"url": "http://127.0.0.1:8096/health", "expect": "Healthy"},
        "beszel": {"url": "http://127.0.0.1:8090/api/health", "expect": "healthy"},
        "adguard": {"dns_server": "192.168.99.7", "dns_name": "example.com"},
        "tailscale": {"exe": "C:\\Program Files\\Tailscale\\tailscale.exe"},
    }
    return Config(port=port, interval_seconds=10, services=services or default, beszel=beszel,
                  shutdown=shutdown)


def all_ok():
    return {name: (lambda: True) for name in SERVICE_IDS}
