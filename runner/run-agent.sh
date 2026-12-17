#!/usr/bin/env bash
# Ejecuta una búsqueda con la CLI de IA indicada y genera data/results.json.
#
#   Uso: run-agent.sh claude|codex [modelo]
#
# Escribe el progreso en stdout. Si falla, la última línea empieza por "ERROR:",
# el código de salida es distinto de 0 y results.json queda intacto.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

# Última ejecución (prompt, eventos y stderr), para diagnosticar fallos.
RUN_DIR="${JOB_HUNTER_RUN_DIR:-$ROOT/.runtime/last-run}"
SCHEMA="$ROOT/runner/results.schema.json"

PROVIDER="${1:-}"
comprobar_cli "$PROVIDER"
usar_modelo "${2:-}"
[[ -r "$DATA_DIR/preferences.json" ]] || fail "No se puede leer preferences.json."
preparar_ejecucion

# --- Prompt: instrucciones + preferencias + CV principal + perfil ----------------

CV_TEXT=""
if [[ -s "$DATA_DIR/cvs.json" ]]; then
  CV_ID="$(jq -r 'map(select(.principal))[0].id // empty' "$DATA_DIR/cvs.json")"
  [[ -z "$CV_ID" ]] || leer_cv "$CV_ID"
fi

TIPOS="$(jq -r '.tipos_busqueda // ["ofertas"] | join(" ")' "$DATA_DIR/preferences.json")"
{
  cat "$ROOT/prompts/agent-prompt.md"
  [[ "$TIPOS" != *publicaciones* ]] || { echo; cat "$ROOT/prompts/publicaciones-prompt.md"; }
  printf '\n---\n\nFecha de hoy: %s\n\n<preferences.json>\n' "$(date +%F)"
  jq '{tipos_busqueda: ["ofertas"], portales: [{nombre: "LinkedIn", dominio: "linkedin.com"}]} + del(.modelos)' "$DATA_DIR/preferences.json"
  printf '\n</preferences.json>\n\n'
  if [[ -n "$CV_TEXT" ]]; then
    printf '<cv.pdf>\n%s\n</cv.pdf>\n\n' "$CV_TEXT"
  else
    printf 'No hay CV disponible.\n\n'
  fi
  bloque_perfil
  if [[ -s "$DATA_DIR/applications.json" ]]; then
    jq -r 'if length > 0 then "<ya_aplicadas>\n\([.[:200][].oferta | {puesto, empresa, url}] | tojson)\n</ya_aplicadas>\n" else empty end' "$DATA_DIR/applications.json"
  fi
} >"$RUN_DIR/prompt.md"

# Las publicaciones son de LinkedIn, aunque no se busquen ofertas en ese portal.
DOMINIOS=()
[[ "$TIPOS" != *ofertas* ]] ||
  mapfile -t DOMINIOS < <(jq -r '[(.portales // [{dominio: "linkedin.com"}])[].dominio, (.empresas // [] | .[] | objects | .web // empty)]
    | unique[]' "$DATA_DIR/preferences.json")
[[ "$TIPOS" != *publicaciones* || " ${DOMINIOS[*]} " == *" linkedin.com "* ]] || DOMINIOS+=(linkedin.com)
permitir_dominios "${DOMINIOS[@]}"
WEB="WEB_$PROVIDER[@]"
lanzar "$PROVIDER" "$SCHEMA" "${!WEB}"

# --- Resultado -----------------------------------------------------------------

jq -e '.ofertas | type == "array"' "$RUN_DIR/output.json" >/dev/null 2>&1 ||
  fail "$PROVIDER no devolvió un JSON con el formato esperado."

jq -r '"[resumen] \(.resumen | gsub("\\s+"; " "))"' "$RUN_DIR/output.json"
AGENT_ERROR="$(error_de_la_ia)"
TOTAL="$(jq '.ofertas | length' "$RUN_DIR/output.json")"
if [[ -n "$AGENT_ERROR" ]]; then
  [[ "$TOTAL" -gt 0 ]] || fail "El agente no pudo completar la búsqueda: $AGENT_ERROR"
  echo "[aviso] $AGENT_ERROR"
fi

# Sustitución atómica: la web nunca ve un archivo a medias.
TMP="$(mktemp "$DATA_DIR/.results.XXXXXX")"
trap 'rm -f "$TMP"' EXIT
jq '.ofertas' "$RUN_DIR/output.json" >"$TMP"
mv "$TMP" "$DATA_DIR/results.json"
echo "[fin] results.json generado con $TOTAL ofertas"
