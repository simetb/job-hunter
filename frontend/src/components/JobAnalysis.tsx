import type { Analysis } from '../types'
import { useI18n } from '../i18n'
import { Collapsible } from './Collapsible'

type Requirement = Analysis['requirements'][number]

function Requirements({ id, title, list }: { id: string; title: string; list: Requirement[] }) {
  const { t } = useI18n()
  if (!list.length) return null
  return (
    <Collapsible id={`jobAnalysis.${id}`} level="h4" title={title} count={list.length}>
      <ul className="divide-line divide-y">
        {list.map((r) => (
          <li key={r.requirement} className="space-y-1 py-3">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4">
              <p className="font-medium">{r.requirement}</p>
              <p className={`text-xs ${r.status === 'missing' ? 'text-danger' : 'text-accent'}`}>
                {t(`jobAnalysis.status.${r.status}`)}
                <span className="text-muted">
                  {t('jobAnalysis.requirementMeta', {
                    kind: r.mandatory ? t('jobAnalysis.mandatory') : t('jobAnalysis.desirable'),
                    impact: r.impact,
                  })}
                </span>
              </p>
            </div>
            <p className="text-muted leading-relaxed">{r.detail}</p>
            {r.improvement && <p className="leading-relaxed">{r.improvement}</p>}
          </li>
        ))}
      </ul>
    </Collapsible>
  )
}

function Percentage({ name, value, reason }: { name: string; value: number; reason?: string }) {
  return (
    <li className="grid grid-cols-[3rem_1fr] gap-x-2">
      <span className="text-accent font-semibold tabular-nums">{value}%</span>
      <span className="min-w-0 break-words">
        {name}
        {reason && <span className="text-muted block leading-relaxed">{reason}</span>}
      </span>
    </li>
  )
}

/** `low`: with a low match, the missing requirements are shown expanded. */
export function JobAnalysis({ analysis, low }: { analysis: Analysis; low: boolean }) {
  const { t } = useI18n()
  const { summary, cvs, profile_match: profile, requirements, full_posting: fullPosting } = analysis
  const met = requirements.filter((r) => r.status === 'met')
  const count = requirements.filter((r) => r.status === 'in_profile')
  const missing = requirements.filter((r) => r.status === 'partial' || r.status === 'missing')

  return (
    <div className="bg-panel border-line max-w-prose space-y-4 rounded-lg border p-4 text-sm">
      <div>
        <h4 className="font-medium">{profile === null ? t('jobAnalysis.compareCv') : t('jobAnalysis.compareProfile')}</h4>
        <p className="mt-1 leading-relaxed">{summary}</p>
      </div>
      {!fullPosting && (
        <p className="text-muted">
          {t('jobAnalysis.partialPosting')}
        </p>
      )}
      {profile === null && (
        <p className="text-muted">
          {t('jobAnalysis.noProfile')}
        </p>
      )}
      <ul className="space-y-2">
        {profile !== null && <Percentage name={t('jobAnalysis.withProfile')} value={profile} />}
        {cvs.map((c) => (
          <Percentage key={c.cv_id} name={profile === null ? c.name : t('jobAnalysis.accordingTo', { name: c.name })} value={c.match} reason={c.reason} />
        ))}
      </ul>
      <Collapsible
        id="jobAnalysis.howToImprove"
        level="h4"
        title={t('jobAnalysis.howToImprove', { count: count.length + missing.length })}
        defaultOpen={low}
      >
        <div className="space-y-4">
          <Requirements id="notInCv" title={t('jobAnalysis.notInCv')} list={count} />
          <Requirements id="toCover" title={t('jobAnalysis.toCover')} list={missing} />
          {!count.length && !missing.length && <p className="text-muted">{t('jobAnalysis.allCovered')}</p>}
        </div>
      </Collapsible>
      {met.length > 0 && (
        <Collapsible id="jobAnalysis.met" level="h4" title={t('jobAnalysis.metRequirements', { count: met.length })} defaultOpen={false}>
          <ul className="space-y-2">
            {met.map((r) => (
              <li key={r.requirement}>
                {r.requirement}
                <span className="text-muted block leading-relaxed">{r.detail}</span>
              </li>
            ))}
          </ul>
        </Collapsible>
      )}
    </div>
  )
}
