import { statusDotClasses, statusLabels } from '../taskOptions'
import type { TaskStatus } from '../types'

/** Status text with its small coloured dot. */
export function TaskStatusLabel({ status }: { status: TaskStatus }) {
  return (
    <>
      <span className={`status-dot ${statusDotClasses[status]} me-2`} />
      {statusLabels[status]}
    </>
  )
}
