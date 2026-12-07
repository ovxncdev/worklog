import { priorityOptions, statusOptions } from './taskOptions'
import type { Task, TaskPriority, TaskStatus } from './types'

export type TaskSortKey =
  | 'title'
  | 'status'
  | 'priority'
  | 'createdAt'
  | 'completedAt'

export type SortDirection = 'asc' | 'desc'

export interface TaskSort {
  key: TaskSortKey
  direction: SortDirection
}

export interface TaskFilters {
  search: string
  status: TaskStatus | 'all'
  priority: TaskPriority | 'all'
}

const statusRank = new Map(statusOptions.map((o, index) => [o.value, index]))
const priorityRank = new Map(priorityOptions.map((o, index) => [o.value, index]))

export function filterTasks(tasks: Task[], filters: TaskFilters): Task[] {
  const query = filters.search.trim().toLowerCase()

  return tasks.filter(
    (task) =>
      (query === '' || task.title.toLowerCase().includes(query)) &&
      (filters.status === 'all' || task.status === filters.status) &&
      (filters.priority === 'all' || task.priority === filters.priority),
  )
}

function compareTasks(a: Task, b: Task, key: TaskSortKey): number {
  switch (key) {
    case 'title':
      return a.title.localeCompare(b.title, undefined, { sensitivity: 'base' })
    case 'status':
      return statusRank.get(a.status)! - statusRank.get(b.status)!
    case 'priority':
      return priorityRank.get(a.priority)! - priorityRank.get(b.priority)!
    case 'createdAt':
      // ISO 8601 timestamps in UTC sort correctly as plain strings.
      return a.createdAt.localeCompare(b.createdAt)
    case 'completedAt':
      return (a.completedAt ?? '').localeCompare(b.completedAt ?? '')
  }
}

/** Returns a sorted copy. Tasks without a completion date always go last. */
export function sortTasks(tasks: Task[], sort: TaskSort): Task[] {
  const factor = sort.direction === 'asc' ? 1 : -1

  return [...tasks].sort((a, b) => {
    if (sort.key === 'completedAt' && !a.completedAt !== !b.completedAt) {
      return a.completedAt ? -1 : 1
    }
    return (
      factor * compareTasks(a, b, sort.key) ||
      // Stable tie-breaker: newest first.
      b.createdAt.localeCompare(a.createdAt)
    )
  })
}

export function paginate<Item>(items: Item[], page: number, pageSize: number) {
  const totalPages = Math.max(1, Math.ceil(items.length / pageSize))
  const currentPage = Math.min(Math.max(1, page), totalPages)
  const start = (currentPage - 1) * pageSize

  return {
    items: items.slice(start, start + pageSize),
    currentPage,
    totalPages,
    firstItem: items.length === 0 ? 0 : start + 1,
    lastItem: Math.min(start + pageSize, items.length),
  }
}
