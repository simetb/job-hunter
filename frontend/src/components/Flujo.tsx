import { estaActiva, type Busqueda } from '../types'

/** Pasos del camino principal. «Esperar» es un desvío que vuelve a «Leer ofertas». */
const PASOS = ['Preparar', 'Buscar', 'Leer ofertas', 'Filtrar y puntuar', 'Validar', 'Resultados'] as const
const [PREPARAR, BUSCAR, LEER, FILTRAR, VALIDAR, RESULTADOS] = PASOS.map((_, i) => i)

type Situacion = 'hecho' | 'actual' | 'fallo' | 'pendiente'

const cuenta = (n: number, uno: string, varios: string) => (n ? `${n} ${n === 1 ? uno : varios}` : '')

function describirPagina(texto: string) {
  if (!URL.canParse(texto)) return `Leyendo ${texto}`
  const { hostname, pathname } = new URL(texto)
  if (/(^|\.)linkedin\.com$/.test(hostname)) {
    const empresa = pathname.match(/^\/company\/([^/]+)/)?.[1]
    if (empresa) return `Revisando el muro de «${empresa}» en LinkedIn`
    if (/^\/(posts|feed)\//.test(pathname)) return 'Leyendo una publicación de LinkedIn'
  }
  return `Leyendo una página de ${hostname.replace(/^www\./, '')}`
}

/** Deduce del registro por dónde va la búsqueda. */
function leerRegistro(busqueda: Busqueda) {
  const { logs, estado, total } = busqueda
  let busquedas = 0
  let pausas = 0
  const paginas = new Set<string>()
  let paso = PREPARAR
  let esperando = false
  let detalle = estado === 'pendiente' ? 'En cola, a la espera del ejecutor' : 'Leyendo tus preferencias, tu CV y tu perfil'

  for (const linea of logs) {
    const [, tipo, texto] = linea.match(/^\[(\S+)\] (.*)$/) ?? []
    if (tipo === 'buscar') {
      busquedas++
      paso = BUSCAR
      detalle = `Buscando «${texto}»`
    } else if (tipo === 'abrir') {
      paginas.add(texto)
      paso = LEER
      detalle = describirPagina(texto)
    } else if (tipo === 'espera') {
      pausas++
      paso = LEER
      detalle = 'El portal limita las peticiones: pausa de 10 segundos antes de seguir'
    } else if (linea.includes('FASE: FILTRANDO')) {
      paso = FILTRAR
      detalle = 'Aplicando tus filtros y calculando la compatibilidad'
    } else if (tipo === 'fin') {
      paso = VALIDAR
      detalle = 'Comprobando el formato y quitando duplicados'
    }
    // Los comentarios y avisos del agente no cambian de paso.
    if (tipo !== 'agente' && tipo !== 'aviso') esperando = tipo === 'espera'
  }
  if (estado === 'completado') {
    paso = RESULTADOS
    detalle = ''
  }
  const datos = [
    '',
    cuenta(busquedas, 'búsqueda', 'búsquedas'),
    cuenta(paginas.size, 'página', 'páginas'),
    '',
    '',
    estado === 'completado' ? cuenta(total ?? 0, 'oferta', 'ofertas') || 'Sin ofertas' : '',
  ]
  return { paso, esperando, detalle, datos, pausas }
}

const ANCHO = 112
const ALTO = 52
const TRAZO: Record<Situacion, string> = {
  hecho: 'stroke-acento',
  actual: 'stroke-acento',
  fallo: 'stroke-fallo',
  pendiente: 'stroke-linea',
}

function Nodo({ x, y, texto, dato, situacion }: { x: number; y: number; texto: string; dato: string; situacion: Situacion }) {
  const actual = situacion === 'actual'
  const color = actual ? 'fill-fondo' : situacion === 'pendiente' ? 'fill-tenue' : situacion === 'fallo' ? 'fill-fallo' : 'fill-texto'
  return (
    <g>
      {actual && (
        <rect
          x={x - 4}
          y={y - 4}
          width={ANCHO + 8}
          height={ALTO + 8}
          rx={11}
          className="stroke-acento fill-none motion-safe:animate-pulse"
          strokeWidth={2}
          opacity={0.5}
        />
      )}
      <rect
        x={x}
        y={y}
        width={ANCHO}
        height={ALTO}
        rx={8}
        strokeWidth={1.5}
        className={`${TRAZO[situacion]} ${actual ? 'fill-acento' : 'fill-fondo'}`}
      />
      <text x={x + ANCHO / 2} y={y + (dato ? 22 : 30)} textAnchor="middle" className={`${color} text-[13px] font-medium`}>
        {texto}
      </text>
      {dato && (
        <text x={x + ANCHO / 2} y={y + 39} textAnchor="middle" className={`${actual ? 'fill-fondo' : 'fill-tenue'} text-[12px]`}>
          {dato}
        </text>
      )}
    </g>
  )
}

/** Flecha entre dos puntos, o con codos si se dan más. */
function Flecha({ puntos, recorrida, activa }: { puntos: [number, number][]; recorrida: boolean; activa?: boolean }) {
  const [x, y] = puntos[puntos.length - 1]
  const [px, py] = puntos[puntos.length - 2]
  const angulo = (Math.atan2(y - py, x - px) * 180) / Math.PI
  const color = recorrida || activa ? 'stroke-acento' : 'stroke-linea'
  return (
    <g className={color} fill="none" strokeWidth={1.5} strokeLinecap="round" strokeLinejoin="round">
      <polyline points={puntos.map((p) => p.join()).join(' ')} className={activa ? 'flujo-activo' : ''} />
      <path d="M-5 -4L0 0L-5 4" transform={`translate(${x} ${y}) rotate(${angulo})`} />
    </g>
  )
}

/** Flujograma de la búsqueda: en horizontal o, si no cabe, en vertical. */
export function Flujo({ busqueda }: { busqueda: Busqueda }) {
  const { paso, esperando, detalle, datos, pausas } = leerRegistro(busqueda)
  const activa = estaActiva(busqueda)
  const fallo = busqueda.estado === 'error'

  const situacion = (i: number): Situacion => {
    if (i === paso && !(i === LEER && esperando && activa)) {
      if (fallo) return 'fallo'
      return activa ? 'actual' : 'hecho'
    }
    return i <= paso || datos[i] ? 'hecho' : 'pendiente'
  }
  const pausa: Situacion = esperando && activa ? 'actual' : pausas ? 'hecho' : 'pendiente'
  const datoPausa = cuenta(pausas, 'pausa', 'pausas')
  const descripcion = `Fase ${paso + 1} de ${PASOS.length}: ${PASOS[paso]}. ${detalle}`

  const dibujar = (vertical: boolean) => {
    const salto = vertical ? ALTO + 24 : ANCHO + 22
    const nodo = (i: number) => (vertical ? { x: 6, y: 6 + i * salto } : { x: 6 + i * salto, y: 34 })
    const leer = nodo(LEER)
    const buscar = nodo(BUSCAR)
    const espera = vertical ? { x: leer.x + ANCHO + 64, y: leer.y } : { x: leer.x, y: leer.y + ALTO + 46 }
    const ancho = vertical ? espera.x + ANCHO + 6 : 12 + PASOS.length * salto - 22
    const alto = vertical ? 12 + PASOS.length * salto - 24 : espera.y + ALTO + 6
    const medio = ANCHO / 2

    return (
      <svg
        viewBox={`0 0 ${ancho} ${alto}`}
        aria-hidden
        className={vertical ? 'mx-auto block w-full max-w-80 @2xl:hidden' : 'hidden w-full @2xl:block'}
      >
        {PASOS.slice(1).map((_, i) => {
          const { x, y } = nodo(i)
          const recorrida = i + 1 <= paso || !!datos[i + 1]
          return (
            <Flecha
              key={i}
              recorrida={recorrida}
              activa={activa && i + 1 === paso && !esperando}
              puntos={
                vertical
                  ? [[x + medio, y + ALTO + 3], [x + medio, y + salto - 3]]
                  : [[x + ANCHO + 3, y + ALTO / 2], [x + salto - 3, y + ALTO / 2]]
              }
            />
          )
        })}

        {/* Tras leer puede volver a buscar. */}
        <Flecha
          recorrida={paso >= LEER || !!datos[LEER]}
          puntos={
            vertical
              ? [
                  [leer.x + ANCHO + 3, leer.y + 12],
                  [leer.x + ANCHO + 22, leer.y + 12],
                  [leer.x + ANCHO + 22, buscar.y + ALTO / 2],
                  [buscar.x + ANCHO + 3, buscar.y + ALTO / 2],
                ]
              : [
                  [leer.x + medio, leer.y - 3],
                  [leer.x + medio, leer.y - 18],
                  [buscar.x + medio, leer.y - 18],
                  [buscar.x + medio, buscar.y - 3],
                ]
          }
        />
        <text
          x={vertical ? buscar.x + ANCHO + 30 : (leer.x + buscar.x) / 2 + medio}
          y={vertical ? buscar.y + ALTO / 2 + 16 : leer.y - 23}
          textAnchor={vertical ? 'start' : 'middle'}
          className="fill-tenue text-[11px]"
        >
          busca más
        </text>

        {/* Desvío por límite de peticiones. */}
        <Flecha
          recorrida={pausas > 0}
          activa={pausa === 'actual'}
          puntos={
            vertical
              ? [[leer.x + ANCHO + 3, leer.y + 24], [espera.x - 3, espera.y + 24]]
              : [[leer.x + 36, leer.y + ALTO + 3], [leer.x + 36, espera.y - 3]]
          }
        />
        <Flecha
          recorrida={pausas > 0}
          puntos={
            vertical
              ? [[espera.x - 3, espera.y + 40], [leer.x + ANCHO + 3, leer.y + 40]]
              : [[leer.x + ANCHO - 36, espera.y - 3], [leer.x + ANCHO - 36, leer.y + ALTO + 3]]
          }
        />
        <text
          x={vertical ? espera.x + medio : leer.x + 28}
          y={vertical ? espera.y + ALTO + 16 : leer.y + ALTO + 27}
          textAnchor={vertical ? 'middle' : 'end'}
          className="fill-tenue text-[11px]"
        >
          límite 429
        </text>
        <text
          x={vertical ? espera.x + medio : leer.x + ANCHO - 28}
          y={vertical ? espera.y + ALTO + 30 : leer.y + ALTO + 27}
          textAnchor={vertical ? 'middle' : 'start'}
          className="fill-tenue text-[11px]"
        >
          reintenta
        </text>

        {PASOS.map((texto, i) => (
          <Nodo key={texto} {...nodo(i)} texto={texto} dato={datos[i]} situacion={situacion(i)} />
        ))}
        <Nodo {...espera} texto="Esperar 10 s" dato={datoPausa} situacion={pausa} />
      </svg>
    )
  }

  return (
    <figure className="@container border-linea border-t px-5 py-4">
      {dibujar(false)}
      {dibujar(true)}
      <figcaption className={activa || fallo ? 'mt-3 text-sm break-words' : 'sr-only'}>
        <span className="sr-only">{descripcion}</span>
        <span aria-hidden>{fallo ? `Se detuvo en «${PASOS[paso]}»` : detalle}</span>
      </figcaption>
    </figure>
  )
}
