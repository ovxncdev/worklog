import { IconSearch } from '@tabler/icons-react'

import type { TaskFilters } from '../taskList'
import { priorityOptions, statusOptions } from '../taskOptions'

interface TaskToolbarProps {
  filters: TaskFilters
  onChange: (filters: TaskFilters) => void
}

/** Search box and filter selects shown above the task table. */
export function TaskToolbar({ filters, onChange }: TaskToolbarProps) {
  return (
    <div className="card-body border-bottom py-3">
      <div className="row g-2">
        <div className="col-12 col-md">
          <div className="input-icon">
            <span className="input-icon-addon">
              <IconSearch className="icon icon-1" aria-hidden="true" />
            </span>
            <input
              type="search"
              className="form-control"
              placeholder="Search by title"
              aria-label="Search tasks by title"
              value={filters.search}
              onChange={(event) =>
                onChange({ ...filters, search: event.target.value })
              }
            />
          </div>
        </div>
        <div className="col-6 col-md-auto">
          <select
            className="form-select"
            aria-label="Filter by status"
            value={filters.status}
            onChange={(event) =>
              onChange({
                ...filters,
                status: event.target.value as TaskFilters['status'],
              })
            }
          >
            <option value="all">All statuses</option>
            {statusOptions.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>
        <div className="col-6 col-md-auto">
          <select
            className="form-select"
            aria-label="Filter by priority"
            value={filters.priority}
            onChange={(event) =>
              onChange({
                ...filters,
                priority: event.target.value as TaskFilters['priority'],
              })
            }
          >
            <option value="all">All priorities</option>
            {priorityOptions.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>
      </div>
    </div>
  )
}
