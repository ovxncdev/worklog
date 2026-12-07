import { priorityLabels } from '../../tasks/taskOptions'
import type { PriorityCount } from '../taskStats'

interface PriorityBreakdownProps {
  data: PriorityCount[]
  /** Shown instead of the bars when every count is zero. */
  emptyMessage: string
}

/** One Tabler progress bar per priority, sized by its share of tasks. */
export function PriorityBreakdown({ data, emptyMessage }: PriorityBreakdownProps) {
  if (data.every((entry) => entry.count === 0)) {
    return <div className="text-secondary">{emptyMessage}</div>
  }

  return (
    <>
      {data.map(({ priority, count, percent }, index) => {
        const label = priorityLabels[priority]
        const roundedPercent = Math.round(percent)
        return (
          <div key={priority} className={index > 0 ? 'mt-4' : undefined}>
            <div className="d-flex mb-2">
              <div>{label}</div>
              <div className="ms-auto text-secondary">
                {count} {count === 1 ? 'task' : 'tasks'} · {roundedPercent}%
              </div>
            </div>
            <div className="progress progress-sm">
              <div
                className="progress-bar bg-primary"
                style={{ width: `${percent}%` }}
                role="progressbar"
                aria-label={`${label} priority`}
                aria-valuenow={roundedPercent}
                aria-valuemin={0}
                aria-valuemax={100}
              />
            </div>
          </div>
        )
      })}
    </>
  )
}
