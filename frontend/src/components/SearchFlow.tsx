import { isSearchActive, type Search } from '../types'
import { useI18n, type PluralKey, type TranslationKey, type Vars } from '../i18n'

type Translate = (key: TranslationKey, vars?: Vars) => string
type TranslatePlural = (key: PluralKey, count: number) => string

/** Steps of the main path. "Wait" is a detour that returns to "Read jobs". */
const STEPS = ['prepare', 'search', 'read', 'filter', 'validate', 'results'] as const
const [PREPARE, SEARCH, READ, FILTER, VALIDATE, RESULTS] = STEPS.map((_, i) => i)

type Situation = 'done' | 'current' | 'failure' | 'pending'

const count = (tPlural: TranslatePlural, key: PluralKey, n: number) => (n ? tPlural(key, n) : '')

function describePage(text: string, t: Translate) {
  if (!URL.canParse(text)) return t('flow.reading', { text })
  const { hostname, pathname } = new URL(text)
  if (/(^|\.)linkedin\.com$/.test(hostname)) {
    const company = pathname.match(/^\/company\/([^/]+)/)?.[1]
    if (company) return t('flow.linkedinCompany', { company })
    if (/^\/(posts|feed)\//.test(pathname)) return t('flow.linkedinPost')
  }
  return t('flow.readingSite', { host: hostname.replace(/^www\./, '') })
}

/** Works out from the log how far the search has got. */
function readLog(search: Search, t: Translate, tPlural: TranslatePlural) {
  const { logs, status, total } = search
  let searches = 0
  let pauses = 0
  const pages = new Set<string>()
  let step = PREPARE
  let waiting = false
  let detail = status === 'pending' ? t('flow.queued') : t('flow.readingInputs')

  for (const line of logs) {
    const [, type, text] = line.match(/^\[(\S+)\] (.*)$/) ?? []
    if (type === 'search') {
      searches++
      step = SEARCH
      detail = t('flow.searching', { query: text })
    } else if (type === 'open') {
      pages.add(text)
      step = READ
      detail = describePage(text, t)
    } else if (type === 'wait') {
      pauses++
      step = READ
      detail = t('flow.rateLimited')
    } else if (line.includes('PHASE: FILTERING')) {
      step = FILTER
      detail = t('flow.filtering')
    } else if (type === 'done') {
      step = VALIDATE
      detail = t('flow.validating')
    }
    // The agent's comments and warnings do not change the step.
    if (type !== 'agent' && type !== 'warning') waiting = type === 'wait'
  }
  if (status === 'completed') {
    step = RESULTS
    detail = ''
  }
  const data = [
    '',
    count(tPlural, 'flow.searches', searches),
    count(tPlural, 'flow.pages', pages.size),
    '',
    '',
    status === 'completed' ? count(tPlural, 'flow.jobs', total ?? 0) || t('flow.noJobs') : '',
  ]
  return { step, waiting, detail, data, pauses }
}

const WIDTH = 112
const HEIGHT = 52
const STROKE: Record<Situation, string> = {
  done: 'stroke-accent',
  current: 'stroke-accent',
  failure: 'stroke-danger',
  pending: 'stroke-line',
}

function FlowNode({ x, y, text, detail, situation }: { x: number; y: number; text: string; detail: string; situation: Situation }) {
  const current = situation === 'current'
  const color = current ? 'fill-background' : situation === 'pending' ? 'fill-muted' : situation === 'failure' ? 'fill-danger' : 'fill-foreground'
  return (
    <g>
      {current && (
        <rect
          x={x - 4}
          y={y - 4}
          width={WIDTH + 8}
          height={HEIGHT + 8}
          rx={11}
          className="stroke-accent fill-none motion-safe:animate-pulse"
          strokeWidth={2}
          opacity={0.5}
        />
      )}
      <rect
        x={x}
        y={y}
        width={WIDTH}
        height={HEIGHT}
        rx={8}
        strokeWidth={1.5}
        className={`${STROKE[situation]} ${current ? 'fill-accent' : 'fill-background'}`}
      />
      <text x={x + WIDTH / 2} y={y + (detail ? 22 : 30)} textAnchor="middle" className={`${color} text-[13px] font-medium`}>
        {text}
      </text>
      {detail && (
        <text x={x + WIDTH / 2} y={y + 39} textAnchor="middle" className={`${current ? 'fill-background' : 'fill-muted'} text-[12px]`}>
          {detail}
        </text>
      )}
    </g>
  )
}

/** Arrow between two points, or with bends if more are given. */
function Arrow({ points, traveled, active }: { points: [number, number][]; traveled: boolean; active?: boolean }) {
  const [x, y] = points[points.length - 1]
  const [px, py] = points[points.length - 2]
  const angle = (Math.atan2(y - py, x - px) * 180) / Math.PI
  const color = traveled || active ? 'stroke-accent' : 'stroke-line'
  return (
    <g className={color} fill="none" strokeWidth={1.5} strokeLinecap="round" strokeLinejoin="round">
      <polyline points={points.map((p) => p.join()).join(' ')} className={active ? 'flow-active' : ''} />
      <path d="M-5 -4L0 0L-5 4" transform={`translate(${x} ${y}) rotate(${angle})`} />
    </g>
  )
}

/** Search flowchart: horizontal or, if it does not fit, vertical. */
export function SearchFlow({ search }: { search: Search }) {
  const { t, tPlural } = useI18n()
  const { step, waiting, detail, data, pauses } = readLog(search, t, tPlural)
  const active = isSearchActive(search)
  const failure = search.status === 'error'

  const situation = (i: number): Situation => {
    if (i === step && !(i === READ && waiting && active)) {
      if (failure) return 'failure'
      return active ? 'current' : 'done'
    }
    return i <= step || data[i] ? 'done' : 'pending'
  }
  const pause: Situation = waiting && active ? 'current' : pauses ? 'done' : 'pending'
  const pauseDetail = count(tPlural, 'flow.pauses', pauses)
  const description = t('flow.description', { step: step + 1, total: STEPS.length, name: t(`flow.step.${STEPS[step]}`), detail })

  const draw = (vertical: boolean) => {
    const jump = vertical ? HEIGHT + 24 : WIDTH + 22
    const node = (i: number) => (vertical ? { x: 6, y: 6 + i * jump } : { x: 6 + i * jump, y: 34 })
    const read = node(READ)
    const searchNode = node(SEARCH)
    const wait = vertical ? { x: read.x + WIDTH + 64, y: read.y } : { x: read.x, y: read.y + HEIGHT + 46 }
    const width = vertical ? wait.x + WIDTH + 6 : 12 + STEPS.length * jump - 22
    const height = vertical ? 12 + STEPS.length * jump - 24 : wait.y + HEIGHT + 6
    const middle = WIDTH / 2

    return (
      <svg
        viewBox={`0 0 ${width} ${height}`}
        aria-hidden
        className={vertical ? 'mx-auto block w-full max-w-80 @2xl:hidden' : 'hidden w-full @2xl:block'}
      >
        {STEPS.slice(1).map((_, i) => {
          const { x, y } = node(i)
          const traveled = i + 1 <= step || !!data[i + 1]
          return (
            <Arrow
              key={i}
              traveled={traveled}
              active={active && i + 1 === step && !waiting}
              points={
                vertical
                  ? [[x + middle, y + HEIGHT + 3], [x + middle, y + jump - 3]]
                  : [[x + WIDTH + 3, y + HEIGHT / 2], [x + jump - 3, y + HEIGHT / 2]]
              }
            />
          )
        })}

        {/* After reading it can go back to searching. */}
        <Arrow
          traveled={step >= READ || !!data[READ]}
          points={
            vertical
              ? [
                  [read.x + WIDTH + 3, read.y + 12],
                  [read.x + WIDTH + 22, read.y + 12],
                  [read.x + WIDTH + 22, searchNode.y + HEIGHT / 2],
                  [searchNode.x + WIDTH + 3, searchNode.y + HEIGHT / 2],
                ]
              : [
                  [read.x + middle, read.y - 3],
                  [read.x + middle, read.y - 18],
                  [searchNode.x + middle, read.y - 18],
                  [searchNode.x + middle, searchNode.y - 3],
                ]
          }
        />
        <text
          x={vertical ? searchNode.x + WIDTH + 30 : (read.x + searchNode.x) / 2 + middle}
          y={vertical ? searchNode.y + HEIGHT / 2 + 16 : read.y - 23}
          textAnchor={vertical ? 'start' : 'middle'}
          className="fill-muted text-[11px]"
        >
          {t('flow.searchMore')}
        </text>

        {/* Detour caused by a rate limit. */}
        <Arrow
          traveled={pauses > 0}
          active={pause === 'current'}
          points={
            vertical
              ? [[read.x + WIDTH + 3, read.y + 24], [wait.x - 3, wait.y + 24]]
              : [[read.x + 36, read.y + HEIGHT + 3], [read.x + 36, wait.y - 3]]
          }
        />
        <Arrow
          traveled={pauses > 0}
          points={
            vertical
              ? [[wait.x - 3, wait.y + 40], [read.x + WIDTH + 3, read.y + 40]]
              : [[read.x + WIDTH - 36, wait.y - 3], [read.x + WIDTH - 36, read.y + HEIGHT + 3]]
          }
        />
        <text
          x={vertical ? wait.x + middle : read.x + 28}
          y={vertical ? wait.y + HEIGHT + 16 : read.y + HEIGHT + 27}
          textAnchor={vertical ? 'middle' : 'end'}
          className="fill-muted text-[11px]"
        >
          {t('flow.limit429')}
        </text>
        <text
          x={vertical ? wait.x + middle : read.x + WIDTH - 28}
          y={vertical ? wait.y + HEIGHT + 30 : read.y + HEIGHT + 27}
          textAnchor={vertical ? 'middle' : 'start'}
          className="fill-muted text-[11px]"
        >
          {t('flow.retries')}
        </text>

        {STEPS.map((text, i) => (
          <FlowNode key={text} {...node(i)} text={t(`flow.step.${text}`)} detail={data[i]} situation={situation(i)} />
        ))}
        <FlowNode {...wait} text={t('flow.wait')} detail={pauseDetail} situation={pause} />
      </svg>
    )
  }

  return (
    <figure className="@container border-line border-t px-5 py-4">
      {draw(false)}
      {draw(true)}
      <figcaption className={active || failure ? 'mt-3 text-sm break-words' : 'sr-only'}>
        <span className="sr-only">{description}</span>
        <span aria-hidden>{failure ? t('flow.stoppedAt', { name: t(`flow.step.${STEPS[step]}`) }) : detail}</span>
      </figcaption>
    </figure>
  )
}
