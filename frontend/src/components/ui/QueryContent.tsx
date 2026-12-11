import type { UseQueryResult } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import { ErrorState } from './ErrorState'
import { LoadingState } from './LoadingState'

interface QueryContentProps<Data> {
  query: UseQueryResult<Data>
  /** What failed, e.g. "The chart could not be loaded." */
  errorTitle: string
  /** Fixed height in pixels for the loading and error states. */
  height?: number
  children: (data: Data) => ReactNode
}

/**
 * Renders a query's data, or its loading or error state.
 *
 * Data wins: if a background refresh fails while older data is on screen,
 * the older data stays visible rather than being replaced by an error.
 */
export function QueryContent<Data>({
  query,
  errorTitle,
  height,
  children,
}: QueryContentProps<Data>) {
  if (query.data !== undefined) {
    return <>{children(query.data)}</>
  }
  if (query.isError) {
    return (
      <ErrorState
        title={errorTitle}
        error={query.error}
        onRetry={() => void query.refetch()}
        height={height}
      />
    )
  }
  return <LoadingState height={height} />
}
