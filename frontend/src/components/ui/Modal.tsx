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

  // Create the plugin instance once and report every dismissal to the parent.
  useEffect(() => {
    const element = elementRef.current!
    const instance = new TablerModal(element)
    const handleHidden = () => onCloseRef.current()

    instanceRef.current = instance
    element.addEventListener('hidden.bs.modal', handleHidden)

    return () => {
      element.removeEventListener('hidden.bs.modal', handleHidden)
      instance.dispose()
      instanceRef.current = null
    }
  }, [])

  useEffect(() => {
    if (isOpen) {
      void instanceRef.current?.show()
    } else {
      void instanceRef.current?.hide()
    }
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
