import type { Task, TaskPriority, TaskStatus } from './types'

/*
 * How the task list is searched, filtered, sorted and paged. The work
 * itself is done by the backend (GET /api/tasks); these types describe the
 * request the Tasks page builds.
 */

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

export interface TaskListRequest {
  filters: TaskFilters
  sort: TaskSort
  /** 1-based. */
  page: number
  pageSize: number
}

export interface TaskPage {
  items: Task[]
  /** Tasks matching the search and filters, across all pages. */
  total: number
  page: number
  pageSize: number
  pages: number
}
