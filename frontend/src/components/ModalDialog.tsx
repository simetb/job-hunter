import { useEffect, useRef, type ReactNode } from 'react'

interface Props {
  /** `id` of the heading that names the dialog. */
  labelledBy: string
  onClose: () => void
  /** Tailwind max-width class. */
  width?: string
  children: ReactNode
}

/** Modal built on the native `<dialog>`: focus trap, Escape and backdrop come from the browser. */
export function ModalDialog({ labelledBy, onClose, width = 'max-w-lg', children }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => dialog.current?.showModal(), [])
  return (
    <dialog
      ref={dialog}
      aria-labelledby={labelledBy}
      onClose={onClose}
      className={`bg-panel text-foreground border-line m-auto max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] ${width} overflow-y-auto rounded-lg border p-5 text-sm backdrop:bg-black/60 sm:p-6`}
    >
      {children}
    </dialog>
  )
}
