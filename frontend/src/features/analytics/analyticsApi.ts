import { apiRequest } from '../../lib/api/client'
import { browserTimeZone, parseCalendarDate } from '../../lib/dates'
import type { DateRangeDays } from './dateRanges'
import type { Analytics, DailyCount, PriorityCount, Stats, StatusCount } from './types'

/*
 * The statistics and analytics endpoints, and the translation from the
 * API's shapes to the frontend's.
 *
 * Calendar days are counted by the backend in the time zone sent as `tz`,
 * which is always the browser's, so "today" and each bar on a chart match
 * the user's own calendar.
 */

export interface DailyCountDto {
  /** "YYYY-MM-DD", a calendar date in the requested time zone. */
  date: string
  count: number
}

interface StatsDto {
  total_tasks: number
  completed_tasks: number
  pending_tasks: number
  average_completion_seconds: number | null
  status_distribution: StatusCount[]
}

interface AnalyticsDto {
  timezone: string
  days: number
  start_date: string
  end_date: string
  completions: DailyCountDto[]
  completed_count: number
  created_count: number
  status_distribution: StatusCount[]
  priority_distribution: PriorityCount[]
}

export function toDailyCount(dto: DailyCountDto): DailyCount {
  return { date: parseCalendarDate(dto.date), count: dto.count }
}

export function toStats(dto: StatsDto): Stats {
  return {
    totalTasks: dto.total_tasks,
    completedTasks: dto.completed_tasks,
    pendingTasks: dto.pending_tasks,
    averageCompletionSeconds: dto.average_completion_seconds,
    statusDistribution: dto.status_distribution,
  }
}

export function toAnalytics(dto: AnalyticsDto): Analytics {
  return {
    days: dto.days,
    completions: dto.completions.map(toDailyCount),
    completedCount: dto.completed_count,
    createdCount: dto.created_count,
    statusDistribution: dto.status_distribution,
    priorityDistribution: dto.priority_distribution,
  }
}

export async function fetchStats(): Promise<Stats> {
  return toStats(await apiRequest<StatsDto>('/stats'))
}

export async function fetchAnalytics(days: DateRangeDays): Promise<Analytics> {
  return toAnalytics(
    await apiRequest<AnalyticsDto>('/analytics', {
      query: { days, tz: browserTimeZone() },
    }),
  )
}
