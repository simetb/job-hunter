#!/usr/bin/env bash
# Ejecuta una tarea de IA sobre los CV y el perfil, registrada en data/tasks.json.
#
#   Uso: task-agent.sh claude|codex <id de la tarea> [modelo]
#
# Tipos: analisis (oferta frente a CV y perfil), revision (de un CV), cv (generar uno)
# entrevista (una ronda de preguntas para redactar el perfil), perfil (redactarlo a partir de un CV), portales y empresas (recomendar
# dónde buscar) y evaluacion (leer y analizar la oferta de un enlace). Si va bien, la última línea es "RESULTADO: {json}"; si falla, "ERROR: motivo".
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

RUN_DIR="${JOB_HUNTER_RUN_DIR:-$ROOT/.runtime/last-task}"
PROVIDER="${1:-}"
TASK_ID="${2:-}"

comprobar_cli "$PROVIDER"
usar_modelo "${3:-}"
[[ "$TASK_ID" =~ ^[0-9a-f]{32}$ ]] || fail "Identificador de tarea no válido."
TAREA="$(jq -ce --arg id "$TASK_ID" '.[] | select(.id == $id)' "$DATA_DIR/tasks.json")" ||
  fail "La tarea no está en tasks.json."
TIPO="$(jq -r .tipo <<<"$TAREA")"
CVS="$([[ ! -s "$DATA_DIR/cvs.json" ]] || cat "$DATA_DIR/cvs.json")"
CVS="${CVS:-[]}"

# CV que intervienen: en un análisis, los subidos y los generados que sirvan para
# esa oferta; en la entrevista, los subidos; al generar, el principal, por si al perfil le falta algún dato.
case "$TIPO" in
  analisis | evaluacion) FILTRO='.[] | select(.generado == false or .oferta == null or .oferta == $t.oferta_id)' ;;
  revision | perfil) FILTRO='.[] | select(.id == $t.cv_id)' ;;
  cv) FILTRO='.[] | select(.principal and (.generado | not))' ;;
  entrevista) FILTRO='.[] | select(.generado | not)' ;;
  portales | empresas) FILTRO='empty' ;;
  *) fail "Tipo de tarea no admitido." ;;
esac
CV_IDS="$(jq -r --argjson t "$TAREA" "$FILTRO | .id" <<<"$CVS")"

preparar_ejecucion
{
  [[ "$TIPO" != evaluacion ]] || { cat "$ROOT/prompts/analisis-prompt.md"; echo; }
  cat "$ROOT/prompts/$TIPO-prompt.md"
  printf '\n---\n\nFecha de hoy: %s\n\n' "$(date +%F)"
  jq -r 'if .oferta then "<oferta>\n\(.oferta | del(.id, .estado) | tojson)\n</oferta>\n" else "No hay oferta concreta.\n" end' <<<"$TAREA"
  # El análisis previo, si lo hay, aporta los requisitos completos de la oferta.
  [[ "$TIPO" != cv ]] || jq -r --argjson t "$TAREA" '.[]
    | select($t.oferta_id and .tipo == "analisis" and .oferta_id == $t.oferta_id and .resultado)
    | "<requisitos_de_la_oferta>\n\(.resultado.requisitos | map({requisito, obligatorio, estado}) | tojson)\n</requisitos_de_la_oferta>\n"' "$DATA_DIR/tasks.json"
  [[ "$TIPO" != evaluacion ]] || jq -r --slurpfile p "$DATA_DIR/preferences.json" '"Moneda del candidato: \($p[0].moneda // "EUR")\n",
    (.texto // "" | select(. != "") | "<texto_de_la_oferta>\n\(.)\n</texto_de_la_oferta>\n")' <<<"$TAREA"
  # Recomendar portales o empresas abre webs cualesquiera: no recibe datos personales.
  [[ "$TIPO" == portales || "$TIPO" == empresas ]] || bloque_perfil
  [[ "$TIPO" != portales && "$TIPO" != empresas ]] || jq -r '"<busca>\n\({puestos, ubicaciones, nivel_experiencia, tecnologias_preferidas, filtro_personalizado} | tojson)\n</busca>\n"' "$DATA_DIR/preferences.json"
  if [[ "$TIPO" == entrevista ]]; then
    jq -r '"<busca>\n\({puestos, nivel_experiencia, tecnologias_preferidas} | tojson)\n</busca>\n"' "$DATA_DIR/preferences.json"
    jq -r '(.resultado.perfil // empty | "<borrador>\n\(.)\n</borrador>\n"),
      "<respuestas>\n\(.respuestas | map(if .respuesta == "" then .respuesta = "(sin responder)" else . end) | tojson)\n</respuestas>\n"' <<<"$TAREA"
  fi
} >"$RUN_DIR/prompt.md"
for id in $CV_IDS; do
  leer_cv "$id"
  [[ -n "$CV_TEXT" || ("$TIPO" != revision && "$TIPO" != perfil) ]] ||
    fail "El CV no contiene texto, probablemente porque está escaneado. Utiliza un PDF con texto seleccionable."
  [[ -z "$CV_TEXT" ]] || printf '<cv id="%s">\n%s\n</cv>\n\n' "$id" "$CV_TEXT" >>"$RUN_DIR/prompt.md"
done

# Plantilla: un CV de referencia del que se imita la estructura y el aspecto.
PLANTILLA="$DATA_DIR/plantilla.pdf"
if [[ "$TIPO" == cv && -s "$PLANTILLA" ]]; then
  pdftoppm -png -r 80 -l 2 "$PLANTILLA" "$RUN_DIR/plantilla" 2>/dev/null ||
    echo "[aviso] No se puede ver el aspecto de la plantilla; se usa solo su texto."
  for imagen in "$RUN_DIR"/plantilla*.png; do
    [[ ! -f "$imagen" ]] || IMAGENES+=("$imagen")
  done
  {
    printf '<plantilla paginas_en_imagen="%s">\n' "${#IMAGENES[@]}"
    pdftotext -layout "$PLANTILLA" - 2>/dev/null || true
    printf '\n</plantilla>\n\n'
  } >>"$RUN_DIR/prompt.md"
  echo "[inicio] Se imita el formato de la plantilla"
fi

# Consultan la web el análisis y la evaluación, para leer la oferta, y las recomendaciones.
ESQUEMA="$ROOT/runner/$TIPO.schema.json"
if [[ "$TIPO" == evaluacion ]]; then # incluye un análisis completo
  jq --slurpfile analisis "$ROOT/runner/analisis.schema.json" \
    '.properties.analisis = $analisis[0] | .required += ["analisis"]' "$ESQUEMA" >"$RUN_DIR/esquema.json"
  ESQUEMA="$RUN_DIR/esquema.json"
fi
ARGS="SIN_WEB_$PROVIDER[@]"
case "$TIPO" in
  analisis | evaluacion)
    HOST="$(jq -r '.oferta.url // "" | capture("^https://(www\\.)?(?<host>[^/:?#]+)").host' <<<"$TAREA")"
    [[ "$HOST" != *.linkedin.com ]] || HOST="linkedin.com" # la misma oferta, en cualquier país
    permitir_dominios "$HOST"
    # Con el texto pegado por la persona no hace falta abrir nada.
    [[ -n "$(jq -r '.texto // ""' <<<"$TAREA")" ]] || ARGS="WEB_$PROVIDER[@]"
    ;;
  portales | empresas)
    permitir_toda_la_web
    ARGS="WEB_$PROVIDER[@]"
    ;;
esac
lanzar "$PROVIDER" "$ESQUEMA" "${!ARGS}"

jq -e 'type == "object"' "$RUN_DIR/output.json" >/dev/null 2>&1 ||
  fail "$PROVIDER no devolvió un JSON con el formato esperado."
ERROR_IA="$(error_de_la_ia)"
[[ -z "$ERROR_IA" ]] || fail "$ERROR_IA"
echo "RESULTADO: $(jq -c . "$RUN_DIR/output.json")"
