#!/usr/bin/env bash
# Detiene el ejecutor local (y la búsqueda en curso) y los contenedores.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

PID_FILE=.runtime/worker.pid

if [[ -f "$PID_FILE" ]]; then
  PID="$(<"$PID_FILE")"
  # Comprueba que el PID sigue siendo nuestro ejecutor antes de terminarlo.
  if grep -qsz 'runner/worker.py' "/proc/$PID/cmdline"; then
    kill "$PID"
    for _ in {1..20}; do
      kill -0 "$PID" 2>/dev/null || break
      sleep 1
    done
  fi
  rm -f "$PID_FILE"
fi

docker compose down
echo "Job Hunter detenido."
