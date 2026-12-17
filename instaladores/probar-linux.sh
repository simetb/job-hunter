#!/bin/sh
# Prueba los paquetes en contenedores limpios: instalar, abrir, crear un PDF, actualizar, cerrar y desinstalar.
#     instaladores/probar-linux.sh [imagen…]
set -eu
salida=$(cd "$(dirname "$0")/salida" && pwd)
for imagen in "${@:-debian:12-slim debian:13-slim ubuntu:22.04 archlinux:latest}"; do for imagen in $imagen; do
echo "=== $imagen"
docker run --rm -i -v "$salida:/salida:ro" "$imagen" sh -eu <<'DENTRO' || { echo "FALLA: $imagen"; exit 1; }
if command -v apt-get >/dev/null; then
    export DEBIAN_FRONTEND=noninteractive
    instalar() { apt-get install -y --reinstall /salida/*.deb; }
    quitar() { apt-get remove -y job-hunter; }
    apt-get update >/dev/null
    apt-get install -y desktop-file-utils >/dev/null 2>&1
else
    instalar() { pacman -U --noconfirm /salida/*.pkg.tar.zst; }
    quitar() { pacman -R --noconfirm job-hunter; }
    pacman -Syu --noconfirm desktop-file-utils >/dev/null 2>&1
fi
instalar >/tmp/instalar.log 2>&1 || { tail -20 /tmp/instalar.log; exit 1; }
desktop-file-validate /usr/share/applications/job-hunter*.desktop
useradd -m persona
cat > /tmp/usar.sh <<'USAR'
set -eu
mkdir -p ~/.nvm/versions/node/v24/bin
job-hunter abrir --sin-navegador --escritorio
casa=~/.local/share/job-hunter
python=$casa/runtime/venv/bin/python
$python --version
$python - <<'PY'
import json, sys, time, urllib.request
def api(ruta, datos=None):
    p = urllib.request.Request(f"http://127.0.0.1:3000/{ruta}", json.dumps(datos).encode() if datos else None, {"Content-Type": "application/json"})
    return urllib.request.urlopen(p, timeout=10).read()
assert b"Job Hunter" in api("")
assert json.loads(api("api/installation")) == {"importar": True}
api("api/tasks", {"tipo": "diagnostico"})
for _ in range(30):
    tarea = json.loads(api("api/tasks"))[0]
    if tarea["estado"] not in ("pendiente", "en_curso"):
        break
    time.sleep(1)
assert tarea["estado"] == "completada" and tarea["resultado"]["agentes"]["claude"]["version"] is None, tarea
sys.path[:0] = ["/usr/share/job-hunter/backend", "/usr/share/job-hunter/runner"]
from weasyprint import HTML
HTML(string="<p>Íñigo Peña, CV de prueba").write_pdf("/tmp/cv.pdf")
import pdf
from pathlib import Path
assert "Íñigo Peña" in pdf.texto(Path("/tmp/cv.pdf"))
print("web, ejecutor y PDF correctos")
PY
antes=$(pgrep -f 'programa.py servir')
job-hunter abrir --sin-navegador >/dev/null
[ "$antes" = "$(pgrep -f 'programa.py servir')" ]
printf '0.9.0 /otra' > $casa/runtime/version
job-hunter abrir --sin-navegador >/dev/null
[ "$antes" != "$(pgrep -f 'programa.py servir')" ] && echo "tras actualizar, se reinicia"
USAR
su persona -c 'sh /tmp/usar.sh'
instalar >/dev/null 2>&1
quitar >/dev/null 2>&1
sleep 8
! pgrep -f 'programa.py servir' && [ ! -e /usr/bin/job-hunter ] && [ ! -e /usr/share/job-hunter/programa.py ]
[ -f ~persona/.local/share/job-hunter/data/preferences.json ] && echo "desinstalado; los datos se conservan"
DENTRO
done; done
