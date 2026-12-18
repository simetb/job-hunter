import { t, type TranslationKey } from './i18n'

/** `api`: an external AI with an OpenAI-compatible API. */
export type Provider = 'claude' | 'codex' | 'api'
/** The ones installed on the computer. */
export type Agent = Exclude<Provider, 'api'>
export type Language = 'en' | 'es'
export type WorkMode = 'remote' | 'hybrid' | 'onsite'
export type ExperienceLevel = 'internship' | 'junior' | 'mid-level' | 'senior' | 'lead'

export type ModelUse = 'search' | 'analysis' | 'cv' | 'apply'

/** Model for each use. Empty: the CLI default. */
export interface Models {
  claude: Record<ModelUse, string>
  codex: Record<Exclude<ModelUse, 'apply'>, string>
  /** Empty: the one from the connection. */
  api: Record<Exclude<ModelUse, 'apply'>, string>
}

/** Listings from job portals, or posts on company and recruiter LinkedIn walls. */
export type SearchType = 'jobs' | 'posts'

/** Job site to search, including its subdomains. */
export interface Portal {
  name: string
  domain: string
}

export interface Company {
  name: string
  /** Domain of its careers page, which is also searched for jobs. */
  website: string | null
}

export interface Preferences {
  search_types: SearchType[]
  /** Searched first, but they do not restrict the search. */
  companies: Company[]
  portals: Portal[]
  job_titles: string[]
  min_salary: number
  currency: string
  accept_unlisted_salary: boolean
  locations: string[]
  work_modes: WorkMode[]
  /** Skills, tools or sectors of any profession, not only technologies. */
  preferred_technologies: string[]
  excluded_technologies: string[]
  /** Natural-language condition interpreted by the agent. */
  custom_filter: string
  experience_levels: ExperienceLevel[]
  max_age_days: number
  min_match: number
  max_results: number
  ai_provider: Provider
  auto_compare: boolean
  models: Models
  /** Interface language. */
  language: Language
  notify_on_search_finish: boolean
  apply_pacing: ApplyPacing
}

export interface Job {
  id: string
  /** Identifies it in the app: applications, tasks and CVs. */
  key: string
  type: 'job' | 'post'
  /** For posts, the way they ask to apply. */
  how_to_apply: string
  /** Name of the portal where it is published. */
  portal: string
  title: string
  company: string
  location: string
  work_mode: WorkMode | null
  min_salary: number | null
  max_salary: number | null
  posted_date: string | null
  technologies: string[]
  match: number
  match_reason: string
  missing_requirements: string[]
  url: string
}

export interface Results {
  jobs: Job[]
  /** How many are hidden because they already have an application. */
  applied: number
  discarded: string[]
  error: string | null
}

export type SearchStatus = 'pending' | 'searching' | 'filtering' | 'completed' | 'error'

export interface Search {
  id: string
  provider: Provider
  status: SearchStatus
  created: string
  finished: string | null
  error: string | null
  total: number | null
  logs: string[]
}

export interface SearchState {
  search: Search | null
  runner_connected: boolean
}

export type ManualStatus = 'submitted' | 'interview' | 'offer' | 'rejected'
export type ApplicationStatus =
  | 'creating_cv'
  | 'awaiting_review'
  | 'queued'
  | 'applying'
  | 'needs_attention'
  | 'skipped'
  | ManualStatus

/** Reasons the agent itself reports when it stops without submitting. */
export type AgentReason =
  | 'salary'
  | 'cover_letter'
  | 'assessment'
  | 'login_required'
  | 'captcha'
  | 'unknown_question'
  | 'external_site'
  | 'email_application'
  | 'closed'
  | 'already_applied'
  | 'cv_upload'
  | 'no_confirmation'
  | 'other'
export type AttentionReason = AgentReason | 'cv_failed' | 'interrupted' | 'error' | 'legacy'

export interface Attention {
  reason: AttentionReason
  detail: string
  /** Required fields left unanswered, with the portal's own labels. */
  questions: string[]
  at: string
}

export interface Submission {
  by: 'agent' | 'person'
  at: string
  /** Pacing key at submission time. */
  portal: string
  /** Confirmation quoted from the portal; empty when marked by the person. */
  evidence: string
  url: string
}

export interface Application {
  /** The job's `key`. */
  id: string
  job: Job
  /** Null while it is being created. */
  cv: { id: string; name: string } | null
  status: ApplicationStatus
  updated: string
  history: { status: ApplicationStatus; date: string }[]
  batch_id: string | null
  attention: Attention | null
  submission: Submission | null
  summary: string
  logs: string[]
}

/** Minutes between applications on a portal, and how many may be sent each day. */
export interface Pacing {
  min_minutes: number
  max_minutes: number
  /** Null: no daily limit. */
  daily_cap: number | null
}
export interface ApplyPacing {
  /** Key: domain of a portal in the person's list. */
  portals: Record<string, Pacing>
  /** Any portal without an entry, and company websites. */
  other: Pacing
}
export { OTHER_PORTALS, LINKEDIN_DOMAIN, LINKEDIN_PACING, OTHER_PACING, jobHost, pacingKey, pacingFor } from './pacing'

export type BatchMode = 'uninterrupted' | 'review'
export type BatchStatus = 'running' | 'paused' | 'completed' | 'stopped'
export type PauseReason = 'person' | 'needs_attention' | 'daily_limit'
export type BatchCv = { kind: 'existing'; cv_id: string } | { kind: 'generated' }
export interface MatchChange {
  before: number
  after: number
}
export interface BatchProgress {
  total: number
  submitted: number
  skipped: number
  needs_attention: number
  /** creating_cv + awaiting_review + queued */
  queued: number
  applying: number
}
export interface Batch {
  id: string
  mode: BatchMode
  cv: BatchCv | null
  job_ids: string[]
  status: BatchStatus
  pause_reason: PauseReason | null
  paused_portal: string | null
  resume_on: string | null
  improvement: MatchChange | null
  created: string
  updated: string
  finished: string | null
  progress: BatchProgress
  next_job_id: string | null
  waiting_until: string | null
}
export type ReviewDecision = { action: 'continue'; cv_id: string } | { action: 'create_cv' }
export type Resolution = { action: 'mark_sent' } | { action: 'retry'; cv_id?: string }
export interface NewBatch {
  job_ids: string[]
  mode: BatchMode
  /** Required when the mode is 'uninterrupted'. */
  cv?: BatchCv
  /** Review mode: the decision already taken for the first job. */
  first?: ReviewDecision
  improvement?: MatchChange | null
}
export interface ApplyState {
  applications: Application[]
  batches: Batch[]
}
/** Jobs and match of a finished improvement that was started to apply. */
export interface BatchDraft {
  job_ids: string[]
  before: number
  after: number
}

export const MAX_BATCH_JOBS = 50
export const isBatchActive = (b: Batch) => b.status === 'running' || b.status === 'paused'

export interface Cv {
  id: string
  name: string
  primary: boolean
  created: string
  generated: boolean
  /** Key of the job it was generated for. */
  job_id: string | null
  warnings: string[]
}

/** Reference CV whose format the AI imitates. */
export interface Template {
  name: string
  created: string
}

export interface Analysis {
  full_posting: boolean
  summary: string
  /** From highest to lowest match. */
  cvs: { cv_id: string; name: string; match: number; reason: string }[]
  profile_match: number | null
  requirements: {
    requirement: string
    mandatory: boolean
    status: 'met' | 'in_profile' | 'partial' | 'missing'
    detail: string
    impact: 'high' | 'medium' | 'low'
    improvement: string
  }[]
}

export interface Review {
  summary: string
  coverage: number | null
  omissions: { experience: string; suggestion: string }[]
  improvements: { problem: string; fix: string }[]
  discrepancies: string[]
}

interface TaskBase<Kind, Result> {
  id: string
  type: Kind
  job_id: string | null
  cv_id: string | null
  provider: Provider
  status: 'pending' | 'running' | 'completed' | 'error'
  created: string
  error: string | null
  logs: string[]
  /** The previous one is kept while the task is repeated. */
  result: Result | null
}

export interface Question {
  question: string
  hint: string
}

export interface Answer {
  question: string
  /** Empty if the user chose not to answer. */
  answer: string
}

/** With no questions, the draft is complete. */
export interface InterviewRound {
  profile: string
  questions: Question[]
}

export interface RecommendedPortal extends Portal {
  country: string
  specialized: boolean
  reason: string
  /** Whether the AI could read its jobs without signing in. */
  access: 'open' | 'limited' | 'unchecked'
}

export interface PortalScan {
  summary: string
  portals: RecommendedPortal[]
  /** What was searched for when they were recommended. */
  search_criteria: Pick<Preferences, 'job_titles' | 'locations'>
}

export interface RecommendedCompany extends Company {
  sector: string
  country: string
  reason: string
  /** Whether the AI saw a recent opening for those job titles. */
  confirmed_openings: boolean
}

export interface CompanyScan extends Pick<PortalScan, 'summary' | 'search_criteria'> {
  companies: RecommendedCompany[]
}

export interface Evaluation {
  job: Job
  /** Null if it is unknown whether it accepts applications. */
  active: boolean | null
}

export type CompaniesTask = TaskBase<'companies', CompanyScan>
export type EvaluationTask = TaskBase<'evaluation', Evaluation> & { job: { url: string } }
export type PortalsTask = TaskBase<'portals', PortalScan>
/** Profile written from a CV, pending review. */
export type ProfileTask = TaskBase<'profile', { profile: string; warnings: string[] }>
/** Match of a job before and after completing the profile. */
export interface ImprovedJob {
  job_id: string
  initial_match: number
  match: number
  reason: string
  gaps: { requirement: string; reason: string }[]
}

/** Profile completed for one or several jobs. With no questions, it cannot be improved further. */
export type ImprovementTask = TaskBase<'improvement', InterviewRound & { changes: string[]; jobs: ImprovedJob[] }> & {
  jobs: { job_id: string; job: Job }[]
  answers: Answer[]
  /** Started to apply: finishing saves the profile and goes on to the batch dialog. */
  apply: boolean
}
export type InterviewTask = TaskBase<'interview', InterviewRound>

/** What is installed on the computer. */
export interface Diagnostics {
  os: 'linux' | 'windows' | 'macos'
  /** `version` is null if the agent is not installed. */
  agents: Record<Agent, { version: string | null; logged_in: boolean; problem: string | null }>
}
export type DiagnosticsTask = TaskBase<'diagnostics', Diagnostics>
/** Saved external AI. The key is never returned. */
export interface ExternalAi {
  base_url: string
  model: string
  has_api_key: boolean
}
export type ConnectionTask = TaskBase<'connection', { model: string; tools: boolean }>
export type ChromeTask = TaskBase<'chrome', { name: string }>
export type AnalysisTask = TaskBase<'analysis', Analysis>
export type ReviewTask = TaskBase<'review', Review>
export type CvTask = TaskBase<'cv', { cv_id: string }>
export type Task =
  | AnalysisTask
  | ReviewTask
  | CvTask
  | InterviewTask
  | ProfileTask
  | ImprovementTask
  | PortalsTask
  | CompaniesTask
  | EvaluationTask
  | DiagnosticsTask
  | ChromeTask
  | ConnectionTask
export type NewTask =
  | { type: 'analysis'; job_id: string }
  | { type: 'review' | 'profile'; cv_id: string }
  | { type: 'cv'; job_id?: string }
  | { type: 'portals' | 'companies' | 'diagnostics' | 'chrome' | 'connection' }
  | { type: 'evaluation'; url: string; text: string }
  | { type: 'interview' | 'improvement'; answers: Answer[] }

export const isTaskActive = (t: Task | undefined) =>
  t?.status === 'pending' || t?.status === 'running'

/** Below this percentage, analysing which experience is missing is offered. */
export const LOW_MATCH = 80

/**
 * Label maps whose values are translated on access, so they follow the active language.
 * Components re-render on language change (see `useI18n`), which re-reads them.
 */
const labels = <K extends string>(prefix: string, keys: readonly K[]): Record<K, string> =>
  Object.defineProperties(
    {} as Record<K, string>,
    Object.fromEntries(
      keys.map((key) => [key, { enumerable: true, get: () => t(`${prefix}.${key}` as TranslationKey) }]),
    ),
  )

export const APPLICATION_STATUSES = labels<ApplicationStatus>('applicationStatus', [
  'creating_cv',
  'awaiting_review',
  'queued',
  'applying',
  'needs_attention',
  'skipped',
  'submitted',
  'interview',
  'offer',
  'rejected',
])

export const ATTENTION_REASONS = labels<AttentionReason>('attentionReason', [
  'salary',
  'cover_letter',
  'assessment',
  'login_required',
  'captcha',
  'unknown_question',
  'external_site',
  'email_application',
  'closed',
  'already_applied',
  'cv_upload',
  'no_confirmation',
  'other',
  'cv_failed',
  'interrupted',
  'error',
  'legacy',
])

/** Claude still has work to do on it, with no input needed from the user. */
export const isInPreparation = (p: Application) => ['creating_cv', 'queued', 'applying'].includes(p.status)

/** Jobs a match improvement accepts. Matches the backend limit. */
export const MAX_IMPROVEMENT_JOBS = 50

/** Best known match: the analysis against the profile, else the search match. */
export const currentMatch = (job: Job, tasks: Task[]) => {
  const analysis = tasks.find((task) => task.type === 'analysis' && task.job_id === job.key && task.status === 'completed')
  const profileMatch = analysis?.type === 'analysis' ? analysis.result?.profile_match : null
  return profileMatch ?? job.match
}

/** CV used to apply when none is chosen: the one created for the job or the default one. */
export const suggestedCv = (job: Job, cvs: Cv[]) =>
  cvs.find((c) => c.job_id === job.key) ?? cvs.find((c) => c.primary)

/** Whether the recommendations were made for other job titles or locations. */
export const isScanOutdated = (
  { search_criteria }: Pick<PortalScan, 'search_criteria'>,
  { job_titles, locations }: Preferences,
) => JSON.stringify([search_criteria.job_titles, search_criteria.locations]) !== JSON.stringify([job_titles, locations])

export const PROVIDERS = labels<Provider>('provider', ['claude', 'codex', 'api'])

export const MODEL_USES = labels<ModelUse>('modelUse', ['search', 'analysis', 'cv', 'apply'])

/** Models offered; any other can be typed by hand. */
export const MODELS: Record<Provider, Record<string, string>> = {
  claude: labels('model', ['claude-fable-5-2', 'claude-opus-5-5', 'claude-sonnet-5-5', 'claude-haiku-5-5']),
  codex: labels('model', ['gpt-6.3-astra', 'gpt-6.2-sol', 'gpt-6-luna']),
  api: {},
}

/** Match the backend defaults (`models.py`). */
export const RECOMMENDED_MODELS: Models = {
  claude: {
    search: 'claude-sonnet-5-5',
    analysis: 'claude-opus-5-5',
    cv: 'claude-opus-5-5',
    apply: 'claude-opus-5-5',
  },
  codex: { search: 'gpt-6.2-sol', analysis: 'gpt-6.3-astra', cv: 'gpt-6.3-astra' },
  api: { search: '', analysis: '', cv: '' },
}

export const SEARCH_TYPES = labels<SearchType>('searchType', ['jobs', 'posts'])

export const WORK_MODES = labels<WorkMode>('workMode', ['remote', 'hybrid', 'onsite'])

export const EXPERIENCE_LEVELS = labels<ExperienceLevel>('experienceLevel', [
  'internship',
  'junior',
  'mid-level',
  'senior',
  'lead',
])

export const isSearchActive = (b: Search | null | undefined) =>
  b != null && ['pending', 'searching', 'filtering'].includes(b.status)

/** Something the person should know, raised by the backend (a search finished, an application needs them...). */
export interface AppAlert {
  id: string
  kind: string
  values: Record<string, string | number>
  created: string
  seen: boolean
  /** Text in the interface language, used when the catalog has no key for the kind. */
  text: string
}
