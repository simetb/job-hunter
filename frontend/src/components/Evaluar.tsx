import { useState, type FormEvent } from 'react'
import {
  cvSugerido,
  tareaActiva,
  type Cv,
  type NuevaTarea,
  type Propuesta,
  type Tarea,
  type TareaEvaluacion,
} from '../types'
import { EstadoTarea } from './EstadoTarea'
import { TarjetaOferta } from './TarjetaOferta'

interface Props {
  evaluaciones: TareaEvaluacion[]
  moneda: string
  propuestas: Propuesta[]
  cvs: Cv[]
  tareas: Tarea[]
  tienePerfil: boolean
  onPreparar: (id: string, cv: string) => void
  onFaltaDocumento: (motivo: string) => void
  onTarea: (tarea: NuevaTarea) => Promise<boolean>
  onMejorar: (ofertas: string[], aplicar: boolean, aprobar: boolean) => Promise<boolean>
  onQuitar: (id: string) => void
  onVerPropuestas: () => void
}

/** Compara con el perfil una oferta de la que se indica el enlace. */
export function Evaluar({
  evaluaciones,
  moneda,
  propuestas,
  cvs,
  tareas,
  tienePerfil,
  onPreparar,
  onFaltaDocumento,
  onTarea,
  onMejorar,
  onQuitar,
  onVerPropuestas,
}: Props) {
  const [url, setUrl] = useState('')
  const [texto, setTexto] = useState('')
  const [conTexto, setConTexto] = useState(false)
  const [enviando, setEnviando] = useState(false)
  const [cvElegido, setCvElegido] = useState<Record<string, string>>({})

  const evaluar = async (e: FormEvent) => {
    e.preventDefault()
    if (!tienePerfil && !cvs.length) {
      onFaltaDocumento('Para evaluar una oferta, completa antes tu perfil profesional o sube un CV.')
      return
    }
    setEnviando(true)
    if (await onTarea({ tipo: 'evaluacion', url, texto: conTexto ? texto : '' })) {
      setUrl('')
      setTexto('')
      setConTexto(false)
    }
    setEnviando(false)
  }

  return (
    <section aria-label="Evaluar oferta" className="space-y-6">
      <form onSubmit={evaluar} className="max-w-prose space-y-3">
        <p className="text-tenue text-sm leading-relaxed">
          Indica el enlace de una oferta o de una publicación de LinkedIn. La IA la lee y la compara con tu perfil
          profesional.
        </p>
        <div>
          <label htmlFor="url-oferta" className="etiqueta">
            Enlace de la oferta
          </label>
          <div className="flex gap-2">
            <input
              id="url-oferta"
              required
              inputMode="url"
              maxLength={2000}
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://www.linkedin.com/jobs/view/…"
              autoCapitalize="none"
              spellCheck={false}
              className="campo"
            />
            <button disabled={enviando || !url.trim()} className="boton boton-acento">
              Evaluar
            </button>
          </div>
        </div>
        <details open={conTexto} onToggle={(e) => setConTexto(e.currentTarget.open)}>
          <summary className="text-tenue hover:text-texto text-sm">Añadir el texto de la oferta</summary>
          <textarea
            aria-label="Texto de la oferta"
            rows={6}
            maxLength={40_000}
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            className="campo mt-2 block resize-y leading-relaxed"
          />
          <p className="text-tenue mt-1.5 text-sm">
            Útil cuando el portal bloquea a la IA o exige iniciar sesión. Con el texto no se abre el enlace.
          </p>
        </details>
      </form>

      {evaluaciones.length > 0 && (
        <ul className="divide-linea border-linea divide-y border-t">
          {evaluaciones.toReversed().map((evaluacion) => {
            const { id, resultado } = evaluacion
            const clave = evaluacion.oferta_id ?? ''
            const oferta = resultado?.oferta
            const cv = cvs.find((c) => c.id === cvElegido[clave]) ?? (oferta && cvSugerido(oferta, cvs))
            return (
              <li key={id} className="py-2">
                {!oferta && (
                  <a
                    href={evaluacion.oferta.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-acento mt-4 block text-sm break-all underline-offset-4 hover:underline"
                  >
                    {evaluacion.oferta.url}
                  </a>
                )}
                <div className="mt-2">
                  <EstadoTarea tarea={evaluacion} texto="Leyendo la oferta y comparándola con tu perfil" />
                </div>
                {resultado?.activa === false && (
                  <p className="text-fallo mt-4 text-sm">La oferta consta como cerrada o caducada.</p>
                )}
                {oferta && (
                  <ul>
                    <TarjetaOferta
                      oferta={oferta}
                      moneda={moneda}
                      propuesta={propuestas.find((p) => p.id === clave)}
                      cv={cv}
                      cvs={cvs}
                      tareas={tareas.filter((t) => t.oferta_id === clave)}
                      tienePerfil={tienePerfil}
                      onElegirCv={(elegido) => setCvElegido((actual) => ({ ...actual, [clave]: elegido }))}
                      onPreparar={(elegido) => onPreparar(clave, elegido)}
                      onFaltaDocumento={onFaltaDocumento}
                      onTarea={onTarea}
                      onMejorar={() => onMejorar([clave], false, true)}
                      onVerPropuestas={onVerPropuestas}
                    />
                  </ul>
                )}
                {!(tareaActiva(evaluacion) && evaluacion.estado === 'en_curso') && (
                  <div className="text-tenue flex flex-wrap gap-x-4 pb-4 text-sm">
                    {evaluacion.estado === 'error' && (
                      <button
                        onClick={() => {
                          setUrl(evaluacion.oferta.url)
                          setConTexto(true)
                        }}
                        className="hover:text-texto underline underline-offset-4"
                      >
                        Reintentar con el texto de la oferta
                      </button>
                    )}
                    <button
                      onClick={() => onQuitar(clave)}
                      aria-label={`Quitar la evaluación de ${oferta?.puesto ?? evaluacion.oferta.url}`}
                      className="hover:text-fallo underline underline-offset-4"
                    >
                      Quitar evaluación
                    </button>
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
