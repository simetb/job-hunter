import { useState } from 'react'
import { MODELS, RECOMMENDED_MODELS, type Models, type Provider, type ModelUse } from '../types'
import { useI18n } from '../i18n'

interface Props {
  provider: Provider
  models: Models
  onChange: (models: Models) => void
}

export function ModelSelector({ provider, models, onChange }: Props) {
  const { t } = useI18n()
  // Applications always use Claude, even when searching with another AI.
  const rows: [Provider, ModelUse][] = [
    [provider, 'search'],
    [provider, 'analysis'],
    [provider, 'cv'],
    ['claude', 'apply'],
  ]
  const changed = rows.some(
    ([cli, use]) => (models[cli] as Record<ModelUse, string>)[use] !== (RECOMMENDED_MODELS[cli] as Record<ModelUse, string>)[use],
  )
  return (
    <details className="group">
      <summary className="hover:text-accent flex list-none items-center gap-2 text-sm font-medium [&::-webkit-details-marker]:hidden">
        <svg
          aria-hidden
          viewBox="0 0 12 12"
          className="size-3 shrink-0 transition-transform group-open:rotate-90"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.75"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M4 2l4 4-4 4" />
        </svg>
        {t('modelSelector.title')}
        <span className="text-muted ml-auto font-normal">{changed
            ? t('modelSelector.custom')
            : provider === 'api'
              ? t('modelSelector.connection')
              : t('modelSelector.recommended')}</span>
      </summary>
      <div className="mt-3 space-y-3">
        {rows.map(([cli, use]) => (
          <Row
            key={`${cli}-${use}`}
            cli={cli}
            label={
              cli === provider
                ? t(`modelSelector.use.${use}`)
                : t('modelSelector.useOther', { use: t(`modelSelector.use.${use}`), provider: t(`searchConfig.provider.${cli}`) })
            }
            value={(models[cli] as Record<ModelUse, string>)[use]}
            recommended={(RECOMMENDED_MODELS[cli] as Record<ModelUse, string>)[use]}
            onChange={(value) => onChange({ ...models, [cli]: { ...models[cli], [use]: value } })}
          />
        ))}
      </div>
    </details>
  )
}

interface RowProps {
  cli: Provider
  label: string
  value: string
  recommended: string
  onChange: (value: string) => void
}

function Row({ cli, label, value, recommended, onChange }: RowProps) {
  const { t } = useI18n()
  const options = MODELS[cli]
  const [other, setOther] = useState(value !== '' && !(value in options))

  return (
    <div>
      <label>
        <span className="text-muted mb-1 block text-sm">{label}</span>
        <select
          value={other ? 'other' : value}
          onChange={(e) => {
            const chosen = e.target.value
            setOther(chosen === 'other')
            onChange(chosen === 'other' ? '' : chosen)
          }}
          className="field"
        >
          {Object.entries(options).map(([id, name]) => (
            <option key={id} value={id}>
              {name}
              {id === recommended && t('modelSelector.recommendedSuffix')}
            </option>
          ))}
          <option value="">{cli === 'api' ? t('modelSelector.connection') : t('modelSelector.providerDefault', { provider: t(`searchConfig.provider.${cli}`) })}</option>
          <option value="other">{t('modelSelector.other')}</option>
        </select>
      </label>
      {other && (
        <input
          required
          // If the group is collapsed, the browser could not show the error.
          onInvalid={(e) => e.currentTarget.closest('details')?.setAttribute('open', '')}
          autoFocus={value === ''}
          maxLength={120}
          pattern={cli === 'api' ? '[A-Za-z0-9@][A-Za-z0-9._:\\/@\\[\\]\\-]*' : '[A-Za-z0-9][A-Za-z0-9._\\[\\]\\-]*'}
          title={t('modelSelector.nameTitle')}
          aria-label={t('modelSelector.nameLabel', { use: label.toLowerCase() })}
          placeholder={{ claude: 'claude-opus-5', codex: 'gpt-6-sol', api: 'proveedor/modelo' }[cli]}
          value={value}
          onChange={(e) => onChange(e.target.value.trim())}
          className="field mt-2"
        />
      )}
    </div>
  )
}
