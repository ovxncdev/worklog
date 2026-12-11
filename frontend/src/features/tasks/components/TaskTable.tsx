import { IconDots, IconPencil, IconTrash } from '@tabler/icons-react'

import { formatDate } from '../formatDate'
import type { TaskSort, TaskSortKey } from '../taskList'
import { priorityLabels } from '../taskOptions'
import type { Task } from '../types'
import { TaskStatusLabel } from './TaskStatusLabel'

interface TaskTableProps {
  tasks: Task[]
  sort: TaskSort
  onSortChange: (key: TaskSortKey) => void
  onEdit: (task: Task) => void
  onDelete: (task: Task) => void
  /** Shown in the table body when there are no rows. */
  emptyMessage: string
}

const columns: { key: TaskSortKey; label: string }[] = [
  { key: 'title', label: 'Task title' },
  { key: 'status', label: 'Status' },
  { key: 'priority', label: 'Priority' },
  { key: 'createdAt', label: 'Created' },
  { key: 'completedAt', label: 'Completed' },
]

export function TaskTable({
  tasks,
  sort,
  onSortChange,
  onEdit,
  onDelete,
  emptyMessage,
}: TaskTableProps) {
  return (
    <div className="table-responsive">
      <table className="table table-sm table-vcenter card-table">
        <thead>
          <tr>
            {columns.map(({ key, label }) => {
              const isSorted = sort.key === key
              return (
                <th
                  key={key}
                  className="text-nowrap"
                  aria-sort={
                    isSorted
                      ? sort.direction === 'asc'
                        ? 'ascending'
                        : 'descending'
                      : undefined
                  }
                >
                  <button
                    type="button"
                    className={`table-sort${isSorted ? ` ${sort.direction}` : ''}`}
                    onClick={() => onSortChange(key)}
                  >
                    {label}
                  </button>
                </th>
              )
            })}
            <th className="w-1">
              <span className="visually-hidden">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {tasks.length === 0 && (
            <tr>
              <td colSpan={columns.length + 1} className="text-secondary py-4">
                {emptyMessage}
              </td>
            </tr>
          )}
          {tasks.map((task) => (
            <tr key={task.id}>
              <td>{task.title}</td>
              <td className="text-nowrap">
                <TaskStatusLabel status={task.status} />
              </td>
              <td className="text-nowrap">{priorityLabels[task.priority]}</td>
              <td className="text-nowrap text-secondary">
                {formatDate(task.createdAt)}
              </td>
              <td className="text-nowrap text-secondary">
                {task.completedAt ? formatDate(task.completedAt) : '—'}
              </td>
              <td>
                <div className="dropdown">
                  <button
                    type="button"
                    className="btn btn-action"
                    data-bs-toggle="dropdown"
                    data-bs-boundary="viewport"
                    aria-expanded="false"
                    aria-label={`Actions for ${task.title}`}
                  >
                    <IconDots className="icon icon-1" aria-hidden="true" />
                  </button>
                  <div className="dropdown-menu dropdown-menu-end">
                    <button
                      type="button"
                      className="dropdown-item"
                      onClick={() => onEdit(task)}
                    >
                      <IconPencil
                        className="icon dropdown-item-icon"
                        aria-hidden="true"
                      />
                      Edit
                    </button>
                    <button
                      type="button"
                      className="dropdown-item"
                      onClick={() => onDelete(task)}
                    >
                      <IconTrash
                        className="icon dropdown-item-icon"
                        aria-hidden="true"
                      />
                      Delete
                    </button>
                  </div>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
