import { useState, type ChangeEvent } from 'react'
import { URL_PLANTILLA, urlCv } from '../api'
import { tareaActiva, type Cv, type NuevaTarea, type Plantilla, type Tarea } from '../types'
import { BorradorPerfil } from './BorradorPerfil'
import { Entrevista } from './Entrevista'
import { EstadoTarea } from './EstadoTarea'
import { RevisionCv } from './RevisionCv'

interface Props {
  cvs: Cv[]
  tareas: Tarea[]
  perfil: string
  plantilla: Plantilla | null
  onPlantilla: (archivo: File) => void
  onQuitarPlantilla: () => void
  onPerfil: (texto: string) => Promise<boolean>
  /** Añade el CV y redacta el perfil a partir de él. */
  onPerfilDesdeCv: (archivo: File) => Promise<boolean>
  onGuardarBorrador: () => void
  onDescartarBorrador: () => void
  onSubir: (archivo: File) => Promise<boolean>
  onPrincipal: (id: string) => void
  onQuitar: (id: string) => void
  onTarea: (tarea: NuevaTarea) => Promise<boolean>
  onGuardarEntrevista: () => void
  onDescartarEntrevista: () => void
}

function Archivo({ texto, accept, multiple, desactivado, onArchivos }: {
  texto: string
  accept: string
  desactivado?: boolean
  multiple?: boolean
  onArchivos: (archivos: File[]) => void
}) {
  const elegir = (e: ChangeEvent<HTMLInputElement>) => {
    const archivos = [...(e.target.files ?? [])]
    e.target.value = ''
    if (archivos.length) onArchivos(archivos)
  }
  return (
    <label className="boton has-disabled:cursor-default has-disabled:opacity-50 has-focus-visible:outline-acento cursor-pointer has-focus-visible:outline-2 has-focus-visible:outline-offset-2">
      {texto}
      <input type="file" accept={accept} multiple={multiple} disabled={desactivado} className="sr-only" onChange={elegir} />
    </label>
  )
}

type PropsPerfil = Pick<Props, 'perfil' | 'onPerfil' | 'onPerfilDesdeCv'> & {
  tieneCv: boolean
  onEntrevista: () => void
}

function EditorPerfil({ perfil, tieneCv, onPerfil, onPerfilDesdeCv, onEntrevista }: PropsPerfil) {
  const [texto, setTexto] = useState(perfil)
  const [guardando, setGuardando] = useState(false)
  const [subiendo, setSubiendo] = useState(false)
  const cambiado = texto !== perfil

  return (
    <div className="space-y-3">
      <p className="text-tenue max-w-prose text-sm leading-relaxed">
        Trayectoria profesional completa en Markdown: puestos con fechas, proyectos, herramientas, logros,
        formación, idiomas y contacto. Es la base para crear los CV y analizar tu compatibilidad con cada oferta.
      </p>
      <div className="bg-panel border-linea flex max-w-prose flex-wrap items-center justify-between gap-x-6 gap-y-3 rounded-lg border p-4 text-sm">
        <p className="min-w-60 flex-1 leading-relaxed">
          {perfil
            ? 'Completa la información pendiente de tu perfil con los datos de un CV o con un breve cuestionario.'
            : `La IA puede redactar tu perfil a partir de un CV o de un breve cuestionario${tieneCv ? ', que también tiene en cuenta los CV ya subidos' : ''}.`}
        </p>
        <div className="flex flex-wrap gap-2">
          <Archivo
            texto={perfil ? 'Completar desde un CV en PDF' : 'Crear desde un CV en PDF'}
            accept="application/pdf"
            desactivado={cambiado || subiendo}
            onArchivos={async ([archivo]) => {
              setSubiendo(true)
              await onPerfilDesdeCv(archivo)
              setSubiendo(false)
            }}
          />
          <button disabled={cambiado} onClick={onEntrevista} className="boton">
            {perfil ? 'Completar con preguntas' : 'Crear con preguntas'}
          </button>
        </div>
        {cambiado && <p className="text-tenue w-full">Guarda antes los cambios del perfil.</p>}
      </div>
      <textarea
        aria-labelledby="titulo-perfil"
        value={texto}
        onChange={(e) => setTexto(e.target.value)}
        rows={12}
        maxLength={200_000}
        spellCheck={false}
        placeholder={'# Nombre y apellidos\n\n## Experiencia\n\n### Puesto, empresa (2021 a 2024)\n- Responsabilidad o logro, herramientas utilizadas y resultado obtenido'}
        className="campo font-mono !text-xs leading-relaxed"
      />
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <button
          disabled={!cambiado || guardando}
          onClick={async () => {
            setGuardando(true)
            await onPerfil(texto)
            setGuardando(false)
          }}
          className="boton boton-acento"
        >
          Guardar perfil
        </button>
        <Archivo
          texto="Subir archivo .md"
          accept=".md,.markdown,.txt,text/markdown,text/plain"
          onArchivos={async ([archivo]) => setTexto(await archivo.text())}
        />
        <span role="status" className="text-tenue">
          {cambiado ? 'Cambios sin guardar' : perfil ? 'Guardado' : ''}
        </span>
      </div>
    </div>
  )
}

export function Documentos({
  cvs,
  tareas,
  perfil,
  plantilla,
  onPlantilla,
  onQuitarPlantilla,
  onPerfil,
  onPerfilDesdeCv,
  onGuardarBorrador,
  onDescartarBorrador,
  onSubir,
  onPrincipal,
  onQuitar,
  onTarea,
  onGuardarEntrevista,
  onDescartarEntrevista,
}: Props) {
  // Sin CV ni perfil, la entrevista empieza en el navegador con unas preguntas fijas.
  const [empezando, setEmpezando] = useState(false)
  const entrevista = tareas.find((t) => t.tipo === 'entrevista')
  const borrador = tareas.find((t) => t.tipo === 'perfil')
  const general = tareas.find((t) => t.tipo === 'cv' && t.oferta_id === null)

  const subir = async (archivos: File[]) => {
    for (const archivo of archivos) await onSubir(archivo)
  }

  return (
    <div className="space-y-10">
      <section aria-labelledby="titulo-perfil" className="space-y-3">
        <h2 id="titulo-perfil" className="font-semibold">
          Perfil profesional
        </h2>
        {entrevista || empezando ? (
          <Entrevista
            tarea={entrevista}
            hayPerfil={!!perfil}
            onResponder={async (respuestas) => {
              const enviado = await onTarea({ tipo: 'entrevista', respuestas })
              if (enviado) setEmpezando(false)
              return enviado
            }}
            onGuardar={onGuardarEntrevista}
            onDescartar={entrevista ? onDescartarEntrevista : () => setEmpezando(false)}
          />
        ) : borrador ? (
          <BorradorPerfil
            tarea={borrador}
            hayPerfil={!!perfil}
            onReintentar={() => borrador.cv_id && onTarea({ tipo: 'perfil', cv_id: borrador.cv_id })}
            onGuardar={onGuardarBorrador}
            onDescartar={onDescartarBorrador}
          />
        ) : (
          <EditorPerfil
            perfil={perfil}
            tieneCv={cvs.length > 0}
            onPerfil={onPerfil}
            onPerfilDesdeCv={onPerfilDesdeCv}
            onEntrevista={() =>
              perfil || cvs.length ? onTarea({ tipo: 'entrevista', respuestas: [] }) : setEmpezando(true)
            }
          />
        )}
      </section>

      <section aria-labelledby="titulo-plantilla" className="space-y-3">
        <h2 id="titulo-plantilla" className="font-semibold">
          Plantilla para los CV creados con IA
        </h2>
        <p className="text-tenue max-w-prose text-sm leading-relaxed">
          Sube un CV de referencia. Los CV creados con IA adoptarán su diseño, estructura y estilo, con los datos
          de tu perfil. No se copian sus datos ni se reproducen las fotos y los iconos.
        </p>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          {plantilla && <p className="mr-2 min-w-0 font-medium break-words">{plantilla.nombre}</p>}
          <Archivo
            texto={plantilla ? 'Cambiar plantilla' : 'Subir plantilla en PDF'}
            accept="application/pdf"
            onArchivos={([archivo]) => onPlantilla(archivo)}
          />
          {plantilla && (
            <>
              <a href={URL_PLANTILLA} target="_blank" rel="noopener" className="boton">
                Ver PDF
              </a>
              <button
                onClick={onQuitarPlantilla}
                className="text-tenue hover:text-fallo px-2 underline underline-offset-4"
              >
                Quitar plantilla
              </button>
            </>
          )}
        </div>
      </section>

      <section aria-labelledby="titulo-cvs" className="space-y-3">
        <h2 id="titulo-cvs" className="font-semibold">
          Mis CV
        </h2>
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <Archivo texto="Subir CV en PDF" accept="application/pdf" multiple onArchivos={subir} />
          <button
            disabled={!perfil || tareaActiva(general)}
            onClick={() => onTarea({ tipo: 'cv' })}
            className="boton"
          >
            Crear CV general desde el perfil
          </button>
          {!perfil ? (
            <span className="text-tenue">Para crear un CV se requiere tu perfil profesional.</span>
          ) : (
            plantilla && <span className="text-tenue">Con el formato de «{plantilla.nombre}»</span>
          )}
        </div>
        {general && <EstadoTarea tarea={general} texto="Creando el CV" />}
        <p className="text-tenue max-w-prose text-sm leading-relaxed">
          El CV por defecto se usa al buscar y al aplicar. El texto de los CV y del perfil se envía al proveedor de IA elegido.
        </p>

        {cvs.length > 0 ? (
          <ul className="divide-linea border-linea divide-y border-t">
            {cvs.map((cv) => {
              const revision = tareas.find((t) => t.tipo === 'revision' && t.cv_id === cv.id)
              return (
                <li key={cv.id} className="space-y-3 py-5">
                  <div>
                    <h3 className="font-medium break-words">{cv.nombre}</h3>
                    <p className="text-tenue text-sm">
                      {cv.principal && <span className="text-acento mr-3">Por defecto</span>}
                      {cv.generado ? 'Creado con IA' : 'Subido'} el{' '}
                      {new Date(cv.creado).toLocaleDateString('es-ES', { day: 'numeric', month: 'long' })}
                    </p>
                  </div>
                  {cv.avisos.length > 0 && (
                    <div className="max-w-prose text-sm leading-relaxed">
                      <p className="font-medium">Revisa antes de usarlo:</p>
                      <ul className="text-tenue list-disc pl-5">
                        {cv.avisos.map((a) => (
                          <li key={a}>{a}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  <div className="flex flex-wrap items-center gap-2 text-sm">
                    <a href={urlCv(cv.id)} target="_blank" rel="noopener" className="boton">
                      Ver PDF
                    </a>
                    <button
                      disabled={tareaActiva(revision)}
                      onClick={() => onTarea({ tipo: 'revision', cv_id: cv.id })}
                      className="boton"
                    >
                      {revision?.resultado ? 'Repetir revisión' : 'Revisar y mejorar'}
                    </button>
                    {!cv.generado && !borrador && !entrevista && (
                      <button
                        onClick={async () => {
                          if (await onTarea({ tipo: 'perfil', cv_id: cv.id })) {
                            document.getElementById('titulo-perfil')?.scrollIntoView({ behavior: 'smooth' })
                          }
                        }}
                        className="boton"
                      >
                        {perfil ? 'Completar mi perfil con este CV' : 'Crear mi perfil con este CV'}
                      </button>
                    )}
                    {!cv.principal && (
                      <button onClick={() => onPrincipal(cv.id)} className="boton">
                        Usar por defecto
                      </button>
                    )}
                    <button
                      onClick={() => onQuitar(cv.id)}
                      aria-label={`Quitar ${cv.nombre}`}
                      className="text-tenue hover:text-fallo px-2 underline underline-offset-4"
                    >
                      Quitar
                    </button>
                  </div>
                  {revision && <EstadoTarea tarea={revision} texto="Revisando el CV" />}
                  {revision?.tipo === 'revision' && revision.resultado && (
                    <RevisionCv revision={revision.resultado} />
                  )}
                </li>
              )
            })}
          </ul>
        ) : (
          <p className="text-tenue text-sm">Todavía no hay ningún CV.</p>
        )}
      </section>
    </div>
  )
}
