<img src="marca/job_hunter_logo.png" alt="Job Hunter" width="420">

# Job Hunter

PoC que busca empleo en LinkedIn y en los portales que elijas con la IA que elijas (Claude Code, Codex o una externa por API) y muestra las ofertas en una web local.

## Instalar

| Sistema | Archivo | Cómo |
|---|---|---|
| Windows 10 y 11 | `JobHunter-<versión>-instalar.exe` | Doble clic. No pide permisos de administrador |
| Debian 12 o posterior, Ubuntu 22.04 o posterior | `job-hunter_<versión>_all.deb` | `sudo apt install ./job-hunter_<versión>_all.deb` |
| Arch y derivadas | `job-hunter-<versión>-1-any.pkg.tar.zst` | `sudo pacman -U job-hunter-<versión>-1-any.pkg.tar.zst` |
| Otros | Código | Con Docker, o sin él como se explica abajo |

Crean en el menú «Job Hunter», que lo abre en su propia ventana, y «Cerrar Job Hunter». Al cerrar la ventana también se cierra el programa; si hay trabajos en curso, cuando terminen.

La ventana utiliza el motor de Chrome, Edge, Chromium o Brave, con un perfil aparte; las ofertas se abren en tu navegador habitual. Si no hay ninguno, por ejemplo si solo tienes Firefox, se abre como una web. `job-hunter abrir --navegador` la abre siempre así, y `JOB_HUNTER_NAVEGADOR` indica qué programa utilizar.

- **Windows.** El instalador no está firmado: SmartScreen puede avisar de que la aplicación no es conocida («Más información» → «Ejecutar de todas formas»). Incluye Python y Pango.
- **Linux.** El primer arranque necesita internet y puede tardar unos minutos: instala las dependencias de Python en tu carpeta de datos. También se abre y se cierra con `job-hunter abrir` y `job-hunter cerrar`.
- **Actualizar.** Instala la versión nueva encima. Si hay trabajos en marcha en Linux, la anterior sigue abierta hasta que terminen y vuelvas a abrirlo; en Windows, el instalador la cierra.
- **Desinstalar.** Como cualquier otro programa. Tus datos se conservan en la carpeta que se indica más abajo.

Para construir los instaladores: `python3 instaladores/construir.py`. Quedan en `instaladores/salida`. `instaladores/probar-linux.sh` prueba los de Linux en contenedores limpios de Debian 12 y 13, Ubuntu 22.04 y Arch. La versión está en `VERSION`.

## Usar el código directamente

Hay dos formas de usarlo, con las mismas funciones y en la misma dirección, http://jobhunter.localhost:3000. Es una dirección de tu propio equipo: los navegadores actuales la reconocen sin configurar nada. Si el tuyo no la abre, usa http://localhost:3000. No pueden estar abiertas a la vez.

| | Sin Docker | Con Docker |
|---|---|---|
| Abrir | `python3 programa.py abrir` | `python3 job_hunter.py iniciar` o `./start.sh` |
| Cerrar (interrumpe el trabajo en curso) | `python3 programa.py cerrar` | `python3 job_hunter.py detener` o `./stop.sh` |
| Datos | Carpeta de datos del usuario (ver abajo) | `data/`, junto al código |
| Registro | `runtime/programa.log` | `.runtime/worker.log` y `docker compose logs` |

### Requisitos

- Python 3.10 o posterior (en Debian y Ubuntu, también el paquete `python3-venv`).
- Una IA, la que prefieras: `claude` o `codex` en el PATH, con la sesión iniciada (`claude auth login` o `codex login`), o una [externa por API](#ia-externa-por-api). Aplicar en Chrome requiere Claude Code.
- Sin Docker: Pango, que maqueta los CV (`libpango-1.0-0`, `libpangoft2-1.0-0` y `libharfbuzz-subset0` en Debian; `pango` en Arch), y la web compilada: `cd frontend && npm ci && npm run build`.
- Con Docker: Docker con Compose.

El primer arranque instala las dependencias de Python en un entorno propio. Comprobado en Linux y, sin Docker, en Windows 11; allí, con Chrome, solo se ha probado abrir y leer una página, no preparar una propuesta completa. En macOS no se ha probado nada.

La primera vez se abre «Primeros pasos», que comprueba los agentes de IA instalados y sus sesiones, permite añadir el CV o el perfil, o importar los datos de otra instalación (solo sin Docker), y comprueba la conexión con Chrome. Después se abre desde «Ajustes» → «Comprobar la instalación».

## Datos de la versión sin Docker

| Sistema | Carpeta |
|---|---|
| Linux | `~/.local/share/job-hunter` |
| Windows | `%LOCALAPPDATA%\JobHunter` |
| macOS | `~/Library/Application Support/JobHunter` |

Dentro están `data/` y `runtime/`, que equivale a `.runtime/` en el resto de este documento. Para traer los datos de otra instalación, con las dos cerradas:

```bash
python3 programa.py importar <carpeta de la otra instalación>
```

La otra instalación no cambia. Si ya hay datos, hace falta `--sustituir`, que conserva los anteriores en `data.anterior-<fecha>`.

`JOB_HUNTER_HOME` cambia la carpeta y `JOB_HUNTER_PUERTO`, el puerto. Las dos deben tener el mismo valor al abrir y al cerrar.

## Cómo funciona

```text
Navegador ──> frontend (nginx, 127.0.0.1:3000) ──> backend (FastAPI) ──> data/*.json
                                                       ▲                     ▲
                    runner/worker.py (anfitrión) ──────┘                     │
                         └── agente.py ──> claude | codex ───────────────────┘
```

Sin Docker, `programa.py` hace de frontend y de backend en un solo proceso y mantiene en marcha `worker.py`. Si el programa desaparece, el ejecutor termina.

1. «Buscar empleo» crea una búsqueda pendiente con el proveedor guardado en `preferences.json`.
2. `worker.py` consulta al backend cada 2 segundos, la reclama y ejecuta `agente.py buscar <proveedor> <modelo>`.
3. `agente.py` une `prompts/agent-prompt.md`, las preferencias, el texto del CV por defecto y el perfil, llama a la CLI y guarda las ofertas en `data/results.json`.
4. El backend valida cada oferta, vuelve a aplicar los filtros comprobables y elimina duplicados. Los descartes quedan en el registro.

Una búsqueda fallida termina en «Error» con el mensaje real y conserva los resultados anteriores.

| Archivo | Contenido |
|---|---|
| `data/preferences.json` | Preferencias, editables en la web o a mano |
| `data/results.json` | Ofertas de la última búsqueda correcta |
| `data/run.json` | Estado y registro de la última búsqueda |
| `data/applications.json` | Propuestas, su progreso y su historial |
| `data/cvs/`, `data/cvs.json` | CV en PDF, subidos y generados, y su índice |
| `data/plantilla.pdf`, `data/plantilla.json` | CV de referencia para el formato de los CV creados |
| `data/profile.md` | Perfil profesional, editable en la web o a mano |
| `data/tasks.json` | Análisis de ofertas, revisiones de CV y generaciones, con su resultado |
| `.runtime/last-task/` | Lo mismo que `last-run/`, para la última tarea de CV |
| `.runtime/last-apply/` | Lo mismo que `last-run/`, para la última propuesta |
| `.runtime/last-run/` | Prompt, eventos y stderr de la última ejecución; incluye el texto del CV |
| `.runtime/worker.log` | Registro del ejecutor |

## Tipos de búsqueda

En «Tipo de búsqueda» puedes activar uno o los dos (`tipos_busqueda` en `data/preferences.json`):

- **Ofertas de empleo**: los anuncios de los portales elegidos. Es el valor por defecto.
- **Publicaciones en LinkedIn**: vacantes anunciadas en el muro de empresas y reclutadores. El agente las busca en internet y en las páginas públicas de empresa, sin iniciar sesión. Empieza por las «Empresas de interés»; si no hay ninguna, las elige la IA.

Cada publicación muestra el medio que indica para postular. «Aplicar» no abre Chrome en este caso: registra la propuesta con tu CV, y el envío del correo o mensaje lo haces tú. La fecha la calcula el backend a partir del número de la publicación.

La cobertura es parcial. El 17 de diciembre de 2026, Codex encontró y leyó publicaciones sueltas; Claude Code solo pudo leer el muro de algunas empresas y terminó sin resultados. Se recomienda Codex para este tipo. Las instrucciones están en `prompts/publicaciones-prompt.md`.

## Portales de empleo

Por defecto solo se busca en LinkedIn. En «Ajustes» puedes añadir o quitar webs (hasta 10) y pedir a la IA que recomiende portales para tus puestos y países. La recomendación busca en internet, distingue entre portales generales y especializados y comprueba si puede leer sus ofertas. Usa el modelo de búsqueda y solo recibe los filtros, nunca el CV ni el perfil.

El agente de búsqueda solo puede abrir los portales elegidos y las páginas de empleo de tus empresas, y el backend descarta las ofertas de cualquier otra web. La lista está en `portales`, dentro de `data/preferences.json`.

## Empresas de interés

En «Ajustes» puedes indicar hasta 30 empresas, cada una con el dominio de su página de empleo si lo conoces, o pedir a la IA que las recomiende para tus puestos y países. Funciona como la recomendación de portales: busca en internet, no recibe el CV ni el perfil y nada se añade hasta que lo indicas, de una en una o todas a la vez.

Tienen prioridad, pero no limitan la búsqueda. Sus vacantes se buscan en los portales, en su página de empleo y, con las publicaciones activadas, en su muro. Están en `empresas`, dentro de `data/preferences.json`.

## Evaluar una oferta

En «Evaluar oferta» indicas el enlace de una oferta o publicación, de cualquier web. La IA extrae sus datos y la compara con tu perfil (o con tus CV, si no lo tienes). Desde ahí puedes crear un CV o aplicar, como con las de la búsqueda. Solo se abre el dominio del enlace. Si el portal bloquea a la IA, pega el texto de la oferta. Las instrucciones están en `prompts/evaluacion-prompt.md`, que se añade a `analisis-prompt.md`.

## CV y perfil

En «CV y perfil» puedes subir varios CV y tu **perfil profesional**: un Markdown con tu hoja de vida completa. No tiene un formato obligatorio; cuanto más detalle (fechas, herramientas, resultados), mejor.

| Acción | Dónde | Qué hace |
|---|---|---|
| Crear o completar desde un CV en PDF | CV y perfil | La IA pasa el CV a Markdown. Si ya tienes perfil, añade lo que falte sin borrar nada. Lo revisas antes de guardarlo; el PDF queda también en «Mis CV» |
| Crear o completar con preguntas | CV y perfil | Entrevista para redactar el perfil (ver abajo) |
| Comparar con mi perfil / Analizar requisitos no cubiertos | Cada oferta | Compara la oferta con tu perfil y puntúa también lo que cuenta cada CV. Sin perfil, usa los CV. Separa lo que cumples, lo que tienes pero tu CV no cuenta y la experiencia que te falta, con cómo conseguirla. Es el mismo análisis: por debajo del 80% se muestra como «requisitos no cubiertos» |
| Crear CV para esta oferta | Cada oferta | Genera un PDF adaptado a partir del perfil |
| Maximizar compatibilidad | Cada oferta, o varias al aplicar en lote | Pregunta por lo que piden las ofertas y tu perfil no cuenta, y crea los CV (ver abajo) |
| Crear CV general | CV y perfil | Lo mismo, sin oferta concreta |
| Revisar y mejorar | Cada CV | Dice qué parte de tu perfil expresa el CV, qué omite y cómo redactarlo mejor |

**Entrevista.** La IA lee tu perfil y los CV que hayas subido, redacta un borrador y hace hasta 5 preguntas por ronda sobre lo que falta. Si no hay ningún documento, empieza con unas preguntas fijas. Puedes dejar preguntas en blanco, parar cuando quieras y seguir otro día: las respuestas enviadas se guardan. Nada pasa a tu perfil hasta que pulsas «Guardar como mi perfil»; el anterior queda en `data/profile.anterior.md`. Cada ronda consume cuota.

Al terminar una búsqueda se comparan solas las 3 mejores ofertas a partir del 80%. Se desactiva en la configuración; cada comparación consume cuota.

**Maximizar compatibilidad.** Sirve para una oferta o para un lote de hasta 20 («Aplicar a varias ofertas»). Primero se analizan las que no tengan análisis. Después la IA pregunta, una sola vez aunque afecte a varias, por la experiencia que piden y que tu perfil no recoge. Con tus respuestas completa un borrador del perfil y muestra la compatibilidad de cada oferta antes y después, y lo que sigue sin cubrirse. Al guardar, el borrador pasa a ser tu perfil y se crea un CV nuevo para cada oferta marcada; en un lote, además, se aplica con ellos.

Solo se añade lo que respondes: no se inventa experiencia para llegar a un porcentaje. El objetivo que eliges es una referencia en pantalla y no se envía a la IA. Los porcentajes son estimaciones. Solo puede haber una mejora en curso; para ver el porcentaje nuevo en la propia oferta, repite su análisis. Las instrucciones están en `prompts/mejora-prompt.md`.

**Plantilla.** Puedes subir un CV de referencia para que los que cree la IA se le parezcan. La IA recibe su texto y una imagen de las dos primeras páginas, y devuelve una descripción del diseño (columnas, colores, orden y nombre de las secciones, tipo de letra) que el backend aplica. No es una copia exacta: no se reproducen fotos, iconos ni gráficos, y la letra es Lato o Liberation Serif, incluidas en `backend/app/fuentes`. El contenido sale solo de tu perfil. Se guarda en `data/plantilla.pdf`.

Las tareas las ejecuta `runner/agente.py tarea` con el proveedor elegido, de una en una. La IA devuelve el contenido del CV como JSON y el backend lo maqueta en PDF con WeasyPrint. Los prompts están en `prompts/{analisis,evaluacion,revision,cv,perfil,mejora,entrevista,portales,empresas}-prompt.md`.

**Redacción natural.** Los CV evitan las frases hechas, usan palabras parecidas a las de tu perfil en tono profesional y no copian frases de la oferta. Se aplica siempre; las instrucciones están en `prompts/cv-prompt.md`.

**Revisa cada CV generado antes de enviarlo.** El prompt prohíbe añadir experiencia que no conste y la aplicación muestra avisos, pero no hay comprobación automática de que cada frase sea cierta.

## Propuestas

«Aplicar con este CV», en cada oferta, crea una propuesta. También puedes elegir varias (hasta 50) y aplicar a todas a la vez, con tu CV por defecto o con uno creado para cada oferta. En el segundo caso puedes pedir que cada CV espere tu aprobación o continuar sin ella. Se preparan una tras otra, cada una en su pestaña, y puedes quitar de la cola las que no hayan empezado. `runner/agente.py candidatura` lanza Claude Code con Claude in Chrome, que abre la oferta en tu navegador, adjunta el CV elegido en el formulario del portal (en LinkedIn, la solicitud sencilla) y rellena lo que conste literalmente en el CV. **Se detiene antes de enviar**: revisas la pestaña, pulsas el botón final y marcas la propuesta como enviada.

Requisitos adicionales:

- Chrome abierto con la [extensión de Claude](https://claude.ai/chrome), conectada a la misma cuenta que Claude Code y con permiso para el portal de la oferta.
- Sesión del portal iniciada en ese Chrome.

Si tu cuenta tiene varios Chrome conectados, por ejemplo en dos equipos, la primera vez aparece una pregunta en cada uno: pulsa «Conectar» en el que quieras utilizar. La elección se guarda en `data/navegador.json` y se cambia en «Ajustes».

Estados: Creando el CV → CV por aprobar (solo si se crea uno por oferta) → En cola → Preparando → Lista para enviar / Faltan datos / Error. A partir de ahí los indicas tú: Enviada, Entrevista, Oferta recibida o Rechazada. La aplicación no los consulta en el portal.

Las ofertas con propuesta, en cualquier estado, dejan de aparecer en los resultados, también en las búsquedas siguientes. Se reconocen por su enlace o por tener el mismo puesto y la misma empresa en otro portal; dentro del mismo portal, además, la misma ubicación. Si quitas una propuesta de la cola, la oferta vuelve a mostrarse.

Las solicitudes que se hacen en la web de la empresa no se rellenan: quedan en «Faltan datos». El prompt está en `prompts/apply-prompt.md` y se usa siempre Claude, aunque busques con otra IA.

## Modelos

En la configuración, «Modelo para cada tarea» permite elegir uno distinto para cada uso:

| Uso | Claude Code | Codex |
|---|---|---|
| Buscar ofertas (`busqueda`) | `claude-sonnet-5-5` | `gpt-6.2-sol` |
| Comparar y analizar (`analisis`) | `claude-opus-5-5` | `gpt-6.3-astra` |
| Crear y revisar CV y perfil (`cv`) | `claude-opus-5-5` | `gpt-6.3-astra` |
| Preparar propuestas (`propuesta`) | `claude-opus-5-5` | Siempre Claude |

Fable 5.2 también se ofrece, pero algunas cuentas necesitan créditos de uso para usarlo con Claude Code.

Son los valores por defecto, elegidos por las características de cada modelo y no por una comparativa. «Otro modelo…» acepta cualquier nombre que admita tu CLI; si no existe o tu cuenta no lo incluye, el trabajo termina con el error de la CLI. Se guardan en `modelos`, dentro de `preferences.json`; un valor vacío usa el predeterminado de la CLI. El cambio se aplica a los trabajos nuevos, no a los que ya están en cola.

La lista que muestra la web está en `frontend/src/types.ts` (`MODELOS`) y los valores por defecto, en `backend/app/models.py`.

## IA externa por API

Se elige en «Primeros pasos» o en la configuración y se conecta en «Ajustes», con la dirección, el modelo y la clave. Sirve cualquier servicio con una API compatible con la de OpenAI (`/chat/completions`), también un modelo local. El código está en `runner/api.py` y `runner/web.py`.

- **Qué hace.** Todo salvo rellenar solicitudes en Chrome. Para buscar, analizar enlaces y recomendar, el modelo debe admitir herramientas; «Guardar y comprobar» lo verifica con una petición mínima.
- **Cómo busca.** No tiene buscador: abre las páginas públicas de los portales elegidos, hasta 40 por trabajo, identificándose como `JobHunter/1.0`. Encuentra menos que Claude Code o Codex, sobre todo publicaciones. En una prueba del 17 de diciembre de 2026 se leyeron LinkedIn, con esperas por el límite de peticiones, y Tecnoempleo; InfoJobs e Indeed rechazaron la lectura.
- **Ofertas inventadas.** Se descartan las que tengan un enlace que no estuviera en ninguna página abierta. Los perfiles y CV no tienen una comprobación así: en una prueba, un modelo local muy pequeño (`qwen2.5:1.5b`) inventó una trayectoria completa. Utiliza un modelo capaz y revisa el resultado.
- **Datos y coste.** El servicio recibe tu perfil, tus CV y las ofertas, y puede cobrar el uso. El registro de cada trabajo termina con los tokens consumidos.
- **La clave** se guarda sin cifrar en `data/ia-externa.json`, con permisos solo para tu usuario (en Windows, los de tu carpeta personal). La web no la muestra, y se borra si cambias la dirección sin escribir otra.
- **Ollama** recorta en silencio los textos que superan su contexto. Auméntalo con `OLLAMA_CONTEXT_LENGTH`, por ejemplo a 32768.

Comprobada con un servicio simulado y con Ollama: conexión y creación de un perfil. No se ha probado con ningún servicio de pago ni una búsqueda completa.

## Invocación de las CLI

Comprobada con Claude Code 2.1.351 y codex-cli 0.178.0. Los argumentos están en `runner/cli.py`; lo que depende del sistema operativo, en `runner/sistema.py`.

- **Claude Code**: `claude --print` con `--json-schema`, solo con `WebSearch`, con `WebFetch` limitado a los portales y empresas elegidos y con `esperar`. La revisión y la generación de CV no usan ninguna herramienta.
- **Codex**: `codex exec` con `--output-schema`, búsqueda web activada, sandbox de solo lectura y sin shell, apps ni plugins.

`esperar` es una pausa de 10 segundos que ofrece `runner/espera_mcp.py`, un servidor MCP local sin parámetros ni acceso a archivos o red.

Se usa la autenticación existente de cada CLI, pero no tus MCP, hooks ni ajustes de proyecto. Codex ignora también `config.toml`. Cada búsqueda consume cuota de tu cuenta.

Para probar una búsqueda sin la web: `.runtime/venv/bin/python runner/agente.py buscar claude [modelo]`.

Variables opcionales, leídas al arrancar el ejecutor: `JOB_HUNTER_TIMEOUT`, límite por búsqueda en segundos (1800 por defecto).

## Seguridad

- Solo se publica `127.0.0.1:3000`. El backend rechaza otros hosts y orígenes.
- El ejecutor se autentica con un token aleatorio (`.runtime/runner-token`, permisos 600) y solo acepta `claude`, `codex`, `api`, un nombre de modelo, un número de oferta o un identificador de tarea, todos con formato comprobado. No recibe comandos.
- Sin Docker, el backend se ejecuta con tu usuario, sin el aislamiento de un contenedor. Escucha solo en `127.0.0.1`.
- Los contenedores no tienen acceso al socket de Docker ni a las credenciales de las CLI.
- El agente de búsqueda no puede ejecutar comandos ni recibe herramientas para leer tus archivos de texto, así que el contenido de una web no puede usarlo para actuar en tu equipo.
- El agente de propuestas sí actúa en tu Chrome, con tu sesión. No tiene shell, JavaScript ni lectura de archivos, pero que no pulse «Enviar» depende de las instrucciones del prompt, no de un bloqueo técnico. Vigila las primeras ejecuciones.
- El texto de los CV y del perfil se envía al proveedor de IA elegido. Al preparar una propuesta, el PDF se sube al portal, que puede conservarlo en tu cuenta aunque no la envíes.

## Limitaciones

- **El filtro personalizado lo interpreta la IA.** El backend no puede comprobarlo. Cada oferta explica por qué lo cumple o avisa de que está sin confirmar.
- **Cualquier profesión.** En `preferences.json` y `results.json`, los campos `tecnologias*` conservan su nombre por compatibilidad, pero guardan habilidades, herramientas o sectores de cualquier tipo.
- El salario mínimo es bruto anual. Si en tu país se publica mensual, multiplícalo por 12; la web muestra el equivalente al mes.
- **Algunos portales bloquean a la IA.** Depende del agente: en una prueba del 16 de diciembre de 2026, InfoJobs bloqueó a Claude y Codex sí pudo leerlo.
- **El análisis puede ser parcial.** Si el portal no deja leer la oferta completa, tampoco tras esperar, se usan los datos de la búsqueda y la aplicación lo indica.
- **LinkedIn y otros portales restringen la automatización** en sus condiciones de uso. Preparar propuestas con un agente puede acarrear límites o restricciones en tu cuenta.
- **LinkedIn limita las peticiones.** `WebFetch` de Claude Code recibe a menudo `HTTP 429`. El agente espera 10 segundos, reintenta la página una vez y, si sigue igual, espera de nuevo y pasa a la siguiente, sin detener la búsqueda. Las ofertas que no se puedan leer se valoran con los datos del listado y la propia oferta lo indica. Codex consulta una copia indexada que puede tener horas o días, y algunas páginas no están disponibles.
- **Algunos portales bloquean a la IA** con captchas o piden iniciar sesión. El agente no lo elude: de esos portales usa solo lo que muestre el buscador, y puede no encontrar nada.
- **Algunos portales envían la candidatura con un solo clic.** El agente tiene orden de no pulsar ese botón y dejártelo a ti.
- **Solo se ven ofertas públicas.** No se inicia sesión en los portales. Una cobertura completa exigiría un acceso autorizado por LinkedIn, que esta PoC no incluye. Revisa sus condiciones de uso sobre acceso automatizado.
- **Los datos los extrae una IA.** El backend comprueba formato, URL y filtros, pero no puede confirmar que cada dato coincida con la oferta. Revísala antes de presentarte.
- Los resultados varían entre ejecuciones y pueden ser cero.
- Un CV escaneado, sin texto, se ignora con un aviso.

## Tests

```bash
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements-dev.txt -r runner/requirements.txt
(cd backend && ../.venv/bin/python -m pytest)
.venv/bin/python -m pytest runner/tests   # usa CLI falsas, sin red
```
