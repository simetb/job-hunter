import type { ApplyPacing, Job, Pacing, Preferences } from './types'

export const OTHER_PORTALS = 'other'
export const LINKEDIN_DOMAIN = 'linkedin.com'
export const LINKEDIN_PACING: Pacing = { min_minutes: 3, max_minutes: 6, daily_cap: 25 }
export const OTHER_PACING: Pacing = { min_minutes: 1, max_minutes: 2, daily_cap: null }

const hostMatches = (host: string, domain: string) => host === domain || host.endsWith(`.${domain}`)
export const jobHost = (job: Job) => {
  try {
    return new URL(job.url).hostname
  } catch {
    return ''
  }
}
/** Mirrors `models.pacing_key`: the domain of the person's portal containing the job, else LinkedIn, else 'other'. */
export const pacingKey = (job: Job, prefs: Pick<Preferences, 'portals'>): string => {
  const host = jobHost(job)
  const portal = prefs.portals.find((p) => hostMatches(host, p.domain))
  if (portal) return portal.domain
  return hostMatches(host, LINKEDIN_DOMAIN) ? LINKEDIN_DOMAIN : OTHER_PORTALS
}
export const pacingFor = (key: string, p: ApplyPacing): Pacing =>
  p.portals[key] ?? (key === LINKEDIN_DOMAIN ? LINKEDIN_PACING : p.other)


/** Mirrors the backend validation: 1..240 minutes, maximum not below minimum, limit 1..500 or none. */
export const isPacingValid = ({ min_minutes: min, max_minutes: max, daily_cap: cap }: Pacing) =>
  Number.isInteger(min) &&
  Number.isInteger(max) &&
  min >= 1 &&
  min <= 240 &&
  max >= 1 &&
  max <= 240 &&
  max >= min &&
  (cap === null || (Number.isInteger(cap) && cap >= 1 && cap <= 500))

export const arePacingsValid = (pacing: ApplyPacing, keys: string[]) =>
  keys.every((key) => isPacingValid(pacingFor(key, pacing)))

/** Sets the pacing of one key, keeping the rest. */
export function withPacing(pacing: ApplyPacing, key: string, value: Pacing): ApplyPacing {
  if (key === OTHER_PORTALS) return { ...pacing, other: value }
  return { ...pacing, portals: { ...pacing.portals, [key]: value } }
}

