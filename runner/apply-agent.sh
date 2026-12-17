#!/usr/bin/env bash
# Prepara con Claude Code una candidatura en el Chrome del usuario, sin enviarla.
#
#   Uso: apply-agent.sh <identificador de la oferta> [modelo]
#
# La oferta debe constar en data/applications.json. Si va bien, la última línea es
# "RESULTADO: {json}"; si falla, "ERROR: motivo" y código de salida distinto de 0.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

RUN_DIR="${JOB_HUNTER_RUN_DIR:-$ROOT/.runtime/last-apply}"
JOB_ID="${1:-}"

[[ "$JOB_ID" =~ ^([0-9]{6,20}|[0-9a-f]{16})$ ]] || fail "Identificador de oferta no válido."
comprobar_cli claude
usar_modelo "${2:-}"
OFERTA="$(jq -e --arg id "$JOB_ID" '.[] | select(.id == $id) | .oferta | {puesto, empresa, ubicacion, portal, url}' "$DATA_DIR/applications.json")" ||
  fail "La oferta $JOB_ID no está en applications.json."

URL="$(jq -r '.url // ""' <<<"$OFERTA")"
[[ "$URL" == https://* ]] || fail "La oferta no tiene un enlace válido."

CV_ID="$(jq -r --arg id "$JOB_ID" '.[] | select(.id == $id) | .cv.id // empty' "$DATA_DIR/applications.json")"

preparar_ejecucion
leer_cv "$CV_ID"

# La empresa ve el nombre del archivo, y el agente solo tiene acceso a esta copia.
NOMBRE="$(jq -r --arg id "$CV_ID" '.[] | select(.id == $id) | .archivo
  | rtrimstr(".pdf") | gsub("[^\\p{L}\\p{N}]+"; "-") | .[:80] | ltrimstr("-") | rtrimstr("-")' "$DATA_DIR/cvs.json")"
ADJUNTO="$RUN_DIR/cv/${NOMBRE:-CV}.pdf"
mkdir "$RUN_DIR/cv"
cp "$DATA_DIR/cvs/$CV_ID.pdf" "$ADJUNTO"

{
  cat "$ROOT/prompts/apply-prompt.md"
  printf '\n---\n\nURL de la oferta: %s\n' "$URL"
  printf 'Archivo que debes adjuntar: %s\n\n' "$ADJUNTO"
  printf '<oferta>\n%s\n</oferta>\n\n<cv.pdf>\n%s\n</cv.pdf>\n' "$OFERTA" "${CV_TEXT:-(sin texto legible)}"
} >"$RUN_DIR/prompt.md"

# Solo las herramientas de Chrome necesarias: sin JavaScript, shell ni archivos.
CHROME=""
for tool in tabs_context_mcp tabs_create_mcp navigate read_page get_page_text find form_input computer file_upload; do
  CHROME+="mcp__claude-in-chrome__$tool,"
done

echo "[inicio] Preparando la candidatura $JOB_ID en Chrome"
lanzar claude "$ROOT/runner/apply.schema.json" \
  --safe-mode --chrome --add-dir "$RUN_DIR/cv" --tools "ToolSearch" --allowedTools "${CHROME%,}"

jq -e '.pendientes | type == "array"' "$RUN_DIR/output.json" >/dev/null 2>&1 ||
  fail "claude no devolvió un JSON con el formato esperado."
AGENT_ERROR="$(error_de_la_ia)"
[[ -z "$AGENT_ERROR" ]] || fail "$AGENT_ERROR"
echo "RESULTADO: $(jq -c '{estado, resumen: .resumen[:1500], pendientes: [.pendientes[:12][] | .[:160]]}' "$RUN_DIR/output.json")"
