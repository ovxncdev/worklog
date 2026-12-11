import { afterEach, describe, expect, it, vi } from 'vitest'

import { jsonResponse, stubFetch } from '../../test/http'
import { fetchAnalytics, fetchStats, toAnalytics, toStats } from './analyticsApi'
import { formatDurationSeconds } from './formatDuration'

afterEach(() => vi.unstubAllGlobals())

const statsDto = {
  total_tasks: 24,
  completed_tasks: 13,
  pending_tasks: 11,
  average_completion_seconds: 285_120,
  status_distribution: [
    { status: 'todo' as const, count: 7 },
    { status: 'in-progress' as const, count: 4 },
    { status: 'done' as const, count: 13 },
  ],
}

const analyticsDto = {
  timezone: 'America/Toronto',
  days: 7,
  start_date: '2026-12-01',
  end_date: '2026-12-07',
  completions: [
    { date: '2026-12-06', count: 2 },
    { date: '2026-12-07', count: 1 },
  ],
  completed_count: 3,
  created_count: 6,
  status_distribution: statsDto.status_distribution,
  priority_distribution: [
    { priority: 'high' as const, count: 2, percent: 33.3 },
    { priority: 'medium' as const, count: 3, percent: 50 },
    { priority: 'low' as const, count: 1, percent: 16.7 },
  ],
}

describe('toStats', () => {
  it('maps the totals and keeps the average in seconds', () => {
    const stats = toStats(statsDto)

    expect(stats).toMatchObject({
      totalTasks: 24,
      completedTasks: 13,
      pendingTasks: 11,
      averageCompletionSeconds: 285_120,
    })
    // 285,120 seconds is 3.3 days. Treated as milliseconds it would be
    // under five minutes.
    expect(formatDurationSeconds(stats.averageCompletionSeconds!)).toBe('3.3 days')
  })

  it('keeps a missing average as null, not zero', () => {
    expect(
      toStats({ ...statsDto, average_completion_seconds: null }).averageCompletionSeconds,
    ).toBeNull()
  })

  it('passes the status distribution through, including in-progress', () => {
    expect(toStats(statsDto).statusDistribution.map((s) => s.status)).toEqual([
      'todo',
      'in-progress',
      'done',
    ])
  })
})

describe('toAnalytics', () => {
  it('turns each date string into that calendar day', () => {
    const analytics = toAnalytics(analyticsDto)

    const days = analytics.completions.map((day) => [
      day.date.getMonth() + 1,
      day.date.getDate(),
      day.count,
    ])
    expect(days).toEqual([
      [12, 6, 2],
      [12, 7, 1],
    ])
  })

  it('maps counts and distributions', () => {
    expect(toAnalytics(analyticsDto)).toMatchObject({
      days: 7,
      completedCount: 3,
      createdCount: 6,
      priorityDistribution: analyticsDto.priority_distribution,
    })
  })
})

describe('requests', () => {
  it('fetches stats with no parameters', async () => {
    const requests = stubFetch(() => jsonResponse(statsDto))

    await fetchStats()

    expect(requests[0].url).toBe('/api/stats')
  })

  it('sends the window and the browser time zone to analytics', async () => {
    const requests = stubFetch(() => jsonResponse(analyticsDto))

    await fetchAnalytics(90)

    const url = new URL(requests[0].url, 'http://localhost')
    expect(url.pathname).toBe('/api/analytics')
    expect(url.searchParams.get('days')).toBe('90')
    expect(url.searchParams.get('tz')).toBe(
      Intl.DateTimeFormat().resolvedOptions().timeZone,
    )
  })
})
