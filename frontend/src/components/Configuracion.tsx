import { useEffect, useRef, useState } from 'react'
import { api, mensaje } from '../api'
import { MODALIDADES, NIVELES, PROVEEDORES, TIPOS_BUSQUEDA, type Cv, type Preferences } from '../types'
import { ListaTexto } from './ListaTexto'
import { Opciones } from './Opciones'
import { SelectorModelos } from './SelectorModelos'

interface Props {
  inicial: Preferences
  buscando: boolean
  cvPrincipal: Cv | undefined
  tienePerfil: boolean
  onGestionar: () => void
  onAjustes: () => void
  /** Pide portales para los puestos y ubicaciones guardados. */
  onRecomendar: () => Promise<void>
  /** Lo mismo, con empresas. */
  onRecomendarEmpresas: () => Promise<void>
  onGuardado: (prefs: Preferences) => void
  onBuscar: () => Promise<void>
}

type CampoNumerico =
  | 'salario_minimo'
  | 'antiguedad_maxima_dias'
  | 'compatibilidad_minima'
  | 'maximo_resultados'

const OBLIGATORIAS = {
  tipos_busqueda: 'un tipo de búsqueda',
  puestos: 'un puesto',
  ubicaciones: 'una ubicación',
  modalidades: 'una modalidad',
  nivel_experiencia: 'un nivel de experiencia',
} as const

export function Configuracion({
  inicial,
  buscando,
  cvPrincipal,
  tienePerfil,
  onGestionar,
  onAjustes,
  onRecomendar,
  onRecomendarEmpresas,
  onGuardado,
  onBuscar,
}: Props) {
  const formulario = useRef<HTMLFormElement>(null)
  const [editadas, setPrefs] = useState(inicial)
  // Los portales y las empresas se cambian en «Ajustes», que los guarda por su cuenta.
  const prefs = { ...editadas, portales: inicial.portales, empresas: inicial.empresas }
  // La IA también se elige en «Primeros pasos», que la guarda por su cuenta.
  useEffect(() => setPrefs((actual) => ({ ...actual, proveedor_ia: inicial.proveedor_ia })), [inicial.proveedor_ia])
  const [ocupado, setOcupado] = useState(false)
  const [aviso, setAviso] = useState<{ texto: string; error: boolean } | null>(null)

  const sinGuardar = JSON.stringify(prefs) !== JSON.stringify(inicial)

  const cambiar = (cambios: Partial<Preferences>) => {
    setPrefs((actual) => ({ ...actual, ...cambios }))
    setAviso(null)
  }

  const guardar = async () => {
    for (const [campo, nombre] of Object.entries(OBLIGATORIAS)) {
      if (!prefs[campo as keyof typeof OBLIGATORIAS].length) throw new Error(`Indica al menos ${nombre}.`)
    }
    const guardadas = await api.guardarPreferencias(prefs)
    setPrefs(guardadas)
    onGuardado(guardadas)
  }

  const conOfertas = prefs.tipos_busqueda.includes('ofertas')
  const conPublicaciones = prefs.tipos_busqueda.includes('publicaciones')

  const ejecutar = async (accion: () => Promise<void>, exito: string | null) => {
    if (!formulario.current?.reportValidity()) return
    setOcupado(true)
    setAviso(null)
    try {
      await accion()
      if (exito) setAviso({ texto: exito, error: false })
    } catch (e) {
      setAviso({ texto: mensaje(e), error: true })
    } finally {
      setOcupado(false)
    }
  }

  const numero = (campo: CampoNumerico, etiqueta: string, min: number, max: number) => (
    <label>
      <span className="etiqueta">{etiqueta}</span>
      <input
        type="number"
        required
        min={min}
        max={max}
        step={1}
        value={Number.isNaN(prefs[campo]) ? '' : prefs[campo]}
        onChange={(e) => cambiar({ [campo]: e.target.valueAsNumber })}
        className="campo tabular-nums"
      />
    </label>
  )

  return (
    <form
      ref={formulario}
      onSubmit={(e) => {
        e.preventDefault()
        ejecutar(guardar, 'Preferencias guardadas')
      }}
      className="flex h-full flex-col"
    >
      <div className="relative space-y-6 p-5 sm:p-6 lg:min-h-0 lg:flex-1 lg:overflow-y-auto">
        <header>
          <h1>
            <img src="/logo.png" alt="Job Hunter" width={553} height={176} className="h-14 w-auto" />
          </h1>
          <h2 className="text-tenue mt-3 text-sm">Configuración de la búsqueda</h2>
        </header>

        <Opciones
          etiqueta="IA"
          unica
          opciones={PROVEEDORES}
          valores={[prefs.proveedor_ia]}
          onChange={([proveedor_ia]) => cambiar({ proveedor_ia })}
        />
        {prefs.proveedor_ia === 'api' && (
          <button
            type="button"
            onClick={onAjustes}
            className="hover:text-acento block text-sm underline underline-offset-4"
          >
            Configurar la IA externa
          </button>
        )}
        <SelectorModelos
          proveedor={prefs.proveedor_ia}
          modelos={prefs.modelos}
          onChange={(modelos) => cambiar({ modelos })}
        />
        <ListaTexto
          etiqueta="Puestos"
          valores={prefs.puestos}
          onChange={(puestos) => cambiar({ puestos })}
          ejemplo="Key Account Manager"
        />
        <ListaTexto
          etiqueta="Ubicaciones"
          valores={prefs.ubicaciones}
          onChange={(ubicaciones) => cambiar({ ubicaciones })}
          ejemplo="España"
        />
        <div>
          <Opciones
            etiqueta="Tipo de búsqueda"
            opciones={TIPOS_BUSQUEDA}
            valores={prefs.tipos_busqueda}
            onChange={(tipos_busqueda) => cambiar({ tipos_busqueda })}
          />
          <p className="text-tenue mt-1.5 text-sm">
            {conPublicaciones
              ? 'Las publicaciones son vacantes anunciadas en el muro de empresas y reclutadores.'
              : 'Anuncios publicados en los portales de empleo seleccionados.'}
          </p>
          {conPublicaciones && prefs.proveedor_ia !== 'codex' && (
            <p className="text-tenue mt-1.5 text-sm">
              {PROVEEDORES[prefs.proveedor_ia]} localiza pocas publicaciones. Para este tipo de búsqueda se recomienda Codex.
            </p>
          )}
        </div>
        {conOfertas && (
          <div>
            <p className="etiqueta">Portales de empleo</p>
            <p className="text-tenue text-sm break-words">
              Se busca en {prefs.portales.map((p) => p.nombre).join(', ')}.
            </p>
            <div className="mt-1 flex flex-wrap gap-x-5 gap-y-1 text-sm">
              <button
                type="button"
                onClick={onAjustes}
                className="hover:text-acento underline underline-offset-4"
              >
                Cambiar portales
              </button>
              <button
                type="button"
                disabled={ocupado}
                onClick={() =>
                  ejecutar(async () => {
                    if (sinGuardar) await guardar()
                    await onRecomendar()
                  }, null)
                }
                className="hover:text-acento underline underline-offset-4 disabled:opacity-50"
              >
                Recomendar para estos puestos y países
              </button>
            </div>
          </div>
        )}
        <div>
          <p className="etiqueta">Empresas de interés</p>
          <p className="text-tenue text-sm break-words">
            {prefs.empresas.length
              ? `Tienen prioridad: ${prefs.empresas.map((e) => e.nombre).join(', ')}.`
              : 'Sin empresas seleccionadas. La búsqueda no da prioridad a ninguna.'}
          </p>
          <div className="mt-1 flex flex-wrap gap-x-5 gap-y-1 text-sm">
            <button type="button" onClick={onAjustes} className="hover:text-acento underline underline-offset-4">
              Cambiar empresas
            </button>
            <button
              type="button"
              disabled={ocupado}
              onClick={() =>
                ejecutar(async () => {
                  if (sinGuardar) await guardar()
                  await onRecomendarEmpresas()
                }, null)
              }
              className="hover:text-acento underline underline-offset-4 disabled:opacity-50"
            >
              Recomendar para estos puestos y países
            </button>
          </div>
        </div>
        <Opciones
          etiqueta="Modalidad"
          opciones={MODALIDADES}
          valores={prefs.modalidades}
          onChange={(modalidades) => cambiar({ modalidades })}
        />
        <Opciones
          etiqueta="Nivel de experiencia"
          opciones={NIVELES}
          valores={prefs.nivel_experiencia}
          onChange={(nivel_experiencia) => cambiar({ nivel_experiencia })}
        />

        <div>
          <div className="grid grid-cols-[1fr_6rem] gap-3">
            {numero('salario_minimo', 'Salario mínimo anual (bruto)', 0, 100_000_000_000)}
            <label>
              <span className="etiqueta">Moneda</span>
              <input
                required
                pattern="[A-Z]{3}"
                maxLength={3}
                title="Código de tres letras, por ejemplo EUR"
                value={prefs.moneda}
                onChange={(e) => cambiar({ moneda: e.target.value.toUpperCase() })}
                className="campo"
              />
            </label>
          </div>
          {prefs.salario_minimo > 0 && (
            <p className="text-tenue mt-1.5 text-sm tabular-nums">
              Equivale a {Math.round(prefs.salario_minimo / 12).toLocaleString('es')} {prefs.moneda} al mes
            </p>
          )}
          <label className="mt-2.5 flex cursor-pointer items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={prefs.aceptar_salario_no_publicado}
              onChange={(e) => cambiar({ aceptar_salario_no_publicado: e.target.checked })}
              className="size-4"
            />
            Aceptar ofertas sin salario publicado
          </label>
        </div>

        <ListaTexto
          etiqueta="Habilidades o herramientas preferidas"
          valores={prefs.tecnologias_preferidas}
          onChange={(tecnologias_preferidas) => cambiar({ tecnologias_preferidas })}
          ejemplo="Negociación, SAP, Excel"
        />
        <ListaTexto
          etiqueta="Habilidades o sectores excluidos"
          valores={prefs.tecnologias_excluidas}
          onChange={(tecnologias_excluidas) => cambiar({ tecnologias_excluidas })}
          ejemplo="Telemarketing, seguros"
        />
        <label className="block">
          <span className="etiqueta">Filtro personalizado</span>
          <textarea
            rows={3}
            maxLength={1000}
            value={prefs.filtro_personalizado}
            onChange={(e) => cambiar({ filtro_personalizado: e.target.value })}
            placeholder="Excluir puestos cuya función principal sea la venta directa. Se aceptan otras funciones del área comercial."
            aria-describedby="ayuda-filtro"
            className="campo block resize-y leading-relaxed"
          />
          <span id="ayuda-filtro" className="text-tenue mt-1.5 block text-sm">
            Describe las condiciones que debe cumplir el puesto. Se descartan las ofertas que no las cumplan.
          </span>
        </label>

        <div className="grid grid-cols-3 items-end gap-3">
          {numero('antiguedad_maxima_dias', 'Antigüedad máxima (días)', 1, 90)}
          {numero('compatibilidad_minima', 'Compatibilidad mínima (%)', 0, 100)}
          {numero('maximo_resultados', 'Máximo de resultados', 1, 50)}
        </div>

        <div>
          <p className="etiqueta">CV y perfil</p>
          <p className="text-tenue text-sm break-words">
            {cvPrincipal ? `Se busca con «${cvPrincipal.nombre}»` : 'Se busca sin CV'}
            {tienePerfil ? ' y tu perfil profesional.' : '.'}
          </p>
          <button
            type="button"
            onClick={onGestionar}
            className="hover:text-acento mt-1 text-sm underline underline-offset-4"
          >
            Gestionar CV y perfil
          </button>
          <label className="mt-3 flex cursor-pointer items-start gap-2 text-sm">
            <input
              type="checkbox"
              checked={prefs.comparar_automaticamente}
              onChange={(e) => cambiar({ comparar_automaticamente: e.target.checked })}
              className="mt-0.5 size-4 shrink-0"
            />
            Al terminar la búsqueda, comparar mis CV con las 3 mejores ofertas a partir del 80%
          </label>
        </div>
      </div>

      <div className="border-linea bg-panel sticky bottom-0 border-t p-5 sm:px-6">
        <p
          role={aviso?.error ? 'alert' : 'status'}
          className={`mb-3 text-sm ${aviso?.error ? 'text-fallo' : 'text-tenue'} empty:hidden`}
        >
          {aviso?.texto ?? (sinGuardar ? 'Cambios sin guardar. «Buscar empleo» los guarda antes.' : '')}
        </p>
        <div className="flex gap-3">
          <button
            disabled={ocupado || !sinGuardar}
            className="border-linea hover:border-tenue rounded-md border px-4 py-2.5 text-sm font-medium disabled:opacity-50"
          >
            Guardar
          </button>
          <button
            type="button"
            disabled={ocupado || buscando}
            onClick={() =>
              ejecutar(async () => {
                if (sinGuardar) await guardar()
                await onBuscar()
              }, null)
            }
            className="bg-acento text-fondo flex-1 rounded-md px-4 py-2.5 text-sm font-semibold hover:brightness-110 disabled:opacity-50"
          >
            {buscando ? 'Búsqueda en curso' : 'Buscar empleo'}
          </button>
        </div>
      </div>
    </form>
  )
}
