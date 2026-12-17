import { tareaActiva, type Tarea } from '../types'

/** Progreso o error de una tarea de IA. No muestra nada si ya terminó bien. */
export function EstadoTarea({ tarea, texto }: { tarea: Tarea; texto: string }) {
  if (tarea.estado === 'completada') return null
  const activa = tareaActiva(tarea)
  return (
    <div className="max-w-prose text-sm">
      <p role="status" className={activa ? 'text-acento' : 'text-fallo break-words'}>
        {tarea.estado === 'pendiente' ? 'En cola' : activa ? `${texto}…` : tarea.error}
      </p>
      {tarea.logs.length > 0 && (
        <details>
          <summary className="text-tenue hover:text-texto mt-1">Registro ({tarea.logs.length})</summary>
          <pre
            tabIndex={0}
            className="text-tenue bg-panel mt-2 max-h-48 overflow-y-auto rounded-md p-4 font-mono text-xs leading-relaxed break-words whitespace-pre-wrap"
          >
            {tarea.logs.join('\n')}
          </pre>
        </details>
      )}
    </div>
  )
}
