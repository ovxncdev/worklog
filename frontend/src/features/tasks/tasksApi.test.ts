import { afterEach, describe, expect, it, vi } from 'vitest'

import { jsonResponse, stubFetch } from '../../test/http'
import type { TaskListRequest } from './taskList'
import {
  createTask,
  deleteTask,
  fetchTasks,
  toTask,
  toTaskQuery,
  updateTask,
} from './tasksApi'
import type { TaskDto } from './tasksApi'

afterEach(() => vi.unstubAllGlobals())

const dto: TaskDto = {
  id: '0b8f4a52-6a56-4c0e-9d5b-0e1f0c7a9a11',
  title: 'Write the report',
  description: null,
  status: 'in-progress',
  priority: 'high',
  created_at: '2026-12-07T15:04:05.123456Z',
  updated_at: '2026-12-07T15:10:42.654321Z',
  completed_at: null,
}

const request: TaskListRequest = {
  filters: { search: '', status: 'all', priority: 'all' },
  sort: { key: 'createdAt', direction: 'desc' },
  page: 1,
  pageSize: 10,
}

describe('toTask', () => {
  it('maps the API shape to the frontend shape', () => {
    expect(toTask(dto)).toEqual({
      id: dto.id,
      title: 'Write the report',
      description: '',
      status: 'in-progress',
      priority: 'high',
      createdAt: '2026-12-07T15:04:05.123456Z',
      updatedAt: '2026-12-07T15:10:42.654321Z',
      completedAt: null,
    })
  })

  it('keeps a description and a completion time when present', () => {
    const task = toTask({
      ...dto,
      description: 'Details',
      status: 'done',
      completed_at: '2026-12-08T09:00:00Z',
    })

    expect(task.description).toBe('Details')
    expect(task.completedAt).toBe('2026-12-08T09:00:00Z')
  })
})

describe('toTaskQuery', () => {
  it('sends sort, order and paging, and omits unset filters', () => {
    expect(toTaskQuery(request)).toEqual({
      sort: 'created_at',
      order: 'desc',
      page: 1,
      page_size: 10,
    })
  })

  it('sends search and filters when set', () => {
    const query = toTaskQuery({
      ...request,
      filters: { search: '  report ', status: 'in-progress', priority: 'high' },
      sort: { key: 'completedAt', direction: 'asc' },
      page: 3,
    })

    expect(query).toEqual({
      search: 'report',
      status: 'in-progress',
      priority: 'high',
      sort: 'completed_at',
      order: 'asc',
      page: 3,
      page_size: 10,
    })
  })

  it.each([
    ['title', 'title'],
    ['status', 'status'],
    ['priority', 'priority'],
    ['createdAt', 'created_at'],
    ['completedAt', 'completed_at'],
  ] as const)('maps sort key %s to %s', (key, field) => {
    expect(toTaskQuery({ ...request, sort: { key, direction: 'asc' } }).sort).toBe(field)
  })

  it('never sends an owner: the server takes it from the token', () => {
    expect(Object.keys(toTaskQuery(request))).not.toContain('owner_id')
  })
})

describe('requests', () => {
  it('fetches a page and maps it', async () => {
    const requests = stubFetch(() =>
      jsonResponse({ items: [dto], total: 37, page: 2, page_size: 10, pages: 4 }),
    )

    const page = await fetchTasks({ ...request, page: 2 })

    expect(requests[0].url).toBe('/api/tasks?sort=created_at&order=desc&page=2&page_size=10')
    expect(page).toMatchObject({ total: 37, page: 2, pageSize: 10, pages: 4 })
    expect(page.items[0].createdAt).toBe(dto.created_at)
  })

  const values = {
    title: 'New',
    description: '',
    status: 'todo',
    priority: 'medium',
  } as const

  it('creates with exactly the editable fields', async () => {
    const requests = stubFetch(() => jsonResponse(dto, 201))

    await createTask(values)

    expect(requests[0]).toMatchObject({ method: 'POST', url: '/api/tasks' })
    expect(Object.keys(requests[0].body as object).sort()).toEqual([
      'description',
      'priority',
      'status',
      'title',
    ])
  })

  it('updates with PATCH and never sends server-managed fields', async () => {
    const requests = stubFetch(() => jsonResponse(dto))

    await updateTask(dto.id, { ...values, status: 'done' })

    expect(requests[0]).toMatchObject({ method: 'PATCH', url: `/api/tasks/${dto.id}` })
    const sent = Object.keys(requests[0].body as object)
    for (const field of ['id', 'owner_id', 'created_at', 'updated_at', 'completed_at']) {
      expect(sent).not.toContain(field)
    }
  })

  it('deletes', async () => {
    const requests = stubFetch(() => new Response(null, { status: 204 }))

    await deleteTask(dto.id)

    expect(requests[0]).toMatchObject({ method: 'DELETE', url: `/api/tasks/${dto.id}` })
  })
})
