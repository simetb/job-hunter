import { useEffect, useRef, useState } from 'react'
import { estaActiva, PROVEEDORES, type Estado, type EstadoBusqueda } from '../types'
import { Flujo } from './Flujo'

const NOMBRES: Record<Estado, string> = {
  pendiente: 'Pendiente',
  buscando: 'Buscando',
  filtrando: 'Filtrando',
  completado: 'Completado',
  error: 'Error',
}

function duracion(desde: string, hasta: string | null, ahora: number) {
  const fin = hasta ? Date.parse(hasta) : ahora
  const segundos = Math.max(0, Math.round((fin - Date.parse(desde)) / 1000))
  return `${Math.floor(segundos / 60)}:${String(segundos % 60).padStart(2, '0')}`
}

export function Progreso({ estado: { busqueda, ejecutor_conectado } }: { estado: EstadoBusqueda }) {
  const registro = useRef<HTMLPreElement>(null)
  const pegado = useRef(true)
  const [ahora, setAhora] = useState(Date.now)
  const activa = estaActiva(busqueda)

  useEffect(() => {
    if (!activa) return
    const temporizador = setInterval(() => setAhora(Date.now()), 1000)
    return () => clearInterval(temporizador)
  }, [activa])

  // Sigue el final del registro salvo que se haya subido a leer.
  const lineas = busqueda?.logs.length
  useEffect(() => {
    const el = registro.current
    if (el && pegado.current) el.scrollTop = el.scrollHeight
  }, [lineas])

  return (
    <section aria-label="Estado de la búsqueda" className="space-y-3">
      {!ejecutor_conectado && (
        <p role="alert" className="border-fallo text-fallo rounded-md border px-4 py-3 text-sm">
          El ejecutor local no está conectado y las búsquedas no avanzarán. Inícialo con{' '}
          <code>./start.sh</code>.
        </p>
      )}

      {busqueda && (
        <div className="border-linea bg-panel rounded-lg border">
          <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1 px-5 py-4">
            <p
              role="status"
              className={`font-semibold ${
                busqueda.estado === 'error' ? 'text-fallo' : activa ? 'text-acento' : ''
              }`}
            >
              {NOMBRES[busqueda.estado]}
            </p>
            <p className="text-tenue text-sm">
              {PROVEEDORES[busqueda.proveedor]}, {new Date(busqueda.creada).toLocaleString('es-ES', { dateStyle: 'medium', timeStyle: 'short' })}
            </p>
            <p className="text-tenue ml-auto text-sm tabular-nums">
              {duracion(busqueda.creada, busqueda.fin, ahora)}
            </p>
          </div>

          {busqueda.error && (
            <p className="text-fallo px-5 pb-4 text-sm break-words">{busqueda.error}</p>
          )}

          {/* Terminada, se pliega con el registro para dejar sitio a los resultados. */}
          {busqueda.estado !== 'completado' && <Flujo busqueda={busqueda} />}

          <details open={busqueda.estado === 'error'} className="border-linea border-t">
            <summary className="text-tenue hover:text-texto px-5 py-3 text-sm">
              {busqueda.estado === 'completado' ? 'Recorrido y registro' : 'Registro de ejecución'} (
              {busqueda.logs.length})
            </summary>
            {busqueda.estado === 'completado' && <Flujo busqueda={busqueda} />}
            <pre
              ref={registro}
              tabIndex={0}
              onScroll={({ currentTarget: el }) => {
                pegado.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24
              }}
              className="text-tenue max-h-64 overflow-y-auto px-5 pb-4 font-mono text-xs leading-relaxed break-words whitespace-pre-wrap"
            >
              {busqueda.logs.join('\n') || 'Todavía no hay registros.'}
            </pre>
          </details>
        </div>
      )}
    </section>
  )
}
