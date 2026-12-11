import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { browserTimeZone } from '../../lib/dates'
import { queryKeys } from '../../lib/queryClient'
import { fetchAnalytics, fetchStats } from './analyticsApi'
import type { DateRangeDays } from './dateRanges'

export function useStats() {
  return useQuery({ queryKey: queryKeys.stats, queryFn: fetchStats })
}

export function useAnalytics(days: DateRangeDays) {
  return useQuery({
    // The time zone is part of the key: the same window is a different
    // answer in a different zone.
    queryKey: [...queryKeys.analytics, days, browserTimeZone()],
    queryFn: () => fetchAnalytics(days),
    // Switching between 7, 30 and 90 days keeps the old charts on screen
    // until the new figures arrive.
    placeholderData: keepPreviousData,
  })
}
