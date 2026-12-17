import { useState } from 'react'
import { cvSugerido, type Cv, type NuevaTarea, type Oferta, type OpcionesLote, type ParejaCv, type Propuesta, type Resultados as Datos, type Tarea } from '../types'
import { DialogoAplicar } from './DialogoAplicar'
import { TarjetaOferta } from './TarjetaOferta'

interface Props {
  datos: Datos
  moneda: string
  haBuscado: boolean
  propuestas: Propuesta[]
  cvs: Cv[]
  tareas: Tarea[]
  tienePerfil: boolean
  onPreparar: (id: string, cv: string) => void
  onPrepararVarias: (elegidas: ParejaCv[], opciones: OpcionesLote) => Promise<boolean>
  onFaltaDocumento: (motivo: string) => void
  onTarea: (tarea: NuevaTarea) => void
  onMejorar: (ofertas: string[], aplicar: boolean, aprobar: boolean) => Promise<boolean>
  onVerPropuestas: () => void
}

export function Resultados({
  datos,
  moneda,
  haBuscado,
  propuestas,
  cvs,
  tareas,
  tienePerfil,
  onPreparar,
  onPrepararVarias,
  onFaltaDocumento,
  onTarea,
  onMejorar,
  onVerPropuestas,
}: Props) {
  const [compatibilidad, setCompatibilidad] = useState(0)
  const [salario, setSalario] = useState('')
  const [sinSalario, setSinSalario] = useState(true)

  const [seleccion, setSeleccion] = useState<ReadonlySet<string>>(new Set())
  const [cvElegido, setCvElegido] = useState<Record<string, string>>({})
  const [eligiendoCv, setEligiendoCv] = useState(false)

  const visibles = datos.ofertas.filter((o) => {
    if (o.compatibilidad < compatibilidad) return false
    const maximo = o.salario_maximo ?? o.salario_minimo
    return maximo === null ? sinSalario : maximo >= Number(salario)
  })

  const cvDe = (oferta: Oferta) =>
    cvs.find((c) => c.id === cvElegido[oferta.clave]) ?? cvSugerido(oferta, cvs)

  // Solo cuentan las que se ven y aún no tienen propuesta.
  const disponibles = visibles.filter((o) => !propuestas.some((p) => p.id === o.clave))
  const elegidas = disponibles.filter((o) => seleccion.has(o.clave))
  const todas = disponibles.length > 0 && elegidas.length === disponibles.length

  const seleccionar = (id: string, si: boolean) =>
    setSeleccion((actual) => {
      const nueva = new Set(actual)
      if (si) nueva.add(id)
      else nueva.delete(id)
      return nueva
    })

  const aplicar = async (opciones: OpcionesLote) => {
    const parejas = elegidas.map((o) => ({ oferta_id: o.clave, cv_id: cvDe(o)?.id }))
    await onPrepararVarias(parejas, opciones)
    setEligiendoCv(false)
  }

  return (
    <section aria-label="Resultados">
      {datos.error && (
        <p role="alert" className="text-fallo mt-4 text-sm">
          {datos.error}
        </p>
      )}
      {datos.descartes.length > 0 && (
        <p className="text-fallo mt-4 text-sm">
          Se han ocultado {datos.descartes.length} ofertas de results.json con formato no válido.
        </p>
      )}

      {datos.aplicadas > 0 && (
        <p className="text-tenue mt-4 text-sm">
          {datos.aplicadas === 1 ? 'Se ha ocultado 1 oferta' : `Se han ocultado ${datos.aplicadas} ofertas`} con propuesta
          registrada.{' '}
          <button onClick={onVerPropuestas} className="hover:text-acento underline underline-offset-4">
            Ver propuestas
          </button>
        </p>
      )}

      {datos.ofertas.length > 0 ? (
        <>
          <div className="border-linea mt-4 flex flex-wrap items-center gap-x-8 gap-y-3 border-b pb-5 text-sm">
            <label className="flex items-center gap-3">
              Compatibilidad desde
              <input
                type="range"
                min={0}
                max={100}
                step={5}
                value={compatibilidad}
                onChange={(e) => setCompatibilidad(e.target.valueAsNumber)}
                className="w-28"
              />
              <span className="w-10 tabular-nums">{compatibilidad}%</span>
            </label>
            <label className="flex items-center gap-3">
              Salario desde
              <input
                type="number"
                min={0}
                step={1000}
                value={salario}
                placeholder="0"
                onChange={(e) => setSalario(e.target.value)}
                className="campo !w-28 !py-1.5 tabular-nums"
              />
            </label>
            <label className="flex cursor-pointer items-center gap-2">
              <input
                type="checkbox"
                checked={sinSalario}
                onChange={(e) => setSinSalario(e.target.checked)}
                className="size-4"
              />
              Incluir sin salario
            </label>
            <p className="text-tenue tabular-nums sm:ml-auto">
              {visibles.length} de {datos.ofertas.length}
            </p>
          </div>

          {disponibles.length > 0 && (
            <div className="border-linea bg-fondo sticky top-0 z-10 flex flex-wrap items-center gap-x-6 gap-y-2 border-b py-3 text-sm">
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  ref={(casilla) => {
                    if (casilla) casilla.indeterminate = elegidas.length > 0 && !todas
                  }}
                  checked={todas}
                  onChange={() => setSeleccion(new Set(todas ? [] : disponibles.map((o) => o.clave)))}
                  className="size-4"
                />
                Elegir todas
              </label>
              <p className="text-tenue min-w-0 flex-1 basis-64">
                {elegidas.length
                  ? 'Se preparan de forma consecutiva. La revisión y el envío los realizas tú.'
                  : 'Selecciona varias ofertas para aplicar a todas en una sola operación.'}
              </p>
              <button
                disabled={!elegidas.length}
                onClick={() =>
                  cvs.length || tienePerfil
                    ? setEligiendoCv(true)
                    : onFaltaDocumento('Para aplicar, sube un CV o completa tu perfil para que la IA lo cree.')
                }
                className="boton boton-acento"
              >
                {elegidas.length === 1
                  ? 'Aplicar a 1 oferta'
                  : `Aplicar a ${elegidas.length || 'varias'} ofertas`}
              </button>
            </div>
          )}

          {eligiendoCv && (
            <DialogoAplicar
              total={elegidas.length}
              porDefecto={cvs.find((c) => c.principal)}
              tienePerfil={tienePerfil}
              onCancelar={() => setEligiendoCv(false)}
              onAplicar={aplicar}
              onMejorar={async (aprobar) => {
                await onMejorar(elegidas.map((o) => o.clave), true, aprobar)
                setEligiendoCv(false)
              }}
            />
          )}

          {visibles.length > 0 ? (
            <ul className="divide-linea divide-y">
              {visibles.map((oferta) => (
                <TarjetaOferta
                  key={oferta.id}
                  oferta={oferta}
                  moneda={moneda}
                  propuesta={propuestas.find((p) => p.id === oferta.clave)}
                  cv={cvDe(oferta)}
                  seleccionada={seleccion.has(oferta.clave)}
                  onElegirCv={(cv) => setCvElegido((actual) => ({ ...actual, [oferta.clave]: cv }))}
                  onSeleccionar={(si) => seleccionar(oferta.clave, si)}
                  cvs={cvs}
                  tareas={tareas.filter((t) => t.oferta_id === oferta.clave)}
                  tienePerfil={tienePerfil}
                  onPreparar={(cv) => onPreparar(oferta.clave, cv)}
                  onFaltaDocumento={onFaltaDocumento}
                  onTarea={onTarea}
                  onMejorar={() => onMejorar([oferta.clave], false, true)}
                  onVerPropuestas={onVerPropuestas}
                />
              ))}
            </ul>
          ) : (
            <p className="text-tenue py-10 text-sm">Ninguna oferta pasa estos filtros.</p>
          )}
        </>
      ) : (
        !datos.error && (
          <div className="mt-10 flex flex-col items-center gap-5 text-center">
            <img src="/mascota.png" alt="" width={320} height={320} className="size-32" />
            <p className="text-tenue max-w-prose text-sm leading-relaxed">
              {datos.aplicadas > 0
                ? 'Todas las ofertas de la última búsqueda tienen ya una propuesta.'
                : haBuscado
                ? 'La última búsqueda no encontró ofertas que cumplan tus preferencias. El registro de ejecución explica los descartes.'
                : 'Todavía no hay ofertas. Revisa la configuración y pulsa «Buscar empleo».'}
            </p>
          </div>
        )
      )}
    </section>
  )
}
