import { useI18n } from '../i18n'
import type { Review } from '../types'
import { Collapsible } from './Collapsible'

function List({ id, title, pairs }: { id: string; title: string; pairs: [string, string][] }) {
  if (!pairs.length) return null
  return (
    <Collapsible id={`cvReview.${id}`} level="h4" title={title} count={pairs.length}>
      <ul className="divide-line divide-y">
        {pairs.map(([problem, fix]) => (
          <li key={problem} className="space-y-1 py-2.5 leading-relaxed">
            <p className="text-muted">{problem}</p>
            <p>{fix}</p>
          </li>
        ))}
      </ul>
    </Collapsible>
  )
}

/** Marks where the highlighted percentage goes inside the translated sentence. */
const MARK = '\u0000'

export function CvReview({ review }: { review: Review }) {
  const { t, translateServerMessage } = useI18n()
  const { summary, coverage, omissions, improvements, discrepancies } = review
  const [before, after] = t('cvReview.coverage', { percent: MARK }).split(MARK)
  return (
    <div className="bg-panel border-line max-w-prose space-y-4 rounded-lg border p-4 text-sm">
      {coverage === null ? (
        <p className="text-muted">{t('cvReview.noCoverage')}</p>
      ) : (
        <p>
          {before}
          <span className="text-accent font-semibold tabular-nums">{coverage}%</span>
          {after}
        </p>
      )}
      <p className="leading-relaxed">{translateServerMessage(summary)}</p>
      <List id="omissions" title={t('cvReview.omissions')} pairs={omissions.map((o) => [o.experience, o.suggestion])} />
      <List id="improvements" title={t('cvReview.improvements')} pairs={improvements.map((m) => [m.problem, m.fix])} />
      {discrepancies.length > 0 && (
        <Collapsible id="cvReview.discrepancies" level="h4" title={t('cvReview.discrepancies')} count={discrepancies.length}>
          <ul className="list-disc space-y-1 pl-5 leading-relaxed">
            {discrepancies.map((d) => (
              <li key={d}>{d}</li>
            ))}
          </ul>
        </Collapsible>
      )}
    </div>
  )
}
