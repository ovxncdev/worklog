import { toDailyCount } from '../analytics/analyticsApi'
import type { DailyCountDto } from '../analytics/analyticsApi'
import { apiRequest } from '../../lib/api/client'
import { browserTimeZone, parseCalendarDate } from '../../lib/dates'
import type { Forecast, ForecastMethod } from './types'

/*
 * The forecast endpoint. The forecasting itself happens on the backend
 * (backend/src/worklog/modules/forecasting/forecast.py); the frontend only
 * displays the result and performs no forecasting calculation of its own.
 */

interface ForecastDto {
  timezone: string
  method: ForecastMethod
  history_days: number
  min_history_days: number
  max_history_days: number
  history: DailyCountDto[]
  today: DailyCountDto
  predictions: { date: string; weekday: string; predicted: number }[]
  predicted_total: number | null
  daily_average: number | null
}

export function toForecast(dto: ForecastDto): Forecast {
  return {
    method: dto.method,
    historyDays: dto.history_days,
    minHistoryDays: dto.min_history_days,
    maxHistoryDays: dto.max_history_days,
    history: dto.history.map(toDailyCount),
    today: toDailyCount(dto.today),
    predictions: dto.predictions.map((prediction) => ({
      date: parseCalendarDate(prediction.date),
      predicted: prediction.predicted,
    })),
    predictedTotal: dto.predicted_total,
    dailyAverage: dto.daily_average,
  }
}

export async function fetchForecast(): Promise<Forecast> {
  return toForecast(
    await apiRequest<ForecastDto>('/forecast', {
      query: { tz: browserTimeZone() },
    }),
  )
}
