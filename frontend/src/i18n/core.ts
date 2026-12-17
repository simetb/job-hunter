import { en } from './locales/en'
import { es } from './locales/es'
import { serverEs } from './locales/es/server'

export type Lang = 'en' | 'es'
export const LANGUAGES: readonly Lang[] = ['en', 'es']
export const DEFAULT_LANG: Lang = 'en'
export const STORAGE_KEY = 'job-hunter:language'

/** Every translatable UI key. English is the source of truth. */
export type TranslationKey = keyof typeof en
type PluralBase<K> = K extends `${infer B}.one` ? B : never
/** Keys that have `.one` and `.other` variants, for `tPlural`. */
export type PluralKey = PluralBase<TranslationKey>
export type Vars = Record<string, string | number>

const catalogs: Record<Lang, Partial<Record<TranslationKey, string>>> = { en, es }

/** Replaces `{name}` placeholders. A placeholder without a value is left as is. */
export function interpolate(text: string, vars?: Vars) {
  if (!vars) return text
  return text.replace(/\{(\w+)\}/g, (match, name) => (name in vars ? String(vars[name]) : match))
}

export function translate(lang: Lang, key: TranslationKey, vars?: Vars) {
  return interpolate(catalogs[lang][key] ?? en[key] ?? key, vars)
}

/** Picks `key.one` when count is 1 and `key.other` otherwise; `{count}` is always available. */
export function translatePlural(lang: Lang, key: PluralKey, count: number, vars?: Vars) {
  const variant = `${key}.${count === 1 ? 'one' : 'other'}` as TranslationKey
  return translate(lang, variant, { ...vars, count })
}

const escapeRegex = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

type Template = { pattern: RegExp; names: string[]; target: string }
let templates: Template[] | null = null

function serverTemplates() {
  templates ??= Object.entries(serverEs)
    .filter(([source]) => /\{\w+\}/.test(source))
    .map(([source, target]) => {
      const names: string[] = []
      const pattern = source
        .split(/\{(\w+)\}/)
        .map((part, i) => {
          if (i % 2 === 0) return escapeRegex(part)
          names.push(part)
          return '([\\s\\S]+?)'
        })
        .join('')
      return { pattern: new RegExp(`^${pattern}$`), names, target }
    })
  return templates
}

/**
 * Translates a message written in English by the backend or the runner. Exact match first, then
 * templates with `{placeholders}`. Unknown messages are returned unchanged, so nothing is ever lost.
 */
export function translateServerMessage(message: string, lang: Lang) {
  if (lang === 'en') return message
  if (Object.hasOwn(serverEs, message)) return serverEs[message]
  for (const { pattern, names, target } of serverTemplates()) {
    const found = message.match(pattern)
    if (found) return interpolate(target, Object.fromEntries(names.map((name, i) => [name, found[i + 1]])))
  }
  return message
}

const LOCALES: Record<Lang, string> = { en: 'en-GB', es: 'es-ES' }

export const formatNumber = (lang: Lang, n: number, options?: Intl.NumberFormatOptions) =>
  n.toLocaleString(LOCALES[lang], options)

export const formatCurrency = (lang: Lang, n: number, currency: string) =>
  formatNumber(lang, n, { style: 'currency', currency, maximumFractionDigits: 0 })

export const formatDate = (lang: Lang, date: Date | string | number, options?: Intl.DateTimeFormatOptions) =>
  new Date(date).toLocaleDateString(LOCALES[lang], options)

export const formatDateTime = (lang: Lang, date: Date | string | number, options?: Intl.DateTimeFormatOptions) =>
  new Date(date).toLocaleString(LOCALES[lang], options)

export const isLang = (value: unknown): value is Lang => LANGUAGES.includes(value as Lang)
