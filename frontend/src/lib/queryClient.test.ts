import { describe, expect, it } from 'vitest'

import { ApiError, NetworkError } from './api/client'
import { createQueryClient, invalidateTaskData, queryKeys } from './queryClient'

describe('invalidateTaskData', () => {
  it('marks every task-derived query stale after a task changes', async () => {
    const queryClient = createQueryClient()
    const keys = [
      [...queryKeys.tasks, 'list', { page: 1 }],
      [...queryKeys.tasks, 'list', { page: 2 }],
      queryKeys.stats,
      [...queryKeys.analytics, 30, 'America/Toronto'],
      [...queryKeys.forecast, 'America/Toronto'],
    ]
    for (const key of keys) queryClient.setQueryData(key, { cached: true })
    queryClient.setQueryData(['unrelated'], { cached: true })

    await invalidateTaskData(queryClient)

    for (const key of keys) {
      expect(queryClient.getQueryState(key)?.isInvalidated, JSON.stringify(key)).toBe(true)
    }
    expect(queryClient.getQueryState(['unrelated'])?.isInvalidated).toBe(false)
  })
})

describe('retry policy', () => {
  const retry = createQueryClient().getDefaultOptions().queries?.retry as (
    failureCount: number,
    error: unknown,
  ) => boolean

  it('never retries a client error', () => {
    expect(retry(0, new ApiError(404, 'Task not found.'))).toBe(false)
    expect(retry(0, new ApiError(401, 'Not authenticated.'))).toBe(false)
    expect(retry(0, new ApiError(422, []))).toBe(false)
  })

  it('retries a server or network error once', () => {
    expect(retry(0, new ApiError(503, 'Unavailable'))).toBe(true)
    expect(retry(0, new NetworkError())).toBe(true)
    expect(retry(1, new NetworkError())).toBe(false)
  })
})
