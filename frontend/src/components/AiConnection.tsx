import { useEffect, useState, type FormEvent } from 'react'
import { api, errorMessage } from '../api'
import { useI18n } from '../i18n'
import { isTaskActive, type ExternalAi, type NewTask, type Task } from '../types'
import { TaskStatus } from './TaskStatus'

/** Common services, by address. Any other compatible one works. */
const SERVICES: [name: string, url: string][] = [
  ['OpenAI', 'https://api.openai.com/v1'],
  ['OpenRouter', 'https://openrouter.ai/api/v1'],
  ['Google Gemini', 'https://generativelanguage.googleapis.com/v1beta/openai'],
  ['Mistral', 'https://api.mistral.ai/v1'],
  ['Groq', 'https://api.groq.com/openai/v1'],
]
const OLLAMA_URL = 'http://localhost:11434/v1'

interface Props {
  tasks: Task[]
  onTask: (task: NewTask) => Promise<boolean>
}

/** Address, model and key of the external AI, with its check. */
export function AiConnection({ tasks, onTask }: Props) {
  const { t } = useI18n()
  const services = [...SERVICES, [t('aiConnection.ollamaLocal'), OLLAMA_URL]]
  const [saved, setSaved] = useState<ExternalAi | null>(null)
  const [baseUrl, setBaseUrl] = useState('')
  const [model, setModel] = useState('')
  const [apiKey, setApiKey] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const test = tasks.find((task) => task.type === 'connection')

  const show = (connection: ExternalAi | null) => {
    setSaved(connection)
    setBaseUrl(connection?.base_url ?? '')
    setModel(connection?.model ?? '')
    setApiKey('')
  }
  useEffect(() => void api.externalAi().then(show, (e) => setError(errorMessage(e))), [])

  const run = async (action: () => Promise<void>) => {
    setBusy(true)
    setError(null)
    await action().catch((e) => setError(errorMessage(e)))
    setBusy(false)
  }
  const save = (e: FormEvent) => {
    e.preventDefault()
    void run(async () => {
      show(await api.saveExternalAi({ base_url: baseUrl, model: model.trim(), api_key: apiKey.trim() || null }))
      await onTask({ type: 'connection' })
    })
  }
  const keepsApiKey = saved?.has_api_key && saved.base_url === baseUrl

  return (
    <form onSubmit={save} className="max-w-prose space-y-4 text-sm leading-relaxed">
      <p className="text-muted">
        {t('aiConnection.intro')}
      </p>
      <label className="block">
        <span className="label">{t('aiConnection.service')}</span>
        <select
          value={services.some(([, url]) => url === baseUrl) ? baseUrl : ''}
          onChange={(e) => setBaseUrl(e.target.value)}
          className="field"
        >
          <option value="">{t('aiConnection.other')}</option>
          {services.map(([name, url]) => (
            <option key={url} value={url}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <label className="block">
        <span className="label">{t('aiConnection.apiUrl')}</span>
        <input
          required
          type="url"
          maxLength={300}
          value={baseUrl}
          onChange={(e) => setBaseUrl(e.target.value)}
          placeholder={t('aiConnection.apiUrlPlaceholder')}
          spellCheck={false}
          className="field"
        />
      </label>
      <label className="block">
        <span className="label">{t('aiConnection.model')}</span>
        <input
          required
          maxLength={120}
          pattern="[A-Za-z0-9@][A-Za-z0-9._:\/@\[\]\-]*"
          title={t('aiConnection.modelTitle')}
          value={model}
          onChange={(e) => setModel(e.target.value)}
          spellCheck={false}
          className="field"
        />
      </label>
      <label className="block">
        <span className="label">{t('aiConnection.apiKey')}</span>
        <input
          type="password"
          autoComplete="off"
          maxLength={500}
          value={apiKey}
          onChange={(e) => setApiKey(e.target.value)}
          placeholder={keepsApiKey ? t('aiConnection.apiKeySaved') : ''}
          aria-describedby="hint-api-key"
          className="field"
        />
        <span id="hint-api-key" className="text-muted mt-1.5 block">
          {t('aiConnection.apiKeyHint')}
        </span>
      </label>
      <div className="flex flex-wrap gap-2">
        <button disabled={busy || isTaskActive(test)} className="button button-accent">
          {t('aiConnection.saveAndCheck')}
        </button>
        {saved && (
          <button
            type="button"
            disabled={busy}
            onClick={() => run(async () => show(await api.removeExternalAi()))}
            className="button"
          >
            {t('aiConnection.remove')}
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="text-danger break-words">
          {error}
        </p>
      )}
      {saved && test && <TaskStatus task={test} text={t('aiConnection.checking')} />}
      {saved && test?.status === 'completed' && test.result && (
        <p role="status" className={test.result.tools ? 'text-accent' : 'text-danger'}>
          {test.result.tools
            ? t('aiConnection.ok', { model: test.result.model })
            : t('aiConnection.noTools', { model: test.result.model })}
        </p>
      )}
    </form>
  )
}
