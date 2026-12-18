import type {
  AppAlert,
  Cv,
  Company,
  ExternalAi,
  SearchState,
  ManualStatus,
  NewTask,
  ApplyPacing,
  ApplyState,
  Batch,
  BatchDraft,
  NewBatch,
  Resolution,
  ReviewDecision,
  Template,
  Portal,
  Preferences,
  Application,
  Language,
  Provider,
  Results,
  Task,
} from './types'
import { t, translateServer } from './i18n'

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  let answer: Response
  try {
    answer = await fetch(`/api/${path}`, options)
  } catch {
    throw new Error(t('api.noBackend'))
  }
  const body = await answer.json().catch(() => null)
  if (answer.ok) return body as T

  const detail = body?.detail
  if (typeof detail === 'string') throw new Error(detail)
  if (Array.isArray(detail)) {
    // FastAPI validation errors
    throw new Error(
      detail
        .map((e) => {
          const field = e.loc.slice(1).join('.')
          const reason = translateServer(e.msg.replace(/^Value error, /, ''))
          return field === 'url' ? t('api.invalidLink', { reason }) : `${field}: ${reason}`
        })
        .join('; '),
    )
  }
  throw new Error(t('api.backendError', { status: answer.status }))
}

const json = (method: string, data: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(data),
})

const pdf = (method: string, file: File): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/pdf', 'X-File-Name': encodeURIComponent(file.name.slice(-120)) },
  body: file,
})

export const api = {
  openLink: (url: string) => request<null>('installation/open-link', json('POST', { url })),
  installation: () => request<{ can_import: boolean; desktop_alerts: boolean }>('installation'),
  alerts: () => request<AppAlert[]>('alerts'),
  alertSeen: (id: string) => request<null>(`alerts/${id}/seen`, { method: 'POST' }),
  saveNotifyOnSearchFinish: (enabled: boolean) =>
    request<Preferences>('preferences/notify-on-search-finish', json('PUT', { enabled })),
  importData: (folder: string) => request<null>('installation/import', json('POST', { folder })),
  browser: () => request<{ id: string; name: string } | null>('browser'),
  forgetBrowser: () => request<null>('browser', { method: 'DELETE' }),
  preferences: () => request<Preferences>('preferences'),
  savePreferences: (prefs: Preferences) => request<Preferences>('preferences', json('PUT', prefs)),
  savePortals: (portals: Portal[]) => request<Preferences>('preferences/portals', json('PUT', { portals })),
  saveCompanies: (companies: Company[]) => request<Preferences>('preferences/companies', json('PUT', { companies })),
  saveProvider: (provider: Provider) =>
    request<Preferences>('preferences/provider', json('PUT', { provider })),
  saveLanguage: (language: Language) => request<Preferences>('preferences/language', json('PUT', { language })),
  externalAi: () => request<ExternalAi | null>('external-ai'),
  /** With a null `api_key` the saved one is kept, as long as the address does not change. */
  saveExternalAi: (data: { base_url: string; model: string; api_key: string | null }) =>
    request<ExternalAi>('external-ai', json('PUT', data)),
  removeExternalAi: () => request<null>('external-ai', { method: 'DELETE' }),
  cvs: () => request<Cv[]>('cvs'),
  uploadCv: (file: File) => request<Cv[]>('cvs', pdf('POST', file)),
  template: () => request<Template | null>('template'),
  uploadTemplate: (file: File) => request<Template | null>('template', pdf('PUT', file)),
  removeTemplate: () => request<null>('template', { method: 'DELETE' }),
  makePrimary: (id: string) => request<Cv[]>(`cvs/${id}/primary`, { method: 'PUT' }),
  removeCv: (id: string) => request<Cv[]>(`cvs/${id}`, { method: 'DELETE' }),
  profile: () => request<{ content: string }>('profile').then((r) => r.content),
  saveProfile: (content: string) =>
    request<{ content: string }>('profile', json('PUT', { content })).then((r) => r.content),
  saveInterview: () =>
    request<{ content: string }>('profile/interview/save', { method: 'POST' }).then((r) => r.content),
  discardInterview: () => request<Task[]>('profile/interview', { method: 'DELETE' }),
  saveDraft: () =>
    request<{ content: string }>('profile/draft/save', { method: 'POST' }).then((r) => r.content),
  discardDraft: () => request<Task[]>('profile/draft', { method: 'DELETE' }),
  tasks: () => request<Task[]>('tasks'),
  createTask: (task: NewTask) => request<Task[]>('tasks', json('POST', task)),
  improve: (jobIds: string[], apply: boolean) =>
    request<Task[]>('improvements', json('POST', { job_ids: jobIds, apply })),
  finishImprovement: (jobIds: string[]) =>
    request<{ profile: string; tasks: Task[]; applications: Application[]; batch_draft: BatchDraft | null }>(
      'improvements/save',
      json('POST', { job_ids: jobIds }),
    ),
  discardImprovement: () => request<Task[]>('improvements', { method: 'DELETE' }),
  removeEvaluation: (job: string) => request<Task[]>(`evaluations/${job}`, { method: 'DELETE' }),
  searchState: () => request<SearchState>('search'),
  startSearch: () => request<SearchState>('search', { method: 'POST' }),
  applications: () => request<Application[]>('applications'),
  batches: () => request<Batch[]>('batches'),
  createBatch: (batch: NewBatch) => request<ApplyState>('batches', json('POST', batch)),
  pauseBatch: (id: string) => request<ApplyState>(`batches/${id}/pause`, { method: 'POST' }),
  resumeBatch: (id: string) => request<ApplyState>(`batches/${id}/resume`, { method: 'POST' }),
  stopBatch: (id: string) => request<ApplyState>(`batches/${id}/stop`, { method: 'POST' }),
  reviewApplication: (id: string, decision: ReviewDecision) =>
    request<ApplyState>(`applications/${id}/review`, json('POST', decision)),
  skipApplication: (id: string) => request<ApplyState>(`applications/${id}/skip`, { method: 'POST' }),
  resolveApplication: (id: string, resolution: Resolution) =>
    request<ApplyState>(`applications/${id}/resolve`, json('POST', resolution)),
  removeApplication: (id: string) => request<ApplyState>(`applications/${id}`, { method: 'DELETE' }),
  setApplicationStatus: (id: string, status: ManualStatus) =>
    request<ApplyState>(`applications/${id}`, json('PATCH', { status })),
  savePacing: (pacing: ApplyPacing) =>
    request<Preferences>('preferences/pacing', json('PUT', { apply_pacing: pacing })),
  results: () => request<Results>('results'),
}

export const TEMPLATE_URL = '/api/template/pdf'
export const cvUrl = (id: string) => `/api/cvs/${id}/pdf`

/** Message for display. Backend and runner messages are English, so they go through the catalog. */
export const errorMessage = (error: unknown) => translateServer(error instanceof Error ? error.message : String(error))
