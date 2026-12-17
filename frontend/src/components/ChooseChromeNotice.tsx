import { useI18n } from '../i18n'

/** Shown while Claude waits for one of the connected Chrome browsers to be chosen. */
export function ChooseChromeNotice({ logs }: { logs: string[] }) {
  const { t } = useI18n()
  if (!logs.at(-1)?.startsWith('[choose]')) return null
  return (
    <p role="alert" className="border-accent max-w-prose rounded-lg border p-4 text-sm leading-relaxed">
      {t('chooseChrome.notice')}
    </p>
  )
}
