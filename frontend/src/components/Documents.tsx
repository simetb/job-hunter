import { useState, type ChangeEvent } from 'react'
import { TEMPLATE_URL, cvUrl } from '../api'
import { isTaskActive, type Cv, type NewTask, type Template, type Task } from '../types'
import { ProfileDraft } from './ProfileDraft'
import { Interview } from './Interview'
import { useI18n } from '../i18n'
import { TaskStatus } from './TaskStatus'
import { CvReview } from './CvReview'

interface Props {
  cvs: Cv[]
  tasks: Task[]
  profile: string
  template: Template | null
  onTemplate: (file: File) => void
  onRemoveTemplate: () => void
  onProfile: (text: string) => Promise<boolean>
  /** Adds the CV and writes the profile from it. */
  onProfileFromCv: (file: File) => Promise<boolean>
  onSaveDraft: () => void
  onDiscardDraft: () => void
  onUpload: (file: File) => Promise<boolean>
  onPrimary: (id: string) => void
  onRemove: (id: string) => void
  onTask: (task: NewTask) => Promise<boolean>
  onSaveInterview: () => void
  onDiscardInterview: () => void
}

function FilePicker({ text, accept, multiple, disabled, onFiles }: {
  text: string
  accept: string
  disabled?: boolean
  multiple?: boolean
  onFiles: (files: File[]) => void
}) {
  const choose = (e: ChangeEvent<HTMLInputElement>) => {
    const files = [...(e.target.files ?? [])]
    e.target.value = ''
    if (files.length) onFiles(files)
  }
  return (
    <label className="button has-disabled:cursor-default has-disabled:opacity-50 has-focus-visible:outline-accent cursor-pointer has-focus-visible:outline-2 has-focus-visible:outline-offset-2">
      {text}
      <input type="file" accept={accept} multiple={multiple} disabled={disabled} className="sr-only" onChange={choose} />
    </label>
  )
}

type ProfileProps = Pick<Props, 'profile' | 'onProfile' | 'onProfileFromCv'> & {
  hasCv: boolean
  onInterview: () => void
}

function ProfileEditor({ profile, hasCv, onProfile, onProfileFromCv, onInterview }: ProfileProps) {
  const { t } = useI18n()
  const [text, setText] = useState(profile)
  const [saving, setSaving] = useState(false)
  const [uploading, setUploading] = useState(false)
  const changed = text !== profile

  return (
    <div className="space-y-3">
      <p className="text-muted max-w-prose text-sm leading-relaxed">
        {t('documents.profile.intro')}
      </p>
      <div className="bg-panel border-line flex max-w-prose flex-wrap items-center justify-between gap-x-6 gap-y-3 rounded-lg border p-4 text-sm">
        <p className="min-w-60 flex-1 leading-relaxed">
          {profile
            ? t('documents.profile.completeHint')
            : t(hasCv ? 'documents.profile.createHintWithCv' : 'documents.profile.createHint')}
        </p>
        <div className="flex flex-wrap gap-2">
          <FilePicker
            text={t(profile ? 'documents.profile.completeFromPdf' : 'documents.profile.createFromPdf')}
            accept="application/pdf"
            disabled={changed || uploading}
            onFiles={async ([file]) => {
              setUploading(true)
              await onProfileFromCv(file)
              setUploading(false)
            }}
          />
          <button disabled={changed} onClick={onInterview} className="button">
            {t(profile ? 'documents.profile.completeWithQuestions' : 'documents.profile.createWithQuestions')}
          </button>
        </div>
        {changed && <p className="text-muted w-full">{t('documents.profile.saveFirst')}</p>}
      </div>
      <textarea
        aria-labelledby="heading-profile"
        value={text}
        onChange={(e) => setText(e.target.value)}
        rows={12}
        maxLength={200_000}
        spellCheck={false}
        placeholder={t('documents.profile.placeholder')}
        className="field font-mono !text-xs leading-relaxed"
      />
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <button
          disabled={!changed || saving}
          onClick={async () => {
            setSaving(true)
            await onProfile(text)
            setSaving(false)
          }}
          className="button button-accent"
        >
          {t('documents.profile.save')}
        </button>
        <FilePicker
          text={t('documents.profile.uploadMd')}
          accept=".md,.markdown,.txt,text/markdown,text/plain"
          onFiles={async ([file]) => setText(await file.text())}
        />
        <span role="status" className="text-muted">
          {changed ? t('documents.profile.unsaved') : profile ? t('documents.profile.saved') : ''}
        </span>
      </div>
    </div>
  )
}

export function Documents({
  cvs,
  tasks,
  profile,
  template,
  onTemplate,
  onRemoveTemplate,
  onProfile,
  onProfileFromCv,
  onSaveDraft,
  onDiscardDraft,
  onUpload,
  onPrimary,
  onRemove,
  onTask,
  onSaveInterview,
  onDiscardInterview,
}: Props) {
  const { t, formatDate, translateServerMessage } = useI18n()
  // With no CV or profile, the interview starts in the browser with fixed questions.
  const [starting, setStarting] = useState(false)
  const interview = tasks.find((task) => task.type === 'interview')
  const draft = tasks.find((task) => task.type === 'profile')
  const general = tasks.find((task) => task.type === 'cv' && task.job_id === null)

  const upload = async (files: File[]) => {
    for (const file of files) await onUpload(file)
  }

  return (
    <div className="space-y-10">
      <section aria-labelledby="heading-profile" className="space-y-3">
        <h2 id="heading-profile" className="font-semibold">
          {t('documents.profile.heading')}
        </h2>
        {interview || starting ? (
          <Interview
            task={interview}
            hasProfile={!!profile}
            onAnswer={async (answers) => {
              const submitted = await onTask({ type: 'interview', answers })
              if (submitted) setStarting(false)
              return submitted
            }}
            onSave={onSaveInterview}
            onDiscard={interview ? onDiscardInterview : () => setStarting(false)}
          />
        ) : draft ? (
          <ProfileDraft
            task={draft}
            hasProfile={!!profile}
            onRetry={() => draft.cv_id && onTask({ type: 'profile', cv_id: draft.cv_id })}
            onSave={onSaveDraft}
            onDiscard={onDiscardDraft}
          />
        ) : (
          <ProfileEditor
            profile={profile}
            hasCv={cvs.length > 0}
            onProfile={onProfile}
            onProfileFromCv={onProfileFromCv}
            onInterview={() =>
              profile || cvs.length ? onTask({ type: 'interview', answers: [] }) : setStarting(true)
            }
          />
        )}
      </section>

      <section aria-labelledby="heading-template" className="space-y-3">
        <h2 id="heading-template" className="font-semibold">
          {t('documents.template.heading')}
        </h2>
        <p className="text-muted max-w-prose text-sm leading-relaxed">
          {t('documents.template.intro')}
        </p>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          {template && <p className="mr-2 min-w-0 font-medium break-words">{template.name}</p>}
          <FilePicker
            text={t(template ? 'documents.template.change' : 'documents.template.upload')}
            accept="application/pdf"
            onFiles={([file]) => onTemplate(file)}
          />
          {template && (
            <>
              <a href={TEMPLATE_URL} target="_blank" rel="noopener" className="button">
                {t('documents.template.view')}
              </a>
              <button
                onClick={onRemoveTemplate}
                className="text-muted hover:text-danger px-2 underline underline-offset-4"
              >
                {t('documents.template.remove')}
              </button>
            </>
          )}
        </div>
      </section>

      <section aria-labelledby="heading-cvs" className="space-y-3">
        <h2 id="heading-cvs" className="font-semibold">
          {t('documents.cvs.heading')}
        </h2>
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <FilePicker text={t('documents.cvs.upload')} accept="application/pdf" multiple onFiles={upload} />
          <button
            disabled={!profile || isTaskActive(general)}
            onClick={() => onTask({ type: 'cv' })}
            className="button"
          >
            {t('documents.cvs.createGeneral')}
          </button>
          {!profile ? (
            <span className="text-muted">{t('documents.cvs.needsProfile')}</span>
          ) : (
            template && (
              <span className="text-muted">{t('documents.cvs.withTemplate', { name: template.name })}</span>
            )
          )}
        </div>
        {general && <TaskStatus task={general} text={t('documents.cvs.creating')} />}
        <p className="text-muted max-w-prose text-sm leading-relaxed">
          {t('documents.cvs.defaultNote')}
        </p>

        {cvs.length > 0 ? (
          <ul className="divide-line border-line divide-y border-t">
            {cvs.map((cv) => {
              const review = tasks.find((task) => task.type === 'review' && task.cv_id === cv.id)
              return (
                <li key={cv.id} className="space-y-3 py-5">
                  <div>
                    <h3 className="font-medium break-words">{cv.name}</h3>
                    <p className="text-muted text-sm">
                      {cv.primary && <span className="text-accent mr-3">{t('documents.cvs.default')}</span>}
                      {t(cv.generated ? 'documents.cvs.createdByAi' : 'documents.cvs.uploaded', {
                        date: formatDate(cv.created, { day: 'numeric', month: 'long' }),
                      })}
                    </p>
                  </div>
                  {cv.warnings.length > 0 && (
                    <div className="max-w-prose text-sm leading-relaxed">
                      <p className="font-medium">{t('documents.cvs.warnings')}</p>
                      <ul className="text-muted list-disc pl-5">
                        {cv.warnings.map((a) => (
                          <li key={a}>{translateServerMessage(a)}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  <div className="flex flex-wrap items-center gap-2 text-sm">
                    <a href={cvUrl(cv.id)} target="_blank" rel="noopener" className="button">
                      {t('documents.cvs.viewPdf')}
                    </a>
                    <button
                      disabled={isTaskActive(review)}
                      onClick={() => onTask({ type: 'review', cv_id: cv.id })}
                      className="button"
                    >
                      {t(review?.result ? 'documents.cvs.reviewAgain' : 'documents.cvs.review')}
                    </button>
                    {!cv.generated && !draft && !interview && (
                      <button
                        onClick={async () => {
                          if (await onTask({ type: 'profile', cv_id: cv.id })) {
                            document.getElementById('heading-profile')?.scrollIntoView({ behavior: 'smooth' })
                          }
                        }}
                        className="button"
                      >
                        {t(profile ? 'documents.cvs.completeProfile' : 'documents.cvs.createProfile')}
                      </button>
                    )}
                    {!cv.primary && (
                      <button onClick={() => onPrimary(cv.id)} className="button">
                        {t('documents.cvs.makeDefault')}
                      </button>
                    )}
                    <button
                      onClick={() => onRemove(cv.id)}
                      aria-label={t('documents.cvs.removeLabel', { name: cv.name })}
                      className="text-muted hover:text-danger px-2 underline underline-offset-4"
                    >
                      {t('documents.cvs.remove')}
                    </button>
                  </div>
                  {review && <TaskStatus task={review} text={t('documents.cvs.reviewing')} />}
                  {review?.type === 'review' && review.result && (
                    <CvReview review={review.result} />
                  )}
                </li>
              )
            })}
          </ul>
        ) : (
          <p className="text-muted text-sm">{t('documents.cvs.empty')}</p>
        )}
      </section>
    </div>
  )
}
