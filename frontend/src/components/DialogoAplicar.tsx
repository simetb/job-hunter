import { useEffect, useRef, useState, type ReactNode } from 'react'
import { MAX_MEJORA, type Cv, type OpcionesLote } from '../types'

interface PropsOpcion {
  grupo: string
  elegida: boolean
  desactivada?: boolean
  titulo: string
  children: ReactNode
  onElegir: () => void
}

function Opcion({ grupo, elegida, desactivada, titulo, children, onElegir }: PropsOpcion) {
  return (
    <label
      className={`flex gap-3 rounded-md border p-3 ${elegida ? 'border-acento' : 'border-linea'} ${
        desactivada ? 'opacity-60' : 'hover:border-tenue cursor-pointer'
      }`}
    >
      <input
        type="radio"
        name={grupo}
        checked={elegida}
        disabled={desactivada}
        onChange={onElegir}
        className="mt-0.5 size-4 shrink-0"
      />
      <span className="min-w-0">
        <span className="block font-medium">{titulo}</span>
        <span className="text-tenue block leading-relaxed break-words">{children}</span>
      </span>
    </label>
  )
}

interface Props {
  total: number
  porDefecto: Cv | undefined
  tienePerfil: boolean
  onCancelar: () => void
  onAplicar: (opciones: OpcionesLote) => Promise<void>
  /** Completa antes el perfil con lo que piden las ofertas. */
  onMejorar: (aprobar: boolean) => Promise<void>
}

/** Pregunta con qué CV aplicar a varias ofertas. Necesita al menos un CV o el perfil. */
export function DialogoAplicar({ total, porDefecto, tienePerfil, onCancelar, onAplicar, onMejorar }: Props) {
  const dialogo = useRef<HTMLDialogElement>(null)
  const [cv, setCv] = useState<'defecto' | 'crear' | 'mejorar'>(porDefecto ? 'defecto' : 'crear')
  const [aprobar, setAprobar] = useState(true)
  const [enviando, setEnviando] = useState(false)

  useEffect(() => dialogo.current?.showModal(), [])

  return (
    <dialog
      ref={dialogo}
      aria-labelledby="titulo-aplicar"
      onClose={onCancelar}
      className="bg-panel text-texto border-linea m-auto w-[calc(100%-2rem)] max-w-lg rounded-lg border p-5 text-sm backdrop:bg-black/60 sm:p-6"
    >
      <form
        onSubmit={async (e) => {
          e.preventDefault()
          setEnviando(true)
          await (cv === 'mejorar' ? onMejorar(aprobar) : onAplicar({ crear_cv: cv === 'crear', aprobar }))
          setEnviando(false)
        }}
        className="space-y-5"
      >
        <h2 id="titulo-aplicar" className="text-base font-semibold">
          Aplicar a {total === 1 ? '1 oferta' : `${total} ofertas`}
        </h2>

        <fieldset className="space-y-2">
          <legend className="etiqueta">CV que se utilizará</legend>
          <Opcion
            grupo="cv"
            elegida={cv === 'defecto'}
            desactivada={!porDefecto}
            titulo="Utilizar el CV por defecto"
            onElegir={() => setCv('defecto')}
          >
            {porDefecto
              ? `«${porDefecto.nombre}», excepto en las ofertas que ya dispongan de un CV propio o en las que se haya seleccionado otro.`
              : 'No hay ningún CV disponible.'}
          </Opcion>
          <Opcion
            grupo="cv"
            elegida={cv === 'crear'}
            desactivada={!tienePerfil}
            titulo="Crear un CV para cada oferta"
            onElegir={() => setCv('crear')}
          >
            {tienePerfil
              ? 'La IA lo adapta a cada oferta con los datos de tu perfil. Requiere más tiempo y consume más cuota.'
              : 'Requiere tu perfil profesional. Complétalo en «CV y perfil».'}
          </Opcion>
          <Opcion
            grupo="cv"
            elegida={cv === 'mejorar'}
            desactivada={!tienePerfil || total > MAX_MEJORA}
            titulo="Maximizar antes la compatibilidad"
            onElegir={() => setCv('mejorar')}
          >
            {!tienePerfil
              ? 'Requiere tu perfil profesional. Complétalo en «CV y perfil».'
              : total > MAX_MEJORA
                ? `Disponible para un máximo de ${MAX_MEJORA} ofertas.`
                : 'La IA analiza las ofertas y te pregunta una sola vez por lo que falta en tu perfil. Después crea un CV para cada una. Es la opción que más cuota consume.'}
          </Opcion>
        </fieldset>

        {cv !== 'defecto' && (
          <fieldset className="space-y-2">
            <legend className="etiqueta">Revisión de los CV</legend>
            <Opcion grupo="aprobar" elegida={aprobar} titulo="Solicitar mi aprobación" onElegir={() => setAprobar(true)}>
              Cada CV espera en «Propuestas aplicadas» hasta que lo apruebes.
            </Opcion>
            <Opcion
              grupo="aprobar"
              elegida={!aprobar}
              titulo="Continuar sin aprobación"
              onElegir={() => setAprobar(false)}
            >
              Claude adjunta cada CV en cuanto está creado.
            </Opcion>
          </fieldset>
        )}

        <p className="text-tenue leading-relaxed">
          Claude completa las solicitudes de los portales en tu Chrome y se detiene antes de enviarlas. En las
          publicaciones, se muestra el medio indicado para postular. El envío final siempre lo realizas tú.
        </p>
        <div className="flex justify-end gap-3">
          <button type="button" onClick={() => dialogo.current?.close()} className="boton">
            Cancelar
          </button>
          <button disabled={enviando} className="boton boton-acento">
            {cv === 'mejorar' ? 'Continuar' : 'Aplicar'}
          </button>
        </div>
      </form>
    </dialog>
  )
}
