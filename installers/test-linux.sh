#!/bin/sh
# Tests the packages in clean containers: install, open, create a PDF, update, close and uninstall.
#     installers/test-linux.sh [image…]
set -eu
output=$(cd "$(dirname "$0")/output" && pwd)
for image in "${@:-debian:12-slim debian:13-slim ubuntu:22.04 archlinux:latest}"; do for image in $image; do
echo "=== $image"
docker run --rm -i -v "$output:/output:ro" "$image" sh -eu <<'INSIDE' || { echo "FAILED: $image"; exit 1; }
if command -v apt-get >/dev/null; then
    export DEBIAN_FRONTEND=noninteractive
    install_pkg() { apt-get install -y --reinstall /output/*.deb; }
    remove_pkg() { apt-get remove -y job-hunter; }
    apt-get update >/dev/null
    apt-get install -y desktop-file-utils >/dev/null 2>&1
else
    install_pkg() { pacman -U --noconfirm /output/*.pkg.tar.zst; }
    remove_pkg() { pacman -R --noconfirm job-hunter; }
    pacman -Syu --noconfirm desktop-file-utils >/dev/null 2>&1
fi
install_pkg >/tmp/install.log 2>&1 || { tail -20 /tmp/install.log; exit 1; }
desktop-file-validate /usr/share/applications/job-hunter*.desktop
useradd -m person
cat > /tmp/use.sh <<'USE'
set -eu
mkdir -p ~/.nvm/versions/node/v24/bin
job-hunter open --no-browser --desktop
home=~/.local/share/job-hunter
python=$home/runtime/venv/bin/python
$python --version
$python - <<'PY'
import json, sys, time, urllib.request
def api(path, data=None):
    p = urllib.request.Request(f"http://127.0.0.1:3000/{path}", json.dumps(data).encode() if data else None, {"Content-Type": "application/json"})
    return urllib.request.urlopen(p, timeout=10).read()
assert b"Job Hunter" in api("")
assert json.loads(api("api/installation")) == {"can_import": True, "desktop_alerts": True}
api("api/tasks", {"type": "diagnostics"})
for _ in range(30):
    task = json.loads(api("api/tasks"))[0]
    if task["status"] not in ("pending", "running"):
        break
    time.sleep(1)
assert task["status"] == "completed" and task["result"]["agents"]["claude"]["version"] is None, task
sys.path[:0] = ["/usr/share/job-hunter/backend", "/usr/share/job-hunter/runner"]
from weasyprint import HTML
HTML(string="<p>Íñigo Peña, test CV").write_pdf("/tmp/cv.pdf")
import pdf
from pathlib import Path
assert "Íñigo Peña" in pdf.extract_text(Path("/tmp/cv.pdf"))
print("web, runner and PDF correct")
PY
before=$(pgrep -f 'launcher.py serve')
job-hunter open --no-browser >/dev/null
[ "$before" = "$(pgrep -f 'launcher.py serve')" ]
printf '0.9.0 /other' > $home/runtime/version
job-hunter open --no-browser >/dev/null
[ "$before" != "$(pgrep -f 'launcher.py serve')" ] && echo "restarted after the update"
USE
su person -c 'sh /tmp/use.sh'
install_pkg >/dev/null 2>&1
remove_pkg >/dev/null 2>&1
sleep 8
! pgrep -f 'launcher.py serve' && [ ! -e /usr/bin/job-hunter ] && [ ! -e /usr/share/job-hunter/launcher.py ]
[ -f ~person/.local/share/job-hunter/data/preferences.json ] && echo "uninstalled; the data is kept"
INSIDE
done; done
