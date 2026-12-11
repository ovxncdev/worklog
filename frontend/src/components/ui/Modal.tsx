import { Modal as TablerModal } from '@tabler/core'
import { useEffect, useId, useRef } from 'react'
import type { ReactNode } from 'react'
import { createPortal } from 'react-dom'

interface ModalProps {
  isOpen: boolean
  /** Called once the modal has finished hiding, however it was dismissed. */
  onClose: () => void
  title: string
  size?: 'sm' | 'lg'
  /** Usually a `.modal-body` followed by a `.modal-footer`. */
  children: ReactNode
}

/**
 * React wrapper around Tabler's native modal.
 *
 * Tabler's own Modal plugin does the showing and hiding, so the fade
 * animation, backdrop, focus trap, Escape key and scroll lock all behave as
 * they do in Tabler itself. This component only keeps the plugin in sync
 * with the `isOpen` prop.
 */
export function Modal({ isOpen, onClose, title, size, children }: ModalProps) {
  const elementRef = useRef<HTMLDivElement>(null)
  const instanceRef = useRef<TablerModal | null>(null)
  const onCloseRef = useRef(onClose)
  const titleId = useId()

  useEffect(() => {
    onCloseRef.current = onClose
  }, [onClose])

  // What the parent currently wants, and whether Tabler is in the middle of
  // its opening animation.
  const wantsOpenRef = useRef(isOpen)
  const isOpeningRef = useRef(false)

  // Create the plugin instance once and report every dismissal to the parent.
  useEffect(() => {
    const element = elementRef.current!
    const instance = new TablerModal(element)
    const handleShow = () => {
      isOpeningRef.current = true
    }
    const handleShown = () => {
      isOpeningRef.current = false
      // A close that was requested during the opening animation (see below).
      if (!wantsOpenRef.current) void instance.hide()
    }
    const handleHidden = () => onCloseRef.current()

    instanceRef.current = instance
    element.addEventListener('show.bs.modal', handleShow)
    element.addEventListener('shown.bs.modal', handleShown)
    element.addEventListener('hidden.bs.modal', handleHidden)

    return () => {
      element.removeEventListener('show.bs.modal', handleShow)
      element.removeEventListener('shown.bs.modal', handleShown)
      element.removeEventListener('hidden.bs.modal', handleHidden)
      instance.dispose()
      instanceRef.current = null
    }
  }, [])

  useEffect(() => {
    wantsOpenRef.current = isOpen
    if (isOpen) {
      void instanceRef.current?.show()
    } else if (!isOpeningRef.current) {
      void instanceRef.current?.hide()
    }
    // Otherwise the modal is still fading in. Tabler ignores hide() until
    // that animation ends, so a save that completed within those 0.3 s
    // used to leave the dialog open. The close is carried out by
    // handleShown as soon as the animation finishes.
  }, [isOpen])

  const dialogClassName = [
    'modal-dialog',
    'modal-dialog-centered',
    size ? `modal-${size}` : '',
  ]
    .filter(Boolean)
    .join(' ')

  // Rendered under <body> so no ancestor can clip or restack the modal.
  return createPortal(
    <div
      ref={elementRef}
      className="modal modal-blur fade"
      tabIndex={-1}
      aria-labelledby={titleId}
      aria-hidden="true"
    >
      <div className={dialogClassName}>
        <div className="modal-content">
          <div className="modal-header">
            <h5 className="modal-title" id={titleId}>
              {title}
            </h5>
            <button
              type="button"
              className="btn-close"
              data-bs-dismiss="modal"
              aria-label="Close"
            />
          </div>
          {children}
        </div>
      </div>
    </div>,
    document.body,
  )
}
