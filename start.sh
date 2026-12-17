#!/usr/bin/env bash
# Construye y levanta la aplicación y el ejecutor local.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

URL="http://localhost:3000"
PID_FILE=.runtime/worker.pid

if [[ "$EUID" -eq 0 ]]; then
  echo "Ejecuta start.sh con tu usuario normal, sin sudo." >&2
  exit 1
fi
for cmd in docker python3 curl jq; do
  command -v "$cmd" >/dev/null || { echo "Falta '$cmd' en el sistema." >&2; exit 1; }
done
command -v claude >/dev/null || command -v codex >/dev/null ||
  echo "Aviso: no se encuentra ni 'claude' ni 'codex'; las búsquedas fallarán." >&2
command -v pdftotext >/dev/null || echo "Aviso: sin 'pdftotext' (poppler) no se podrá usar el CV." >&2

mkdir -p data .runtime
chmod 700 .runtime
if [[ ! -s .runtime/runner-token ]]; then
  (umask 077 && python3 -c 'import secrets; print(secrets.token_hex(32))' >.runtime/runner-token)
fi

HOST_UID="$(id -u)" HOST_GID="$(id -g)" docker compose up --build --detach

echo "Esperando al backend…"
for _ in {1..30}; do
  curl -fsS "$URL/api/health" >/dev/null 2>&1 && break
  sleep 1
done
curl -fsS "$URL/api/health" >/dev/null || {
  echo "El backend no responde. Revisa: docker compose logs" >&2
  exit 1
}

if [[ -f "$PID_FILE" ]] && grep -qsz 'runner/worker.py' "/proc/$(<"$PID_FILE")/cmdline"; then
  echo "El ejecutor local ya estaba en marcha."
else
  nohup python3 "$PWD/runner/worker.py" >>.runtime/worker.log 2>&1 </dev/null &
  echo $! >"$PID_FILE"
  sleep 1
  kill -0 "$(<"$PID_FILE")" 2>/dev/null || {
    echo "El ejecutor local no arrancó. Revisa .runtime/worker.log" >&2
    exit 1
  }
fi

echo
echo "Job Hunter disponible en $URL"
