import { useEffect, useRef, type MouseEvent, type ReactNode, type RefObject } from 'react'

const CLOSED_BY = 'closedBy' in HTMLDialogElement.prototype

/** Ventana nativa: el navegador atrapa el foco, cierra con Esc, clic fuera o el
 *  gesto «atrás», y devuelve el foco a donde estaba. `onClose` llega cuando
 *  termina la animación de salida. */
export function Modal({ labelledBy, onClose, className = '', children, ref }: {
  labelledBy: string
  onClose: () => void
  className?: string
  children: ReactNode
  ref?: RefObject<HTMLDialogElement | null>
}) {
  const own = useRef<HTMLDialogElement>(null)
  const dialog = ref ?? own

  useEffect(() => {
    const d = dialog.current
    if (d && !d.open) d.showModal()
  }, [dialog])

  const closed = async () => {
    await Promise.allSettled(dialog.current?.getAnimations().map((a) => a.finished) ?? [])
    onClose()
  }

  // Safari aún no conoce `closedby`: el clic en el fondo se detecta a mano.
  const backdropClick = (e: MouseEvent<HTMLDialogElement>) => {
    if (CLOSED_BY || e.target !== e.currentTarget) return
    const b = e.currentTarget.getBoundingClientRect()
    if (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom) e.currentTarget.close()
  }

  return (
    <dialog
      ref={dialog}
      {...{ closedby: 'any' }}
      aria-labelledby={labelledBy}
      onClose={closed}
      onClick={backdropClick}
      className={`modal border border-ink-600 bg-ink-900 p-0 text-fg ${className}`}
    >
      {children}
    </dialog>
  )
}
