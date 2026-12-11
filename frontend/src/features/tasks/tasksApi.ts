import { apiRequest } from '../../lib/api/client'
import type { TaskListRequest, TaskPage, TaskSortKey } from './taskList'
import type { Task, TaskFormValues, TaskPriority, TaskStatus } from './types'

/*
 * The tasks endpoints, and the translation between the API's shapes
 * (snake_case, null description) and the frontend's (camelCase, empty
 * string). Nothing outside this file knows the API's field names.
 *
 * Ownership is not handled here at all: the backend derives the owner from
 * the access token and only ever returns the signed-in user's tasks.
 */

export interface TaskDto {
  id: string
  title: string
  description: string | null
  status: TaskStatus
  priority: TaskPriority
  created_at: string
  updated_at: string
  completed_at: string | null
}

interface TaskPageDto {
  items: TaskDto[]
  total: number
  page: number
  page_size: number
  pages: number
}

const sortFields: Record<TaskSortKey, string> = {
  title: 'title',
  status: 'status',
  priority: 'priority',
  createdAt: 'created_at',
  completedAt: 'completed_at',
}

export function toTask(dto: TaskDto): Task {
  return {
    id: dto.id,
    title: dto.title,
    description: dto.description ?? '',
    status: dto.status,
    priority: dto.priority,
    createdAt: dto.created_at,
    updatedAt: dto.updated_at,
    completedAt: dto.completed_at,
  }
}

/** The query string of GET /api/tasks for a list request. */
export function toTaskQuery(request: TaskListRequest): Record<string, string | number> {
  const { filters, sort, page, pageSize } = request
  const query: Record<string, string | number> = {
    sort: sortFields[sort.key],
    order: sort.direction,
    page,
    page_size: pageSize,
  }
  const search = filters.search.trim()
  if (search !== '') query.search = search
  if (filters.status !== 'all') query.status = filters.status
  if (filters.priority !== 'all') query.priority = filters.priority
  return query
}

export async function fetchTasks(request: TaskListRequest): Promise<TaskPage> {
  const dto = await apiRequest<TaskPageDto>('/tasks', {
    query: toTaskQuery(request),
  })
  return {
    items: dto.items.map(toTask),
    total: dto.total,
    page: dto.page,
    pageSize: dto.page_size,
    pages: dto.pages,
  }
}

export async function createTask(values: TaskFormValues): Promise<Task> {
  return toTask(
    await apiRequest<TaskDto>('/tasks', { method: 'POST', body: values }),
  )
}

export async function updateTask(
  id: string,
  values: TaskFormValues,
): Promise<Task> {
  return toTask(
    await apiRequest<TaskDto>(`/tasks/${id}`, { method: 'PATCH', body: values }),
  )
}

export async function deleteTask(id: string): Promise<void> {
  await apiRequest<void>(`/tasks/${id}`, { method: 'DELETE' })
}
