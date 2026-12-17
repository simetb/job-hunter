/**
 * Spanish text for the search progress log lines and search errors written by the runner and the
 * backend. Merged into `serverEs` by `server.ts`. Log lines keep their `[marker]` prefix.
 */
export const serverSearchEs: Record<string, string> = {
  // --- Log lines (runner) ---
  '[start] Claude Code, model {model}': '[start] Claude Code, modelo {model}',
  '[start] Launching {version}, model {model}': '[start] Iniciando {version}, modelo {model}',
  '[start] External AI, model {model}': '[start] IA externa, modelo {model}',
  '[start] The template format is imitated': '[start] Se imita el formato de la plantilla',
  '[start] Preparing application {id} in Chrome': '[start] Preparando la propuesta {id} en Chrome',
  '[wait] The portal limits requests: pausing for 10 seconds':
    '[wait] El portal limita las peticiones: pausa de 10 segundos',
  '[wait] The external AI answered {code}: pausing for {seconds} seconds':
    '[wait] La IA externa respondió {code}: pausa de {seconds} segundos',
  '[choose] Several Chrome browsers are connected: click «Connect» on the one you want to use':
    '[choose] Hay varios Chrome conectados: pulsa «Conectar» en el que quieras usar',
  '[warning] Tool not allowed: {tool}': '[warning] Herramienta no permitida: {tool}',
  '[warning] A CV contains no text (is it scanned?).': '[warning] Un CV no contiene texto (¿está escaneado?).',
  '[warning] Jobs discarded because their link was on no page: {count}':
    '[warning] Ofertas descartadas porque su enlace no aparecía en ninguna página: {count}',
  '[warning] Cannot see the look of the template; only its text is used.':
    '[warning] No se puede ver el aspecto de la plantilla; solo se usa su texto.',
  '[warning] The model does not support images: only the template text is used.':
    '[warning] El modelo no admite imágenes: solo se usa el texto de la plantilla.',
  '[warning] The response does not have the expected format; asking again':
    '[warning] La respuesta no tiene el formato esperado; se vuelve a pedir',
  '[usage] {input} input tokens and {output} output tokens':
    '[usage] {input} tokens de entrada y {output} tokens de salida',
  '[done] results.json generated with {count} jobs': '[done] results.json generado con {count} ofertas',
  // --- Log lines (backend validation) ---
  '[validation] {count} of {total} jobs accepted': '[validation] {count} de {total} ofertas aceptadas',
  '[validation] Discarded {reason}': '[validation] Descartada: {reason}',

  // --- Search errors (runner) ---
  'Cannot read {name}.': 'No se puede leer {name}.',
  'Cannot find the CV file.': 'No se encuentra el archivo del CV.',
  'Could not read the CV.': 'No se pudo leer el CV.',
  'Cannot read preferences.json.': 'No se puede leer preferences.json.',
  '{provider} did not return JSON in the expected format.': '{provider} no devolvió JSON con el formato esperado.',
  'The model returned no job with a real link. Try a more capable one.':
    'El modelo no devolvió ninguna oferta con un enlace real. Prueba con uno más capaz.',
  'The agent could not complete the search: {reason}': 'El agente no pudo completar la búsqueda: {reason}',
  'There is no portal to search.': 'No hay ningún portal donde buscar.',
  'Invalid domain: {domain}': 'Dominio no válido: {domain}',
  'Invalid model name.': 'Nombre de modelo no válido.',
  "Could not find the '{provider}' executable. Install it with its Windows installer.":
    "No se encuentra el ejecutable de '{provider}'. Instálalo con su instalador de Windows.",
  "Unsupported provider: '{provider}'. Use claude or codex.": "Proveedor no admitido: '{provider}'. Usa claude o codex.",
  "The '{provider}' CLI is not installed or is not in the PATH.":
    "La CLI de '{provider}' no está instalada o no está en el PATH.",
  "The '{provider}' CLI is not logged in. Run: {command}": "La CLI de '{provider}' no tiene la sesión iniciada. Ejecuta: {command}",
  '{provider} exited with code {code}: {reason}': '{provider} terminó con el código {code}: {reason}',
  'The {minutes}-minute limit was exceeded.': 'Se superó el límite de {minutes} minutos.',
  'The agent exited with code {code}.': 'El agente terminó con el código {code}.',
  'No external AI is configured. Add one in Settings.': 'No hay ninguna IA externa configurada. Añade una en Ajustes.',
  'The external AI returned an error: {reason}': 'La IA externa devolvió un error: {reason}',
  'The external AI rejected the request: {reason}': 'La IA externa rechazó la petición: {reason}',
  'The external AI does not accept the key or does not give access to the model: {reason}':
    'La IA externa no acepta la clave o no da acceso al modelo: {reason}',
  'The address or the model does not exist on the external AI: {reason}':
    'La dirección o el modelo no existen en la IA externa: {reason}',
  'The external AI answered with error {code}: {reason}': 'La IA externa respondió con el error {code}: {reason}',
  'The address does not respond like an OpenAI-compatible API.':
    'La dirección no responde como una API compatible con OpenAI.',
  'Cannot connect to the external AI: {reason}': 'No se puede conectar con la IA externa: {reason}',
  'The model did not finish after opening the maximum number of pages.':
    'El modelo no terminó tras abrir el máximo de páginas.',
  'The model reached its length limit before finishing. Try another model.':
    'El modelo alcanzó su límite de longitud antes de terminar. Prueba con otro modelo.',

  // --- Search errors (backend) ---
  'The local runner stopped responding during the search.':
    'El ejecutor local dejó de responder durante la búsqueda.',
  'The local runner stopped responding.': 'El ejecutor local dejó de responder.',
  'The local runner restarted during the search.': 'El ejecutor local se reinició durante la búsqueda.',
  'The local runner restarted.': 'El ejecutor local se reinició.',
  'The AI did not produce a valid results.json: {reason}': 'La IA no generó un results.json válido: {reason}',
}
