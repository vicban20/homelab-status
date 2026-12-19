"""Arranque: python -m homelab_status --config <ruta>"""
import argparse
import sys
import threading

from homelab_status.config import ConfigError, load_config
from homelab_status.server import make_server
from homelab_status.state import StatusState, start_refresher


def main(argv: list[str]) -> int:
    # La carpeta de usuario de Windows puede contener caracteres no ASCII (por ejemplo "ñ").
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    parser = argparse.ArgumentParser(prog="homelab_status")
    parser.add_argument("--config", required=True, help="ruta del archivo de configuración")
    args = parser.parse_args(argv)

    try:
        config = load_config(args.config)
    except ConfigError as err:
        print("Error de configuración: %s" % err, file=sys.stderr)
        return 1

    state = StatusState(config)
    try:
        server = make_server(config, state)
    except OSError:
        print("No se pudo abrir el puerto %d (¿ya está en uso?)." % config.port, file=sys.stderr)
        return 1

    stop = threading.Event()
    start_refresher(state, config.interval_seconds, stop)
    print("Página de estado escuchando en el puerto %d." % config.port, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
