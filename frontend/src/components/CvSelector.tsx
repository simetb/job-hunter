import { useI18n } from '../i18n'
import type { Cv } from '../types'

interface Props {
  cvs: Cv[]
  value: string
  onChange: (id: string) => void
}

export function CvSelector({ cvs, value, onChange }: Props) {
  const { t } = useI18n()
  return (
    <label className="flex min-w-0 items-center gap-2 text-sm">
      {t('cvSelector.label')}
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="field !w-auto max-w-64 min-w-0 !py-1.5"
      >
        {cvs.map((cv) => (
          <option key={cv.id} value={cv.id}>
            {cv.generated ? t('cvSelector.generated', { name: cv.name }) : cv.name}
          </option>
        ))}
      </select>
    </label>
  )
}
