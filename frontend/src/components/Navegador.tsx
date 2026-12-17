import { useEffect, useState } from 'react'
import { api, mensaje } from '../api'

/** El Chrome que se eligió al aplicar, cuando la cuenta tiene varios conectados. */
export function Navegador() {
  const [nombre, setNombre] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => void api.navegador().then((n) => setNombre(n?.nombre ?? null), (e) => setError(mensaje(e))), [])

  const olvidar = () => api.olvidarNavegador().then(() => setNombre(null), (e) => setError(mensaje(e)))

  return (
    <section aria-labelledby="titulo-navegador" className="space-y-3">
      <h2 id="titulo-navegador" className="font-semibold">
        Chrome para aplicar
      </h2>
      <p className="text-tenue max-w-prose text-sm leading-relaxed">
        {nombre
          ? `Las solicitudes se abren en «${nombre}».`
          : 'Si tu cuenta de Claude tiene varios Chrome conectados, se te pedirá que elijas uno la primera vez que apliques.'}
      </p>
      {nombre && (
        <button onClick={olvidar} className="boton">
          Elegir otro la próxima vez
        </button>
      )}
      {error && <p className="text-fallo text-sm">{error}</p>}
    </section>
  )
}
