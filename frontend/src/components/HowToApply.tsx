import { useI18n } from '../i18n'

const LINK = /(https:\/\/[^\s<>«»"()]*[^\s<>«»"().,;:]|[\w.+-]+@[\w-]+(?:\.[\w-]+)+)/

/** How to apply given by a post, with emails and websites linked. */
export function HowToApply({ text }: { text: string }) {
  const { t } = useI18n()
  return (
    <p className="max-w-prose text-sm leading-relaxed break-words">
      <span className="font-medium">{t('howToApply.label')}</span>
      {/* When splitting by a capture group, the links end up at the odd positions. */}
      {text
        ? text.split(LINK).map((part, i) =>
            i % 2 ? (
              <a
                key={i}
                href={part.startsWith('https://') ? part : `mailto:${part}`}
                target={part.startsWith('https://') ? '_blank' : undefined}
                rel="noopener noreferrer"
                className="text-accent underline underline-offset-4"
              >
                {part}
              </a>
            ) : (
              part
            ),
          )
        : t('howToApply.unspecified')}
    </p>
  )
}
