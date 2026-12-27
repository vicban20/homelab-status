# Homelab · panel de inicio y estado

La portada de mi homelab: desde ella entro a cada servicio sin recordar puertos, veo si están en marcha y puedo apagar el equipo. Está escrita en Python sin dependencias externas y es la primera aplicación propia que despliego en mi Mini PC con Windows.

![Captura con datos de ejemplo](docs/captura.png)

## Portada y apagado

- **Portada (`/`):** un cuadro por servicio, con su puerto y un punto verde, rojo o ámbar. La página de estado está en `/estado`.
- **Apagar PC (opcional):** pide confirmación, espera 60 segundos y se puede cancelar. Windows cierra a la fuerza los programas abiertos. No sirve para encender.

El apagado está desactivado salvo que la configuración local lo active con los nombres con los que se abre la página:

```json
"shutdown": { "allowed_hosts": ["nombre-del-equipo"] }
```

No tiene contraseña: quien llegue a la página puede usarlo. **No la publiques en Internet con el apagado activado.**

## Qué muestra la página de estado

- **Servicios en verde o rojo:** Immich, Jellyfin, AdGuard, Beszel y Tailscale, y cuándo se comprobó por última vez.
- **Cifras de cabecera** tomadas de Beszel: CPU, memoria, temperatura y espacio libre del disco del sistema y de los demás discos.
- **Fecha de la última copia de fotos**, leída del registro que deja mi script de copia (opcional, `backup_log` en la configuración).
- Se actualiza sola cada 10 segundos. Si Beszel no responde, las cifras salen como "sin datos" y los servicios se siguen comprobando.

## Cómo funciona

```
Navegador ──► tailscale serve ──► 127.0.0.1:8081 ──► /api/status (JSON)
                                       ▲
              hilo cada 10 s ──────────┘
              ├─ HTTP real a Immich, Jellyfin y Beszel (compara la respuesta, no solo el 200)
              ├─ consulta DNS real a AdGuard
              ├─ `tailscale status --json`
              └─ API de Beszel con un usuario de solo lectura (cifras)
```

Cada comprobación comprueba que el servicio **responde de verdad**, no solo que su proceso exista. Se hacen en paralelo y con un máximo de 3 segundos, así que un servicio colgado no retrasa a los demás.

## Estructura

```
homelab_status/
├── __main__.py            arranque: python -m homelab_status --config <ruta>
├── config.py              carga y validación de la configuración
├── checks.py              comprobaciones HTTP, DNS y Tailscale
├── beszel.py              cliente de solo lectura de Beszel
├── backup.py              fecha de la última copia de fotos
├── net.py                 lectura HTTP con plazo total
├── state.py               ronda de comprobaciones, caché y JSON público
├── server.py              servidor HTTP (API y página)
├── power.py               apagar y cancelar
└── static/                portada (home.html) y estado (status.html)
scripts/
├── run-status.ps1         arranca la app y la relanza si se cae
├── install-task.ps1       tarea programada al iniciar sesión
└── set-beszel-password.ps1  guarda la contraseña sin mostrarla
tests/                     pruebas con servidores falsos
docs/captura.png           captura de la página
config.example.json        plantilla de configuración, sin datos reales
```

## Privacidad

La API devuelve solo nombres fijos de servicio, ok o caído, unas pocas cifras, la fecha de la última copia y la hora de comprobación. No incluye direcciones IP, nombres de equipo ni rutas, y los errores internos no salen nunca. Las direcciones y la contraseña de Beszel están en una configuración local, fuera del repositorio. La app escucha solo en `127.0.0.1`. Las únicas peticiones que no son GET son las de apagar y cancelar, que además exigen venir de la propia página y de un nombre de equipo permitido.

## Ejecutarla

Necesita Python 3.10 o superior y nada más.

```bash
cp config.example.json config.json   # y rellena los valores marcados como CAMBIAR
python3 -m homelab_status --config config.json
python3 -m unittest discover -s tests -t .
```

## Despliegue en Windows

El Mini PC no tiene código de desarrollo: solo una copia del repositorio que se actualiza con `git pull`.

1. `git clone` del repositorio y `config.json` aparte, en una carpeta fuera de la copia.
2. `scripts/set-beszel-password.ps1` guarda la contraseña del usuario de solo lectura sin mostrarla.
3. `scripts/install-task.ps1` registra la tarea que arranca la app al iniciar sesión. `scripts/run-status.ps1` la relanza si se cae.
4. `tailscale serve --bg --http 80 8081` la publica solo dentro de mi red privada de Tailscale.

## Decisiones de diseño

- **Python con la librería estándar:** sin paquetes que mantener, y el despliegue es `git pull`.
- **Nativa en Windows, sin contenedor:** AdGuard y Beszel solo escuchan en `127.0.0.1`, y Tailscale y el disco son de Windows.
- **Cifras desde Beszel:** no duplico las gráficas, que ya están allí.

## Fuera de la v1

Consumo en vatios (Windows no lo expone en este equipo) y publicación a Internet.
