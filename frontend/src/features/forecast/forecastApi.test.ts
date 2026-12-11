import { afterEach, describe, expect, it, vi } from 'vitest'

import { jsonResponse, stubFetch } from '../../test/http'
import { fetchForecast, toForecast } from './forecastApi'

afterEach(() => vi.unstubAllGlobals())

const dto = {
  timezone: 'America/Toronto',
  method: 'weekday_average' as const,
  history_days: 2,
  min_history_days: 7,
  max_history_days: 56,
  history: [
    { date: '2026-12-05', count: 0 },
    { date: '2026-12-06', count: 3 },
  ],
  today: { date: '2026-12-07', count: 1 },
  predictions: [
    { date: '2026-12-08', weekday: 'Tuesday', predicted: 0.25 },
    { date: '2026-12-09', weekday: 'Wednesday', predicted: 1.5 },
  ],
  predicted_total: 1.75,
  daily_average: 0.875,
}

describe('toForecast', () => {
  it('maps the response without recalculating anything', () => {
    const forecast = toForecast(dto)

    expect(forecast).toMatchObject({
      method: 'weekday_average',
      historyDays: 2,
      minHistoryDays: 7,
      maxHistoryDays: 56,
      predictedTotal: 1.75,
      dailyAverage: 0.875,
    })
    expect(forecast.predictions.map((p) => p.predicted)).toEqual([0.25, 1.5])
    expect(forecast.history.map((d) => d.count)).toEqual([0, 3])
  })

  it('keeps today separate from the history', () => {
    const forecast = toForecast(dto)

    expect(forecast.history.at(-1)!.date.getDate()).toBe(6)
    expect([forecast.today.date.getDate(), forecast.today.count]).toEqual([7, 1])
  })

  it('turns date strings into calendar days', () => {
    const forecast = toForecast(dto)

    expect(forecast.predictions.map((p) => p.date.getDate())).toEqual([8, 9])
  })

  it('keeps "no forecast" as nulls and an empty list, not zeros', () => {
    const forecast = toForecast({
      ...dto,
      method: 'insufficient_history',
      history_days: 0,
      history: [],
      predictions: [],
      predicted_total: null,
      daily_average: null,
    })

    expect(forecast.method).toBe('insufficient_history')
    expect(forecast.predictions).toEqual([])
    expect(forecast.predictedTotal).toBeNull()
    expect(forecast.dailyAverage).toBeNull()
  })
})

describe('fetchForecast', () => {
  it('sends the browser time zone', async () => {
    const requests = stubFetch(() => jsonResponse(dto))

    await fetchForecast()

    const url = new URL(requests[0].url, 'http://localhost')
    expect(url.pathname).toBe('/api/forecast')
    expect(url.searchParams.get('tz')).toBe(
      Intl.DateTimeFormat().resolvedOptions().timeZone,
    )
  })
})
