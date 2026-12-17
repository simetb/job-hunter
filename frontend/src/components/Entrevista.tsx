import { useState } from 'react'
import { tareaActiva, type Pregunta, type Respuesta, type TareaEntrevista } from '../types'
import { EstadoTarea } from './EstadoTarea'

/** Primera ronda cuando no hay CV ni perfil de los que partir. */
const INICIALES: Pregunta[] = [
  { pregunta: '¿Cuáles son tu nombre y tus datos de contacto?', ayuda: 'Nombre y apellidos, correo, teléfono, ciudad y enlaces profesionales, como LinkedIn o un portafolio.' },
  { pregunta: '¿Cuál es tu profesión y qué tipo de puesto buscas?', ayuda: 'Una o dos frases son suficientes.' },
  { pregunta: '¿Cuál es tu trayectoria laboral?', ayuda: 'Puesto, empresa y fechas aproximadas de cada experiencia. Los detalles se solicitan en la siguiente ronda.' },
  { pregunta: '¿Cuáles son tus principales competencias y qué herramientas utilizas?', ayuda: 'Por ejemplo, negociación, atención al cliente, Excel, SAP o manejo de maquinaria. Distingue entre uso habitual y conocimientos básicos.' },
  { pregunta: '¿Cuál es tu formación académica?', ayuda: 'Títulos, cursos y certificaciones, con el centro y el año.' },
  { pregunta: '¿Qué idiomas dominas y con qué nivel?', ayuda: 'Incluye tu idioma materno.' },
]

interface PropsFormulario {
  /** Identifica la ronda, para recuperar lo escrito si se cambia de pestaña o se recarga. */
  ronda: string
  preguntas: Pregunta[]
  onEnviar: (respuestas: Respuesta[]) => Promise<boolean>
}

export function Formulario({ ronda, preguntas, onEnviar }: PropsFormulario) {
  const clave = `entrevista:${ronda}`
  const [textos, setTextos] = useState<Record<string, string>>(() => JSON.parse(sessionStorage.getItem(clave) ?? '{}'))
  const [enviando, setEnviando] = useState(false)
  const respondidas = preguntas.filter((p) => textos[p.pregunta]?.trim()).length
  const inicial = ronda === 'inicial'

  const escribir = (pregunta: string, texto: string) => {
    const nuevos = { ...textos, [pregunta]: texto }
    setTextos(nuevos)
    sessionStorage.setItem(clave, JSON.stringify(nuevos))
  }

  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault()
        setEnviando(true)
        const enviado = await onEnviar(
          preguntas.map(({ pregunta }) => ({ pregunta, respuesta: textos[pregunta]?.trim() ?? '' })),
        )
        if (enviado) sessionStorage.removeItem(clave)
        else setEnviando(false)
      }}
      className="max-w-prose space-y-6"
    >
      {preguntas.map(({ pregunta, ayuda }, i) => (
        <div key={pregunta}>
          <label htmlFor={`pregunta-${i}`} className="etiqueta">
            {pregunta}
          </label>
          <p id={`ayuda-${i}`} className="text-tenue mb-2 text-sm">
            {ayuda}
          </p>
          <textarea
            id={`pregunta-${i}`}
            aria-describedby={`ayuda-${i}`}
            rows={3}
            maxLength={5000}
            value={textos[pregunta] ?? ''}
            onChange={(e) => escribir(pregunta, e.target.value)}
            className="campo leading-relaxed"
          />
        </div>
      ))}
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <button disabled={enviando || (inicial && respondidas === 0)} className="boton boton-acento">
          {respondidas || inicial ? 'Enviar respuestas' : 'Omitir estas preguntas'}
        </button>
        <span className="text-tenue">
          {respondidas} de {preguntas.length} respondidas. Las respuestas son opcionales.
        </span>
      </div>
    </form>
  )
}

interface Props {
  tarea: TareaEntrevista | undefined
  hayPerfil: boolean
  onResponder: (respuestas: Respuesta[]) => Promise<boolean>
  onGuardar: () => void
  onDescartar: () => void
}

export function Entrevista({ tarea, hayPerfil, onResponder, onGuardar, onDescartar }: Props) {
  const activa = tareaActiva(tarea)
  const preguntas = tarea?.resultado?.preguntas ?? []
  const borrador = tarea?.resultado?.perfil

  return (
    <div className="space-y-6">
      {!tarea && <Formulario ronda="inicial" preguntas={INICIALES} onEnviar={onResponder} />}

      {tarea && <EstadoTarea tarea={tarea} texto="Leyendo tus datos y preparando las siguientes preguntas" />}
      {tarea?.estado === 'error' && (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <button onClick={() => onResponder([])} className="boton">
            Reintentar
          </button>
          <span className="text-tenue">Tus respuestas están guardadas.</span>
        </div>
      )}
      {tarea?.estado === 'completada' &&
        (preguntas.length > 0 ? (
          <Formulario key={tarea.creada} ronda={tarea.creada} preguntas={preguntas} onEnviar={onResponder} />
        ) : (
          <p className="text-sm">No hay más preguntas: tu perfil está listo para que lo revises.</p>
        ))}

      {borrador && !activa && (
        <div className="border-linea space-y-3 border-t pt-5 text-sm">
          <details open={preguntas.length === 0}>
            <summary className="font-medium">Borrador de tu perfil</summary>
            <pre
              tabIndex={0}
              className="bg-panel mt-3 max-h-96 overflow-y-auto rounded-md p-4 font-mono text-xs leading-relaxed break-words whitespace-pre-wrap"
            >
              {borrador}
            </pre>
          </details>
          <p className="text-tenue max-w-prose leading-relaxed">
            Puedes guardarlo ya o seguir respondiendo para completarlo. Al guardar termina la entrevista y podrás
            corregirlo a mano.
            {hayPerfil && ' Sustituye a tu perfil actual, del que se conserva una copia en la carpeta de datos (profile.anterior.md).'}
          </p>
          <button onClick={onGuardar} className="boton boton-acento">
            Guardar como mi perfil
          </button>
        </div>
      )}

      {!activa && (
        <button onClick={onDescartar} className="text-tenue hover:text-fallo text-sm underline underline-offset-4">
          {tarea ? 'Descartar la entrevista' : 'Cancelar'}
        </button>
      )}
    </div>
  )
}
