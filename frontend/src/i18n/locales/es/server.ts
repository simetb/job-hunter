import { serverSearchEs } from './server-search'
import { serverBatchEs } from './server-batch'

/**
 * Spanish text for messages produced by the backend and the runner, which are always English.
 * Key: the exact English message, or a template with `{placeholders}`. Value: the Spanish text,
 * using the same placeholders. Looked up by `translateServerMessage`.
 */
export const serverEs: Record<string, string> = {
  ...serverSearchEs,
  ...serverBatchEs,
  // --- Backend: files and requests ---
  'The CV exceeds 10 MB': 'El CV supera los 10 MB',
  'The file is not a PDF': 'El archivo no es un PDF',
  'Invalid runner token': 'Token del ejecutor no válido',
  'Origin not allowed': 'Origen no permitido',
  'This installation cannot import data.': 'Esta instalación no puede importar datos.',
  'This installation cannot open links.': 'Esta instalación no puede abrir enlaces.',
  'Address not allowed': 'Dirección no permitida',
  'preferences.json is not valid: {reason}': 'preferences.json no es válido: {reason}',
  'results.json is not valid: {reason}': 'results.json no es válido: {reason}',

  // --- Backend: validation reasons (shown after the field name or after "The link") ---
  'not a valid web address, such as infojobs.net': 'no es una dirección web válida, como infojobs.net',
  'a portal is repeated': 'hay un portal repetido',
  'a company is repeated': 'hay una empresa repetida',
  'not a valid https URL': 'no es una dirección https válida',
  'does not point to a job (/jobs/view/...) or a post (/posts/...)':
    'no apunta a una oferta (/jobs/view/...) ni a una publicación (/posts/...)',
  'does not point to a specific job': 'no apunta a una oferta concreta',
  'the posted date is in the future': 'la fecha de publicación es futura',
  'the post identifier is not valid': 'el identificador de la publicación no es válido',
  'the minimum salary exceeds the maximum': 'el salario mínimo supera al máximo',
  'not a valid address': 'no es una dirección válida',
  'not a valid address, such as https://api.openai.com/v1': 'no es una dirección válida, como https://api.openai.com/v1',
  'must start with https://, unless the model runs on this computer':
    'debe empezar por https://, salvo que el modelo se ejecute en este equipo',
  'results.json must contain a list of jobs': 'results.json debe contener una lista de ofertas',

  // --- Backend: conflicts ---
  'Upload a CV first.': 'Sube primero un CV.',
  'That CV no longer exists.': 'Ese CV ya no existe.',
  'There are already {max} CVs. Remove one before adding another.': 'Ya hay {max} CV. Elimina uno antes de añadir otro.',
  'There is no template.': 'No hay ninguna plantilla.',
  'Enter at least one job title and one location in the search settings.':
    'Indica al menos un puesto y una ubicación en la configuración de la búsqueda.',
  'The job is no longer available.': 'La oferta ya no está disponible.',
  'Work is in progress. Wait for it to finish before importing the data.':
    'Hay trabajo en curso. Espera a que termine antes de importar los datos.',
  'A search is already in progress.': 'Ya hay una búsqueda en curso.',
  'The search is no longer active.': 'La búsqueda ya no está activa.',
  'To create a CV per job, complete your professional profile first.':
    'Para crear un CV por oferta, completa antes tu perfil profesional.',
  'The application for "{title}" is already in progress or submitted.':
    'La candidatura para «{title}» ya está en curso o enviada.',
  'That application is no longer awaiting approval.': 'Esa candidatura ya no está pendiente de aprobación.',
  'That application is no longer in the queue.': 'Esa candidatura ya no está en la cola.',
  'That application does not exist.': 'Esa candidatura no existe.',
  'This application is still being prepared.': 'Esa candidatura todavía se está preparando.',
  'Enter the link of the job you want to evaluate.': 'Indica el enlace de la oferta que quieres evaluar.',
  'Add your professional profile first.': 'Añade primero tu perfil profesional.',
  'Choose the job you want to analyze.': 'Elige la oferta que quieres analizar.',
  'Upload a CV or your professional profile first.': 'Sube primero un CV o tu perfil profesional.',
  'A profile is already being created from a CV.': 'Ya se está creando un perfil a partir de un CV.',
  'That task is already in progress.': 'Esa tarea ya está en curso.',
  'Answer the first questions to get started.': 'Responde a las primeras preguntas para empezar.',
  'There is no match improvement in progress.': 'No hay ninguna mejora de compatibilidad en curso.',
  'That evaluation no longer exists.': 'Esa evaluación ya no existe.',
  'Wait for the AI to finish the evaluation.': 'Espera a que la IA termine la evaluación.',
  'There is no profile draft in progress.': 'No hay ningún borrador de perfil en curso.',
  'Wait for the AI to finish the draft.': 'Espera a que la IA termine el borrador.',
  'There is no draft to save yet.': 'Todavía no hay ningún borrador que guardar.',
  'To improve the match, complete your professional profile first.':
    'Para mejorar la compatibilidad, completa antes tu perfil profesional.',
  'A match improvement is already in progress. Finish or discard it.':
    'Ya hay una mejora de compatibilidad en curso. Termínala o descártala.',
  'The AI did not rate all the jobs. Try again.': 'La IA no valoró todas las ofertas. Inténtalo de nuevo.',
  'Wait for the AI to finish this round.': 'Espera a que la IA termine esta ronda.',
  'One of the jobs is not part of this improvement.': 'Una de las ofertas no forma parte de esta mejora.',
  'A CV is already being created for one of the jobs. Wait for it to finish.':
    'Ya se está creando un CV para una de las ofertas. Espera a que termine.',
  'That CV is being reviewed. Wait for it to finish.': 'Ese CV se está revisando. Espera a que termine.',
  'That CV is being used in an application. Wait for it to finish.':
    'Ese CV se está utilizando en una candidatura. Espera a que termine.',

  // --- Backend: task and application errors ---
  'Claude did not report a result.': 'Claude no informó de ningún resultado.',
  'The CV could not be created: {reason}': 'No se pudo crear el CV: {reason}',
  'The local runner restarted.': 'El ejecutor local se reinició.',
  'The local runner restarted during the search.': 'El ejecutor local se reinició durante la búsqueda.',

  // --- Runner ---
  'Cannot find the CV file.': 'No se encuentra el archivo del CV.',
  'Could not read the CV.': 'No se pudo leer el CV.',
  'The external AI returned an error: {reason}': 'La IA externa devolvió un error: {reason}',
  'The external AI does not accept the key or does not give access to the model: {reason}':
    'La IA externa no acepta la clave o no da acceso al modelo: {reason}',
  'The address or the model does not exist on the external AI: {reason}':
    'La dirección o el modelo no existen en la IA externa: {reason}',
  'The external AI answered with error {code}: {reason}': 'La IA externa respondió con el error {code}: {reason}',
  'The address does not respond like an OpenAI-compatible API.':
    'La dirección no responde como una API compatible con OpenAI.',
  'Cannot connect to the external AI: {reason}': 'No se puede conectar con la IA externa: {reason}',
  'Invalid domain: {domain}': 'Dominio no válido: {domain}',
  'There is no portal to search.': 'No hay ningún portal en el que buscar.',
  'Cannot read preferences.json.': 'No se puede leer preferences.json.',
  'The model returned no job with a real link. Try a more capable one.':
    'El modelo no devolvió ninguna oferta con un enlace real. Prueba con uno más capaz.',
  'The agent could not complete the search: {reason}': 'El agente no pudo completar la búsqueda: {reason}',
  'Could not run the work item: {reason}': 'No se pudo ejecutar el trabajo: {reason}',
  '{provider} exited with code {code}: {reason}': '{provider} terminó con el código {code}: {reason}',
  'The agent exited with code {code}.': 'El agente terminó con el código {code}.',
  '{provider} did not return JSON in the expected format.':
    '{provider} no devolvió JSON con el formato esperado.',
  'Invalid task identifier.': 'Identificador de tarea no válido.',
  'The task is not in tasks.json.': 'La tarea no está en tasks.json.',
  'Unsupported task type.': 'Tipo de tarea no admitido.',
  'The model did not finish after opening the maximum number of pages.':
    'El modelo no terminó tras abrir el máximo de páginas.',
  'The model reached its length limit before finishing. Try another model.':
    'El modelo alcanzó su límite de longitud antes de terminar. Prueba con otro modelo.',
  'The job has no valid link.': 'La oferta no tiene un enlace válido.',
  'No Chrome is connected to this account.': 'No hay ningún Chrome conectado a esta cuenta.',
  'Invalid job identifier.': 'Identificador de oferta no válido.',
  'Job {id} is not in applications.json.': 'La oferta {id} no está en applications.json.',
  'Invalid model name.': 'Nombre de modelo no válido.',
  'Cannot read {name}.': 'No se puede leer {name}.',
  'No external AI is configured. Add one in Settings.': 'No hay ninguna IA externa configurada. Añade una en Ajustes.',
  "Could not find the '{provider}' executable. Install it with its Windows installer.":
    "No se encuentra el ejecutable de '{provider}'. Instálalo con su instalador de Windows.",
  "Unsupported provider: '{provider}'. Use claude or codex.": "Proveedor no admitido: '{provider}'. Usa claude o codex.",
  "The '{provider}' CLI is not installed or is not in the PATH.": "La CLI de '{provider}' no está instalada o no está en el PATH.",
  "The '{provider}' CLI is not logged in. Run: {login}": "La CLI de '{provider}' no tiene la sesión iniciada. Ejecuta: {login}",
}
