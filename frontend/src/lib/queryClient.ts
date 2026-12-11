import { QueryClient } from '@tanstack/react-query'

import { ApiError } from './api/client'

/*
 * Server data lives in the TanStack Query cache, not in component state.
 *
 * - Data is considered fresh for a few seconds, so moving between pages
 *   does not refetch what was just loaded, while returning to the tab
 *   later does.
 * - Client errors (4xx) are never retried: the same request would fail the
 *   same way. Network and server errors are retried once.
 */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 10_000,
        retry: (failureCount, error) => {
          if (error instanceof ApiError && error.status < 500) return false
          return failureCount < 1
        },
      },
      mutations: { retry: false },
    },
  })
}

/** Cache keys. Each feature's queries start with its own key. */
export const queryKeys = {
  tasks: ['tasks'] as const,
  stats: ['stats'] as const,
  analytics: ['analytics'] as const,
  forecast: ['forecast'] as const,
}

/**
 * Everything that is computed from tasks. Called after any task is created,
 * changed or deleted, so lists, statistics, analytics and the forecast are
 * all refetched the next time they are shown.
 */
export function invalidateTaskData(queryClient: QueryClient): Promise<void[]> {
  return Promise.all([
    queryClient.invalidateQueries({ queryKey: queryKeys.tasks }),
    queryClient.invalidateQueries({ queryKey: queryKeys.stats }),
    queryClient.invalidateQueries({ queryKey: queryKeys.analytics }),
    queryClient.invalidateQueries({ queryKey: queryKeys.forecast }),
  ])
}
