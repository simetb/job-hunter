import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { api, errorMessage } from '../api'
import { useI18n } from '../i18n'
import {
  PROVIDERS,
  isTaskActive,
  type Agent,
  type Diagnostics,
  type NewTask,
  type Preferences,
  type Provider,
  type Task,
} from '../types'
import { ChooseChromeNotice } from './ChooseChromeNotice'
import { AiConnection } from './AiConnection'
import { TaskStatus } from './TaskStatus'
import { Options } from './Options'

const INSTALL: Record<Agent, Record<Diagnostics['os'], string>> = {
  claude: {
    windows: 'winget install Anthropic.ClaudeCode',
    linux: 'curl -fsSL https://claude.ai/install.sh | bash',
    macos: 'curl -fsSL https://claude.ai/install.sh | bash',
  },
  codex: {
    windows: 'winget install OpenAI.Codex',
    linux: 'npm install -g @openai/codex',
    macos: 'npm install -g @openai/codex',
  },
}
const SIGN_IN: Record<Agent, string> = { claude: 'claude auth login', codex: 'codex login' }

interface Props {
  prefs: Preferences
  tasks: Task[]
  hasProfile: boolean
  totalCvs: number
  onTask: (task: NewTask) => Promise<boolean>
  onProvider: (provider: Provider) => void
  onDocuments: () => void
  onResults: () => void
}

function Step({ title, status, ready, children }: { title: string; status: string; ready: boolean; children: ReactNode }) {
  return (
    <li className="space-y-3 py-6 text-sm leading-relaxed">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h3 className="text-base font-semibold">{title}</h3>
        <p className={ready ? 'text-accent font-medium' : 'text-muted'}>{status}</p>
      </div>
      {children}
    </li>
  )
}

function Order({ text }: { text: string }) {
  const { t } = useI18n()
  const [copied, setCopied] = useState(false)
  return (
    <div className="bg-panel border-line mt-2 flex max-w-prose items-center justify-between gap-3 rounded-md border py-1.5 pr-1.5 pl-3">
      <code className="min-w-0 font-mono text-xs break-all">{text}</code>
      <button
        onClick={() => navigator.clipboard.writeText(text).then(() => setCopied(true), () => {})}
        aria-label={t('gettingStarted.copyCommandLabel', { command: text })}
        className="button shrink-0 !py-1"
      >
        {copied ? t('gettingStarted.copied') : t('gettingStarted.copy')}
      </button>
    </div>
  )
}

function ImportData() {
  const { t } = useI18n()
  const [folder, setFolder] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const importData = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await api.importData(folder)
      window.location.reload() // everything changes: preferences, profile, results and applications
    } catch (e) {
      setError(errorMessage(e))
      setBusy(false)
    }
  }
  return (
    <details className="max-w-prose">
      <summary className="text-muted hover:text-foreground">{t('gettingStarted.importSummary')}</summary>
      <form onSubmit={importData} className="mt-3 space-y-2">
        <label>
          <span className="label">{t('gettingStarted.importFolder')}</span>
          <input
            required
            value={folder}
            onChange={(e) => setFolder(e.target.value)}
            spellCheck={false}
            className="field"
          />
        </label>
        <p className="text-muted">
          {t('gettingStarted.importHelp')}
        </p>
        <button disabled={busy} className="button">
          {busy ? t('gettingStarted.importing') : t('gettingStarted.import')}
        </button>
        {error && (
          <p role="alert" className="text-danger break-words">
            {error}
          </p>
        )}
      </form>
    </details>
  )
}

export function GettingStarted({ prefs, tasks, hasProfile, totalCvs, onTask, onProvider, onDocuments, onResults }: Props) {
  const { t, tPlural, translateServerMessage } = useI18n()
  const [canImport, setCanImport] = useState(false)
  const requested = useRef(false)
  const diagnostics = tasks.find((task) => task.type === 'diagnostics')
  const chrome = tasks.find((task) => task.type === 'chrome')
  const checking = isTaskActive(diagnostics)

  useEffect(() => void api.installation().then((i) => setCanImport(i.can_import), () => {}), [])
  // Checked on entry: what is installed may have changed since last time.
  useEffect(() => {
    if (requested.current || checking) return
    requested.current = true
    void onTask({ type: 'diagnostics' })
  }, [checking, onTask])

  const data = diagnostics?.result
  const ai = prefs.ai_provider
  const connection = tasks.find((task) => task.type === 'connection')
  const agent = ai === 'api' ? undefined : data?.agents[ai]
  const withAi = ai === 'api' ? connection?.status === 'completed' : !!agent?.logged_in
  const withData = hasProfile || totalCvs > 0
  const withSearch = prefs.job_titles.length > 0 && prefs.locations.length > 0
  const withClaude = !!data?.agents.claude.logged_in
  const allDone = withAi && withData && withSearch

  return (
    <section aria-labelledby="heading-start">
      <h2 id="heading-start" className="font-semibold">
        {t('gettingStarted.title')}
      </h2>
      <p className="text-muted mt-1 max-w-prose text-sm leading-relaxed">
        {allDone ? t('gettingStarted.allDone') : t('gettingStarted.intro')}
      </p>

      <ol className="divide-line border-line mt-6 divide-y border-y">
        <Step
          title={t('gettingStarted.step1')}
          ready={withAi}
          status={
            withAi
              ? t('gettingStarted.statusReady')
              : ai !== 'api' && (checking || !diagnostics)
                ? t('gettingStarted.statusChecking')
                : t('gettingStarted.statusPending')
          }
        >
          <p className="text-muted max-w-prose">
            {t('gettingStarted.step1Help')}
          </p>
          <Options label={t('gettingStarted.chosenAi')} single options={PROVIDERS} values={[ai]} onChange={([p]) => onProvider(p)} />
          {ai === 'api' ? (
            <AiConnection tasks={tasks} onTask={onTask} />
          ) : (
            <>
              {diagnostics && <TaskStatus task={diagnostics} text={t('gettingStarted.checkingAgents')} />}
              {data && agent && (
                <div>
                  <p className={agent.logged_in ? 'text-accent' : 'text-muted'}>
                    {agent.logged_in
                      ? t('gettingStarted.agentReady', { provider: PROVIDERS[ai], version: agent.version ?? '' })
                      : agent.version
                        ? t('gettingStarted.agentNotSignedIn', { provider: PROVIDERS[ai] })
                        : t('gettingStarted.agentMissing', { provider: PROVIDERS[ai] })}
                  </p>
                  {agent.problem && <p className="text-danger max-w-prose break-words">{translateServerMessage(agent.problem)}</p>}
                  {!agent.logged_in && (
                    <>
                      {!agent.version && <Order text={INSTALL[ai][data.os]} />}
                      <Order text={SIGN_IN[ai]} />
                      <p className="text-muted mt-3 max-w-prose">
                        {t('gettingStarted.runIn', {
                          commands: tPlural('gettingStarted.runCommand', agent.version ? 1 : 2),
                          where: data.os === 'windows' ? t('gettingStarted.powershell') : t('gettingStarted.terminal'),
                        })}
                      </p>
                    </>
                  )}
                </div>
              )}
              <button disabled={checking} onClick={() => onTask({ type: 'diagnostics' })} className="button">
                {t('gettingStarted.checkAgain')}
              </button>
            </>
          )}
        </Step>

        <Step
          title={t('gettingStarted.step2')}
          ready={withData}
          status={withData ? t('gettingStarted.statusReady') : t('gettingStarted.statusPending')}
        >
          <p className="text-muted max-w-prose">
            {hasProfile
              ? t('gettingStarted.profileSaved')
              : withData
                ? t('gettingStarted.cvExists')
                : t('gettingStarted.noData')}
          </p>
          <button onClick={onDocuments} className={`button ${withData ? '' : 'button-accent'}`}>
            {withData ? t('gettingStarted.viewDocuments') : t('gettingStarted.addDocuments')}
          </button>
          {canImport && !withData && <ImportData />}
        </Step>

        <Step
          title={t('gettingStarted.step3')}
          ready={withSearch}
          status={withSearch ? t('gettingStarted.statusReady') : t('gettingStarted.statusPending')}
        >
          <p className="text-muted max-w-prose">
            {withSearch
              ? t('gettingStarted.searchSummary', {
                  titles: prefs.job_titles.join(', '),
                  locations: prefs.locations.join(', '),
                })
              : t('gettingStarted.searchHelp')}
          </p>
        </Step>

        <Step
          title={t('gettingStarted.step4')}
          ready={chrome?.status === 'completed'}
          status={chrome?.status === 'completed' ? t('gettingStarted.statusReady') : t('gettingStarted.statusOptional')}
        >
          <p className="text-muted max-w-prose">
            {t('gettingStarted.chromeBefore')}{' '}
            <a
              href="https://claude.ai/chrome"
              target="_blank"
              rel="noopener noreferrer"
              className="text-accent underline underline-offset-4"
            >
              {t('gettingStarted.chromeLink')}
            </a>{' '}
            {t('gettingStarted.chromeAfter')}
          </p>
          {chrome?.status === 'completed' && chrome.result && <p>{t('gettingStarted.chromeConnected', { name: chrome.result.name })}</p>}
          {chrome && isTaskActive(chrome) && <ChooseChromeNotice logs={chrome.logs} />}
          {chrome && <TaskStatus task={chrome} text={t('gettingStarted.checkingChrome')} />}
          <button
            disabled={!withClaude || isTaskActive(chrome)}
            onClick={() => onTask({ type: 'chrome' })}
            className="button"
          >
            {t('gettingStarted.checkConnection')}
          </button>
          {data && !withClaude && <p className="text-muted">{t('gettingStarted.needsClaude')}</p>}
        </Step>
      </ol>

      {allDone && (
        <button onClick={onResults} className="button button-accent mt-6">
          {t('gettingStarted.goToResults')}
        </button>
      )}
    </section>
  )
}
