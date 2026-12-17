import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useI18n } from '../i18n'
import { MAX_IMPROVEMENT_JOBS, type Cv, type BatchOptions } from '../types'

interface OptionProps {
  group: string
  chosen: boolean
  disabled?: boolean
  title: string
  children: ReactNode
  onChoose: () => void
}

function Option({ group, chosen, disabled, title, children, onChoose }: OptionProps) {
  return (
    <label
      className={`flex gap-3 rounded-md border p-3 ${chosen ? 'border-accent' : 'border-line'} ${
        disabled ? 'opacity-60' : 'hover:border-muted cursor-pointer'
      }`}
    >
      <input
        type="radio"
        name={group}
        checked={chosen}
        disabled={disabled}
        onChange={onChoose}
        className="mt-0.5 size-4 shrink-0"
      />
      <span className="min-w-0">
        <span className="block font-medium">{title}</span>
        <span className="text-muted block leading-relaxed break-words">{children}</span>
      </span>
    </label>
  )
}

interface Props {
  total: number
  defaultCv: Cv | undefined
  hasProfile: boolean
  onCancel: () => void
  onApply: (options: BatchOptions) => Promise<void>
  /** First completes the profile with what the jobs ask for. */
  onImprove: (requireApproval: boolean) => Promise<void>
}

/** Asks which CV to use to apply to several jobs. Needs at least a CV or the profile. */
export function ApplyDialog({ total, defaultCv, hasProfile, onCancel, onApply, onImprove }: Props) {
  const { t, tPlural } = useI18n()
  const dialog = useRef<HTMLDialogElement>(null)
  const [cv, setCv] = useState<'default' | 'create' | 'improve'>(defaultCv ? 'default' : 'create')
  const [requireApproval, setRequireApproval] = useState(true)
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => dialog.current?.showModal(), [])

  return (
    <dialog
      ref={dialog}
      aria-labelledby="heading-apply"
      onClose={onCancel}
      className="bg-panel text-foreground border-line m-auto w-[calc(100%-2rem)] max-w-lg rounded-lg border p-5 text-sm backdrop:bg-black/60 sm:p-6"
    >
      <form
        onSubmit={async (e) => {
          e.preventDefault()
          setSubmitting(true)
          await (cv === 'improve' ? onImprove(requireApproval) : onApply({ create_cv: cv === 'create', require_approval: requireApproval }))
          setSubmitting(false)
        }}
        className="space-y-5"
      >
        <h2 id="heading-apply" className="text-base font-semibold">
          {tPlural('applyDialog.title', total)}
        </h2>

        <fieldset className="space-y-2">
          <legend className="label">{t('applyDialog.cvLegend')}</legend>
          <Option
            group="cv"
            chosen={cv === 'default'}
            disabled={!defaultCv}
            title={t('applyDialog.default')}
            onChoose={() => setCv('default')}
          >
            {defaultCv
              ? t('applyDialog.defaultDesc', { name: defaultCv.name })
              : t('applyDialog.noCv')}
          </Option>
          <Option
            group="cv"
            chosen={cv === 'create'}
            disabled={!hasProfile}
            title={t('applyDialog.create')}
            onChoose={() => setCv('create')}
          >
            {hasProfile
              ? t('applyDialog.createDesc')
              : t('applyDialog.needsProfile')}
          </Option>
          <Option
            group="cv"
            chosen={cv === 'improve'}
            disabled={!hasProfile || total > MAX_IMPROVEMENT_JOBS}
            title={t('applyDialog.improve')}
            onChoose={() => setCv('improve')}
          >
            {!hasProfile
              ? t('applyDialog.needsProfile')
              : total > MAX_IMPROVEMENT_JOBS
                ? t('applyDialog.improveMax', { max: MAX_IMPROVEMENT_JOBS })
                : t('applyDialog.improveDesc')}
          </Option>
        </fieldset>

        {cv !== 'default' && (
          <fieldset className="space-y-2">
            <legend className="label">{t('applyDialog.reviewLegend')}</legend>
            <Option group="approval" chosen={requireApproval} title={t('applyDialog.askApproval')} onChoose={() => setRequireApproval(true)}>
              {t('applyDialog.askApprovalDesc')}
            </Option>
            <Option
              group="approval"
              chosen={!requireApproval}
              title={t('applyDialog.noApproval')}
              onChoose={() => setRequireApproval(false)}
            >
              {t('applyDialog.noApprovalDesc')}
            </Option>
          </fieldset>
        )}

        <p className="text-muted leading-relaxed">
          {t('applyDialog.note')}
        </p>
        <div className="flex justify-end gap-3">
          <button type="button" onClick={() => dialog.current?.close()} className="button">
            {t('applyDialog.cancel')}
          </button>
          <button disabled={submitting} className="button button-accent">
            {cv === 'improve' ? t('applyDialog.continue') : t('applyDialog.apply')}
          </button>
        </div>
      </form>
    </dialog>
  )
}
