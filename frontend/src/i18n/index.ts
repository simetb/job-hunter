import { useMemo, useSyncExternalStore } from 'react'
import {
  DEFAULT_LANG,
  STORAGE_KEY,
  formatCurrency,
  formatDate,
  formatDateTime,
  formatNumber,
  isLang,
  translate,
  translatePlural,
  translateServerMessage,
  type Lang,
  type PluralKey,
  type TranslationKey,
  type Vars,
} from './core'

export { LANGUAGES, type Lang, type PluralKey, type TranslationKey, type Vars } from './core'

// The language lives in a tiny external store so that plain functions (API errors, formatters) and React
// components always agree. localStorage mirrors it for an instant first paint; the backend keeps the real value.
function readStored(): Lang {
  try {
    const stored = localStorage.getItem(STORAGE_KEY)
    if (isLang(stored)) return stored
  } catch {
    // Storage may be blocked; the default is fine.
  }
  return DEFAULT_LANG
}

let current: Lang = readStored()
const listeners = new Set<() => void>()

const applyToDocument = () => {
  document.documentElement.lang = current
}
applyToDocument()

/** The active language, for code that runs outside React. */
export const getLang = () => current

/**
 * Switches the interface language: updates the store, `<html lang>` and localStorage.
 * It does not touch the backend; `LanguageSelector` and `adoptServerLanguage` decide that.
 */
export function setLang(lang: Lang) {
  if (lang === current) return
  current = lang
  try {
    localStorage.setItem(STORAGE_KEY, lang)
  } catch {
    // Not persisted locally; the backend preference still applies.
  }
  applyToDocument()
  listeners.forEach((listener) => listener())
}

/** Applies the language stored in the backend preferences once they are loaded. Unknown values are ignored. */
export const adoptServerLanguage = (lang: unknown) => {
  if (isLang(lang)) setLang(lang)
}

const subscribe = (listener: () => void) => {
  listeners.add(listener)
  return () => void listeners.delete(listener)
}

/** Plain translation with the active language, for code outside components. Prefer `useI18n` in components. */
export const t = (key: TranslationKey, vars?: Vars) => translate(current, key, vars)

/** Translates a message the backend or the runner wrote in English. */
export const translateServer = (message: string) => translateServerMessage(message, current)

/**
 * Hook for components. Re-renders when the language changes.
 * `t('key', { name })` replaces `{name}`; `tPlural('key', n)` uses `key.one` / `key.other`.
 */
export function useI18n() {
  const lang = useSyncExternalStore(subscribe, getLang, () => DEFAULT_LANG)
  return useMemo(
    () => ({
      lang,
      setLang,
      t: (key: TranslationKey, vars?: Vars) => translate(lang, key, vars),
      tPlural: (key: PluralKey, count: number, vars?: Vars) => translatePlural(lang, key, count, vars),
      translateServerMessage: (message: string) => translateServerMessage(message, lang),
      formatNumber: (n: number, options?: Intl.NumberFormatOptions) => formatNumber(lang, n, options),
      formatCurrency: (n: number, currency: string) => formatCurrency(lang, n, currency),
      formatDate: (date: Date | string | number, options?: Intl.DateTimeFormatOptions) => formatDate(lang, date, options),
      formatDateTime: (date: Date | string | number, options?: Intl.DateTimeFormatOptions) =>
        formatDateTime(lang, date, options),
    }),
    [lang],
  )
}

/** Standalone formatters that follow the active language, for helpers that are not components. */
export const format = {
  number: (n: number, options?: Intl.NumberFormatOptions) => formatNumber(current, n, options),
  currency: (n: number, currency: string) => formatCurrency(current, n, currency),
  date: (date: Date | string | number, options?: Intl.DateTimeFormatOptions) => formatDate(current, date, options),
  dateTime: (date: Date | string | number, options?: Intl.DateTimeFormatOptions) =>
    formatDateTime(current, date, options),
}

