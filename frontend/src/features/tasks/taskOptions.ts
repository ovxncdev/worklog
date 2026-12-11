import type { TaskPriority, TaskStatus } from './types'

interface Option<Value extends string> {
  value: Value
  label: string
}

/** Statuses in workflow order. The order is also used for sorting. */
export const statusOptions: Option<TaskStatus>[] = [
  { value: 'todo', label: 'To do' },
  { value: 'in-progress', label: 'In progress' },
  { value: 'done', label: 'Done' },
]

/** Priorities from lowest to highest. The order is also used for sorting. */
export const priorityOptions: Option<TaskPriority>[] = [
  { value: 'low', label: 'Low' },
  { value: 'medium', label: 'Medium' },
  { value: 'high', label: 'High' },
]

export const statusLabels: Record<TaskStatus, string> = {
  todo: 'To do',
  'in-progress': 'In progress',
  done: 'Done',
}

export const priorityLabels: Record<TaskPriority, string> = {
  low: 'Low',
  medium: 'Medium',
  high: 'High',
}

/** Tabler status colour classes for the small dot next to each status. */
export const statusDotClasses: Record<TaskStatus, string> = {
  todo: 'status-secondary',
  'in-progress': 'status-primary',
  done: 'status-success',
}
