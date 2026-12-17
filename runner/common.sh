# Funciones compartidas por los scripts de los agentes. Se carga con `source`.
# shellcheck shell=bash
umask 077

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA_DIR="${JOB_HUNTER_DATA_DIR:-$ROOT/data}"

# Si la aplicación se arrancó desde una sesión de Claude Code, evita que la
# nueva ejecución se considere parte de ella. No afecta a la autenticación.
unset CLAUDECODE CLAUDE_CODE_CHILD_SESSION CLAUDE_CODE_SESSION_ID CLAUDE_CODE_ENTRYPOINT

fail() {
  echo "ERROR: $*"
  exit 1
}

# comprobar_cli <claude|codex>
comprobar_cli() {
  local cli="$1" login estado
  case "$cli" in
    claude) login="claude auth login" estado=(claude auth status) ;;
    codex) login="codex login" estado=(codex login status) ;;
    *) fail "Proveedor no admitido: '$cli'. Usa claude o codex." ;;
  esac
  command -v jq >/dev/null || fail "Falta 'jq' en el sistema anfitrión."
  command -v "$cli" >/dev/null || fail "La CLI '$cli' no está instalada o no está en el PATH."
  "${estado[@]}" >/dev/null 2>&1 || fail "La CLI '$cli' no tiene una sesión iniciada. Ejecuta: $login"
}

# usar_modelo <modelo>: el que usará `lanzar`. Vacío: el predeterminado de la CLI.
MODELO=""
usar_modelo() {
  [[ -z "$1" || "$1" =~ ^[A-Za-z0-9][][A-Za-z0-9._-]{0,79}$ ]] || fail "Nombre de modelo no válido."
  MODELO="$1"
}

# leer_cv <id>: deja en CV_TEXT el texto del CV, o una cadena vacía si no contiene texto.
leer_cv() {
  [[ "$1" =~ ^[0-9a-f]{32}$ && -f "$DATA_DIR/cvs/$1.pdf" ]] || fail "No se encuentra el archivo del CV."
  command -v pdftotext >/dev/null || fail "Falta 'pdftotext' (paquete poppler) para leer los CV."
  CV_TEXT="$(pdftotext -layout "$DATA_DIR/cvs/$1.pdf" - 2>/dev/null)" || fail "No se pudo leer el CV."
  if [[ -z "${CV_TEXT//[[:space:]]/}" ]]; then
    echo "[aviso] Un CV no contiene texto (¿está escaneado?)."
    CV_TEXT=""
  fi
}

# Escribe el perfil profesional, si existe, como bloque para el prompt.
bloque_perfil() {
  if [[ -s "$DATA_DIR/profile.md" ]]; then
    printf '<perfil>\n%s\n</perfil>\n\n' "$(cat "$DATA_DIR/profile.md")"
  else
    printf 'No hay perfil profesional disponible.\n\n'
  fi
}

# error_de_la_ia: el campo `error` de la respuesta, o nada. A veces la IA escribe el nulo como
# texto («{{null}}») en lugar de dejarlo vacío.
error_de_la_ia() {
  jq -r '.error? // "" | gsub("\\s+"; " ") | if test("^\\W*(null|none)?\\W*$"; "i") then "" else . end' "$RUN_DIR/output.json"
}

# --- Ejecución de las CLI --------------------------------------------------------
# Nunca reciben shell, lectura de archivos, los MCP del usuario ni la configuración personal del
# usuario. Las herramientas adicionales se indican en cada llamada.

# Con web tienen además `esperar`, una pausa de 10 s para los límites de peticiones (429). Como
# --safe-mode desactiva cualquier servidor MCP, ahí se aísla con opciones equivalentes.
ESPERA="$ROOT/runner/espera_mcp.py"
export CLAUDE_CODE_DISABLE_AUTO_MEMORY=1
# Codex no permite limitar los dominios: consulta una copia indexada, no las webs.
WEB_claude=()
_web_claude() {
  WEB_claude=(
    --restricted --setting-sources "" --disable-slash-commands
    --mcp-config "{\"mcpServers\": {\"espera\": {\"command\": \"python3\", \"args\": [\"$ESPERA\"]}}}"
    --tools "WebSearch,WebFetch"
    --allowedTools "WebSearch,mcp__espera__esperar,$1"
    --disallowedTools "WebFetch(domain:localhost),WebFetch(domain:127.0.0.1)"
  )
}

# permitir_dominios <dominio…>: las únicas webs que podrá abrir Claude, con sus subdominios.
permitir_dominios() {
  local dominio permisos=""
  [[ $# -gt 0 ]] || fail "No hay ningún portal en el que buscar."
  for dominio in "$@"; do
    [[ "$dominio" =~ ^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,24}$ ]] || fail "Dominio no válido: $dominio"
    permisos+="WebFetch(domain:$dominio),WebFetch(domain:*.$dominio),"
  done
  _web_claude "${permisos%,}"
}

# Solo para tareas que no reciben datos personales.
permitir_toda_la_web() { _web_claude "WebFetch"; }

WEB_codex=(
  --config web_search=live
  --config 'mcp_servers.espera.command="python3"'
  --config "mcp_servers.espera.args=[\"$ESPERA\"]"
)
SIN_WEB_claude=(--safe-mode --tools "")
SIN_WEB_codex=(--config web_search=disabled)

cli_claude() {
  local esquema="$1"
  shift
  claude --print \
    --strict-mcp-config --no-session-persistence \
    --permission-mode dontAsk \
    --output-format stream-json --verbose \
    --json-schema "$(cat "$esquema")" "$@"
}

cli_codex() {
  local esquema="$1"
  shift
  codex exec \
    --ephemeral --ignore-user-config --ignore-rules --skip-git-repo-check \
    --sandbox read-only \
    --disable shell_tool --disable unified_exec --disable apps --disable plugins \
    --config approval_policy=never \
    --output-schema "$esquema" --output-last-message "$RUN_DIR/output.json" \
    --json "$@" -
}

# Imágenes PNG que acompañan al prompt. Van dentro del mensaje: el agente no lee archivos.
IMAGENES=()

# Escribe el mensaje de entrada de Claude con el prompt y las imágenes.
entrada_con_imagenes() {
  local imagen
  for imagen in "${IMAGENES[@]}"; do
    base64 -w0 "$imagen" | jq -Rc '{type: "image", source: {type: "base64", media_type: "image/png", data: .}}'
  done | jq -sc --rawfile texto "$RUN_DIR/prompt.md" \
    '{type: "user", message: {role: "user", content: ([{type: "text", text: $texto}] + .)}}'
}

# preparar_ejecucion: vacía RUN_DIR y crea el directorio de trabajo del agente.
preparar_ejecucion() {
  rm -rf "$RUN_DIR"
  mkdir -p "$RUN_DIR/workdir"
}

# lanzar <claude|codex> <esquema> [argumentos…]
# Ejecuta $RUN_DIR/prompt.md, muestra el progreso y deja la respuesta en
# $RUN_DIR/output.json. Termina con `fail` si la CLI falla.
lanzar() {
  local cli="$1" esquema="$2" formato="FORMAT_$1" entrada="$RUN_DIR/prompt.md" estado error imagen
  shift 2
  [[ -z "$MODELO" ]] || set -- --model "$MODELO" "$@"
  if [[ ${#IMAGENES[@]} -gt 0 ]]; then
    if [[ "$cli" == claude ]]; then
      entrada="$RUN_DIR/entrada.jsonl"
      entrada_con_imagenes >"$entrada"
      set -- --input-format stream-json "$@"
    else
      for imagen in "${IMAGENES[@]}"; do set -- "--image=$imagen" "$@"; done
    fi
  fi
  echo "[inicio] Lanzando $("$cli" --version 2>/dev/null | head -n1), modelo ${MODELO:-predeterminado}"
  set +e
  (cd "$RUN_DIR/workdir" && "cli_$cli" "$esquema" "$@") <"$entrada" 2>"$RUN_DIR/stderr.log" |
    tee "$RUN_DIR/events.jsonl" |
    jq --unbuffered -Rr "${!formato}"
  estado="${PIPESTATUS[0]}"
  set -e
  sed 's/^/[stderr] /' "$RUN_DIR/stderr.log" | tail -n 50

  if [[ "$cli" == claude ]]; then
    error="$(jq -Rr 'fromjson? | select(.type == "result" and (.is_error or .subtype != "success")) | .result // .subtype' "$RUN_DIR/events.jsonl")"
    jq -R 'fromjson? | select(.type == "result") | .structured_output // empty' "$RUN_DIR/events.jsonl" >"$RUN_DIR/output.json"
  else
    error="$(jq -Rr 'fromjson? | select(.type == "turn.failed") | .error.message' "$RUN_DIR/events.jsonl")"
  fi
  if [[ "$estado" -ne 0 || -n "$error" ]]; then
    [[ -n "$error" ]] || error="$(tail -n 1 "$RUN_DIR/stderr.log")"
    fail "$cli terminó con código $estado: ${error//$'\n'/ }"
  fi
}

# Convierte los eventos JSONL de Claude en líneas de log legibles.
FORMAT_claude='
  def corta: gsub("\\s+"; " ") | .[:500];
  fromjson? |
  if .type == "system" and .subtype == "init" then "[inicio] Claude Code, modelo \(.model)"
  elif .type == "assistant" then .message.content[]? |
    if .type == "text" then .text | split("\n")[] | select(test("\\S")) | "[agente] \(.[:1000])"
    elif .type == "tool_use" and .name == "WebSearch" then "[buscar] \(.input.query | corta)"
    elif .type == "tool_use" and .name == "WebFetch" then "[abrir] \(.input.url | corta)"
    elif .type == "tool_use" and .name == "mcp__espera__esperar" then "[espera] El portal limita las peticiones: pausa de 10 segundos"
    elif .type == "tool_use" and (.name | startswith("mcp__claude-in-chrome__")) then
      "[chrome] \(.name | sub("^mcp__claude-in-chrome__"; "")) \(.input | .url // .action // .query // "" | corta)"
    else empty end
  elif .type == "user" then .message.content | arrays | .[] |
    select(.type == "tool_result") | .content | if type == "array" then map(.text? // "") | join(" ") else tostring end |
    select(test("^(Browser extension is not|The server returned HTTP|Permission to use|Error|<tool_use_error>)")) | "[aviso] \(corta)"
  else empty end'

# Lo mismo para los de Codex.
FORMAT_codex='
  def corta: gsub("\\s+"; " ") | .[:500];
  fromjson? |
  if .type == "thread.started" then "[inicio] Codex CLI"
  elif .type == "item.completed" and .item.type == "agent_message" then
    .item.text | select(startswith("{") | not) | split("\n")[] | select(test("\\S")) | "[agente] \(.[:1000])"
  elif .type == "item.started" and .item.type == "mcp_tool_call" and .item.tool == "esperar" then
    "[espera] El portal limita las peticiones: pausa de 10 segundos"
  elif .type == "item.completed" and .item.type == "web_search" then .item |
    if .action.type == "open_page" then "[abrir] \(.action.url // .query | corta)"
    elif .action.type == "search" then "[buscar] \(.action.query // (.action.queries // [] | join(" | ")) | corta)"
    else .results[]?.url // empty | "[abrir] \(corta)" end
  elif .type == "item.completed" and .item.type == "error" then "[aviso] \(.item.message | corta)"
  elif .type == "error" then "[aviso] \(.message // "" | corta)"
  else empty end'
