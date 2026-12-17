import { useState, type FormEvent } from 'react'
import { escaneoAntiguo, tareaActiva, type Empresa, type Preferences, type TareaEmpresas } from '../types'
import { dominioDe } from './Ajustes'
import { EstadoTarea } from './EstadoTarea'

const MAX_EMPRESAS = 30

const igual = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase()

interface Props {
  prefs: Preferences
  escaneo: TareaEmpresas | undefined
  onEmpresas: (empresas: Empresa[]) => Promise<boolean>
  onRecomendar: () => void
}

/** Empresas que tienen prioridad en la búsqueda y recomendador de empresas. */
export function Empresas({ prefs, escaneo, onEmpresas, onRecomendar }: Props) {
  const { empresas, puestos, ubicaciones } = prefs
  const [nombre, setNombre] = useState('')
  const [web, setWeb] = useState('')
  const [guardando, setGuardando] = useState(false)
  const lleno = empresas.length >= MAX_EMPRESAS
  const tiene = (n: string) => empresas.some((e) => igual(e.nombre, n))
  const resultado = escaneo?.resultado
  const nuevas = resultado?.empresas.filter((e) => !tiene(e.nombre)) ?? []

  const guardar = async (lista: Empresa[]) => {
    setGuardando(true)
    const guardado = await onEmpresas(lista)
    setGuardando(false)
    return guardado
  }
  const anadirRecomendadas = (lista: Empresa[]) =>
    guardar([...empresas, ...lista.map(({ nombre, web }) => ({ nombre, web }))].slice(0, MAX_EMPRESAS))
  const anadir = async (e: FormEvent) => {
    e.preventDefault()
    if (await guardar([...empresas, { nombre: nombre.trim(), web: dominioDe(web) || null }])) {
      setNombre('')
      setWeb('')
    }
  }

  return (
    <div className="space-y-10">
      <section aria-labelledby="titulo-empresas" className="space-y-3">
        <h2 id="titulo-empresas" className="font-semibold">
          Empresas de interés
        </h2>
        <p className="text-tenue max-w-prose text-sm leading-relaxed">
          Se buscan primero sus vacantes: en los portales, en su página de empleo y, si se incluyen las publicaciones,
          en su muro de LinkedIn. También se muestran ofertas de otras empresas.
        </p>
        {empresas.length > 0 && (
          <ul className="divide-linea border-linea max-w-prose divide-y border-y">
            {empresas.map((e) => (
              <li key={e.nombre} className="flex items-center justify-between gap-4 py-3 text-sm">
                <div className="min-w-0">
                  <p className="font-medium break-words">{e.nombre}</p>
                  <p className="text-tenue break-words">{e.web ?? 'Sin página de empleo'}</p>
                </div>
                <button
                  disabled={guardando}
                  onClick={() => guardar(empresas.filter((x) => x !== e))}
                  aria-label={`Quitar ${e.nombre}`}
                  className="text-tenue hover:text-fallo shrink-0 px-2 underline underline-offset-4"
                >
                  Quitar
                </button>
              </li>
            ))}
          </ul>
        )}
        <form onSubmit={anadir} className="max-w-prose">
          <div className="flex flex-wrap items-end gap-2">
            <label className="min-w-40 flex-1">
              <span className="etiqueta">Empresa</span>
              <input
                required
                maxLength={100}
                value={nombre}
                disabled={lleno}
                onChange={(e) => setNombre(e.target.value)}
                className="campo"
              />
            </label>
            <label className="min-w-40 flex-1">
              <span className="etiqueta">Página de empleo (opcional)</span>
              <input
                maxLength={200}
                value={web}
                disabled={lleno}
                onChange={(e) => setWeb(e.target.value)}
                placeholder="careers.empresa.com"
                autoCapitalize="none"
                spellCheck={false}
                className="campo"
              />
            </label>
            <button disabled={guardando || lleno || !nombre.trim() || tiene(nombre)} className="boton">
              Añadir
            </button>
          </div>
          {(lleno || tiene(nombre)) && (
            <p className="text-tenue mt-1.5 text-sm">
              {lleno
                ? `Se ha alcanzado el máximo de ${MAX_EMPRESAS} empresas. Elimina una para añadir otra.`
                : 'Esa empresa ya está en la lista.'}
            </p>
          )}
        </form>
      </section>

      <section aria-labelledby="titulo-empresas-recomendadas" className="space-y-3">
        <h2 id="titulo-empresas-recomendadas" className="font-semibold">
          Empresas recomendadas
        </h2>
        <p className="text-tenue max-w-prose text-sm leading-relaxed">
          La IA busca en internet qué empresas contratan {puestos.join(', ') || 'tus puestos'} en{' '}
          {ubicaciones.join(', ') || 'tus ubicaciones'}, y localiza su página de empleo.
        </p>
        <div className="flex flex-wrap gap-2">
          <button
            disabled={tareaActiva(escaneo)}
            onClick={onRecomendar}
            className={`boton ${resultado && !escaneoAntiguo(resultado, prefs) ? '' : 'boton-acento'}`}
          >
            {resultado ? 'Volver a recomendar' : 'Recomendar empresas'}
          </button>
          {nuevas.length > 1 && (
            <button disabled={guardando || lleno} onClick={() => anadirRecomendadas(nuevas)} className="boton">
              Añadir las {nuevas.length}
            </button>
          )}
        </div>
        {escaneo && <EstadoTarea tarea={escaneo} texto="Buscando empresas" />}

        {resultado && (
          <>
            {escaneoAntiguo(resultado, prefs) && !tareaActiva(escaneo) && (
              <p className="text-acento max-w-prose text-sm">
                Estas recomendaciones son para {resultado.busca.puestos.join(', ')} en{' '}
                {resultado.busca.ubicaciones.join(', ')}. Has cambiado la búsqueda desde entonces.
              </p>
            )}
            <p className="max-w-prose text-sm leading-relaxed">{resultado.resumen}</p>
            <ul className="divide-linea border-linea divide-y border-t">
              {resultado.empresas.map((e) => (
                <li key={e.nombre} className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3 py-4 text-sm">
                  <div className="min-w-0 max-w-prose flex-1 basis-72 space-y-1">
                    <h3 className="font-medium">{e.nombre}</h3>
                    <p className="text-tenue flex flex-wrap gap-x-4">
                      {e.web && (
                        <a
                          href={`https://${e.web}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="hover:text-acento underline underline-offset-4"
                        >
                          {e.web}
                        </a>
                      )}
                      <span>{e.sector}</span>
                      <span>{e.pais}</span>
                    </p>
                    <p className="leading-relaxed">{e.motivo}</p>
                    <p className="text-tenue leading-relaxed">
                      {e.vacantes_confirmadas
                        ? 'Con vacantes recientes de este tipo de puesto.'
                        : 'Sin vacantes recientes confirmadas.'}
                    </p>
                  </div>
                  {tiene(e.nombre) ? (
                    <p className="text-acento py-1.5">Añadida</p>
                  ) : (
                    <button
                      disabled={guardando || lleno}
                      onClick={() => anadirRecomendadas([e])}
                      aria-label={`Añadir ${e.nombre}`}
                      className="boton"
                    >
                      Añadir
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
    </div>
  )
}
