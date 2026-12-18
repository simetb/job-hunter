import { useId } from 'react'
import { cvUrl } from '../api'
import { useI18n } from '../i18n'
import { suggestedCv, type Cv, type Job, type ReviewDecision } from '../types'

/** An existing CV, or a recommended one to be created for the job. */
export type CvPick = { kind: 'cv'; id: string } | { kind: 'create' }

export const pickToDecision = (pick: CvPick): ReviewDecision =>
  pick.kind === 'cv' ? { action: 'continue', cv_id: pick.id } : { action: 'create_cv' }

/** CVs offered for a job: the uploaded ones, plus those already generated for it. */
export const cvsForJob = (job: Job, cvs: Cv[]) => cvs.filter((c) => !c.generated || c.job_id === job.key)

/** Initial choice: the CV already assigned, else the one generated for the job, else the default one. */
export function initialPick(job: Job, cvs: Cv[], assigned?: string | null): CvPick | null {
  const offered = cvsForJob(job, cvs)
  const chosen = offered.find((c) => c.id === assigned) ?? suggestedCv(job, offered)
  return chosen ? { kind: 'cv', id: chosen.id } : null
}

interface Props {
  job: Job
  cvs: Cv[]
  hasProfile: boolean
  value: CvPick | null
  onChange: (pick: CvPick) => void
}

/** Radio list to choose which CV to apply with, or to ask for a recommended one. */
export function CvChoice({ job, cvs, hasProfile, value, onChange }: Props) {
  const { t, translateServerMessage } = useI18n()
  const group = useId()
  const offered = cvsForJob(job, cvs)
  const selected = value?.kind === 'cv' ? offered.find((c) => c.id === value.id) : undefined

  return (
    <fieldset className="space-y-2">
      <legend className="label">{t('batch.cvChoice.legend')}</legend>
      {offered.map((cv) => (
        <div
          key={cv.id}
          className={`flex items-start justify-between gap-3 rounded-md border p-3 ${
            selected?.id === cv.id ? 'border-accent' : 'border-line'
          }`}
        >
          <label className="flex min-w-0 cursor-pointer gap-3">
            <input
              type="radio"
              name={group}
              checked={selected?.id === cv.id}
              onChange={() => onChange({ kind: 'cv', id: cv.id })}
              className="mt-0.5 size-4 shrink-0"
            />
            <span className="min-w-0 break-words">
              {cv.generated ? t('batch.cvChoice.generated', { name: cv.name }) : cv.name}
              {cv.primary && <span className="text-muted ml-2">{t('batch.cvChoice.default')}</span>}
            </span>
          </label>
          <a href={cvUrl(cv.id)} target="_blank" rel="noopener" className="text-accent shrink-0 underline-offset-4 hover:underline">
            {t('batch.cvChoice.view')}
          </a>
        </div>
      ))}
      <label
        className={`flex gap-3 rounded-md border p-3 ${value?.kind === 'create' ? 'border-accent' : 'border-line'} ${
          hasProfile ? 'cursor-pointer' : 'opacity-60'
        }`}
      >
        <input
          type="radio"
          name={group}
          checked={value?.kind === 'create'}
          disabled={!hasProfile}
          onChange={() => onChange({ kind: 'create' })}
          className="mt-0.5 size-4 shrink-0"
        />
        <span className="min-w-0">
          <span className="block font-medium">{t('batch.cvChoice.create')}</span>
          <span className="text-muted block leading-relaxed">
            {hasProfile ? t('batch.cvChoice.createHelp') : t('batch.cvChoice.needsProfile')}
          </span>
        </span>
      </label>
      {selected && selected.generated && selected.warnings.length > 0 && (
        <ul className="text-muted list-disc space-y-1 pl-5 leading-relaxed">
          {selected.warnings.map((w) => (
            <li key={w}>{translateServerMessage(w)}</li>
          ))}
        </ul>
      )}
    </fieldset>
  )
}
