import { render, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { Modal } from './Modal'

/**
 * jsdom reports no CSS transitions, so Tabler's modal would open and close
 * instantly and the timing bug below could not occur. Report the real
 * 0.3 s fade instead, as a browser does.
 */
function withFadeTransition() {
  const original = window.getComputedStyle.bind(window)
  vi.spyOn(window, 'getComputedStyle').mockImplementation((element, pseudo) => {
    const style = original(element, pseudo)
    return new Proxy(style, {
      get(target, property) {
        if (property === 'transitionDuration') return '0.3s'
        if (property === 'transitionDelay') return '0s'
        const value = Reflect.get(target, property)
        return typeof value === 'function' ? value.bind(target) : value
      },
    })
  })
}

function modalElement(): HTMLElement {
  return document.querySelector('.modal') as HTMLElement
}

function renderModal(isOpen: boolean, onClose: () => void) {
  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Create task">
      <div className="modal-body">Body</div>
    </Modal>
  )
}

describe('Modal', () => {
  beforeEach(withFadeTransition)
  it('opens and closes with the isOpen prop', async () => {
    const onClose = vi.fn()
    const { rerender } = render(renderModal(true, onClose))
    await waitFor(() => expect(modalElement()).toHaveClass('show'))
    // Let the opening animation finish.
    await new Promise((resolve) => setTimeout(resolve, 400))

    rerender(renderModal(false, onClose))

    await waitFor(() => expect(modalElement()).not.toHaveClass('show'))
    await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1))
  })

  it('still closes when asked to close while the opening animation is running', async () => {
    // What happens when a save finishes within 0.3 s of the dialog
    // opening (a quick Enter on the edit dialog, or an automated test).
    // Tabler ignores hide() during the opening animation, so without
    // special care the dialog stayed open after a successful save.
    const onClose = vi.fn()
    const { rerender } = render(renderModal(true, onClose))
    await waitFor(() => expect(modalElement()).toHaveClass('show'))

    rerender(renderModal(false, onClose)) // immediately, mid-animation

    await waitFor(() => expect(modalElement()).not.toHaveClass('show'), { timeout: 2000 })
    await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1), { timeout: 2000 })
  })

  it('stays open if it is asked to open again before the deferred close runs', async () => {
    const onClose = vi.fn()
    const { rerender } = render(renderModal(true, onClose))
    await waitFor(() => expect(modalElement()).toHaveClass('show'))

    rerender(renderModal(false, onClose))
    rerender(renderModal(true, onClose))
    await new Promise((resolve) => setTimeout(resolve, 800))

    expect(modalElement()).toHaveClass('show')
    expect(onClose).not.toHaveBeenCalled()
  })
})
