import { useEffect, useRef, useState } from 'react'
import { isSearchActive, type SearchState } from '../types'
import { useI18n } from '../i18n'
import { SearchFlow } from './SearchFlow'
import { Collapsible } from './Collapsible'

function duration(since: string, until: string | null, now: number) {
  const finished = until ? Date.parse(until) : now
  const seconds = Math.max(0, Math.round((finished - Date.parse(since)) / 1000))
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

export function Progress({ status: { search, runner_connected: runnerConnected } }: { status: SearchState }) {
  const { t, formatDateTime, translateServerMessage } = useI18n()
  const log = useRef<HTMLPreElement>(null)
  const pasted = useRef(true)
  const [now, setNow] = useState(Date.now)
  const active = isSearchActive(search)

  useEffect(() => {
    if (!active) return
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [active])

  // Follows the end of the log unless the user scrolled up to read.
  const lines = search?.logs.length
  useEffect(() => {
    const el = log.current
    if (el && pasted.current) el.scrollTop = el.scrollHeight
  }, [lines])

  return (
    <section aria-label={t('progress.aria')} className="space-y-3">
      {!runnerConnected && (
        <p role="alert" className="border-danger text-danger rounded-md border px-4 py-3 text-sm">
          {t('progress.runnerOffline')}
        </p>
      )}

      {search && (
        <div className="border-line bg-panel rounded-lg border">
          <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1 px-5 py-4">
            <p
              role="status"
              className={`font-semibold ${
                search.status === 'error' ? 'text-danger' : active ? 'text-accent' : ''
              }`}
            >
              {t(`progress.status.${search.status}`)}
            </p>
            <p className="text-muted text-sm">
              {t(`searchConfig.provider.${search.provider}`)}, {formatDateTime(search.created, { dateStyle: 'medium', timeStyle: 'short' })}
            </p>
            <p className="text-muted ml-auto text-sm tabular-nums">
              {duration(search.created, search.finished, now)}
            </p>
          </div>

          {search.error && (
            <p className="text-danger px-5 pb-4 text-sm break-words">{translateServerMessage(search.error)}</p>
          )}

          {/* Once finished, it collapses with the log to make room for the results. */}
          {search.status !== 'completed' && <SearchFlow search={search} />}

          <Collapsible
            id="progress.log"
            level="h3"
            title={search.status === 'completed' ? t('progress.pathAndLog') : t('progress.log')}
            count={search.logs.length}
            defaultOpen={search.status === 'error'}
            className="border-line border-t px-5 py-3"
          >
            {search.status === 'completed' && <SearchFlow search={search} />}
            <pre
              ref={log}
              tabIndex={0}
              onScroll={({ currentTarget: el }) => {
                pasted.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24
              }}
              className="text-muted max-h-64 overflow-y-auto px-5 pb-4 font-mono text-xs leading-relaxed break-words whitespace-pre-wrap"
            >
              {search.logs.map(translateServerMessage).join('\n') || t('progress.noLogs')}
            </pre>
          </Collapsible>
        </div>
      )}
    </section>
  )
}
