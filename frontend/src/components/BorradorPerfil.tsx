import { tareaActiva, type TareaPerfil } from '../types'
import { EstadoTarea } from './EstadoTarea'

interface Props {
  tarea: TareaPerfil
  hayPerfil: boolean
  onReintentar: () => void
  onGuardar: () => void
  onDescartar: () => void
}

/** Perfil que la IA ha redactado a partir de un CV, para revisarlo antes de guardarlo. */
export function BorradorPerfil({ tarea, hayPerfil, onReintentar, onGuardar, onDescartar }: Props) {
  const activa = tareaActiva(tarea)
  const borrador = activa ? null : tarea.resultado
  return (
    <div className="space-y-4 text-sm">
      <EstadoTarea tarea={tarea} texto="Leyendo el CV y redactando tu perfil" />
      {borrador && (
        <>
          <p className="font-medium">Borrador de tu perfil a partir del CV</p>
          <pre
            tabIndex={0}
            className="bg-panel max-h-96 overflow-y-auto rounded-md p-4 font-mono text-xs leading-relaxed break-words whitespace-pre-wrap"
          >
            {borrador.perfil}
          </pre>
          {borrador.avisos.length > 0 && (
            <div className="max-w-prose leading-relaxed">
              <p className="font-medium">Conviene revisar:</p>
              <ul className="text-tenue list-disc pl-5">
                {borrador.avisos.map((a) => (
                  <li key={a}>{a}</li>
                ))}
              </ul>
            </div>
          )}
          <p className="text-tenue max-w-prose leading-relaxed">
            Después de guardarlo podrás editarlo o completarlo con preguntas.
            {hayPerfil &&
              ' Incluye los datos de tu perfil actual y los que aporta el CV. Se conserva una copia del anterior en la carpeta de datos (profile.anterior.md).'}
          </p>
        </>
      )}
      {!activa && (
        <div className="flex flex-wrap items-center gap-3">
          {borrador && (
            <button onClick={onGuardar} className="boton boton-acento">
              Guardar como mi perfil
            </button>
          )}
          {tarea.estado === 'error' && (
            <button onClick={onReintentar} className="boton">
              Reintentar
            </button>
          )}
          <button onClick={onDescartar} className="text-tenue hover:text-fallo underline underline-offset-4">
            Descartar
          </button>
        </div>
      )}
    </div>
  )
}
