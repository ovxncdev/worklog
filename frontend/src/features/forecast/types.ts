import type { DailyCount } from '../analytics/types'

export type ForecastMethod =
  /** Each day is the average for its weekday. */
  | 'weekday_average'
  /** Too little history to compare weekdays: the overall daily average. */
  | 'overall_average'
  /** Too little history for any forecast. */
  | 'insufficient_history'

export interface ForecastDay {
  /** Local midnight at the start of the day. */
  date: Date
  /** Expected completions; an average, so usually fractional. */
  predicted: number
}

/** GET /api/forecast. Every number here is calculated by the backend. */
export interface Forecast {
  method: ForecastMethod
  /** Days of history the forecast was calculated from. */
  historyDays: number
  /** Days of history needed before any forecast is made. */
  minHistoryDays: number
  /** The most history ever used. */
  maxHistoryDays: number
  /** Completions per complete day, oldest first, ending yesterday. */
  history: DailyCount[]
  /** Completions so far today. Shown, but never used in the calculation. */
  today: DailyCount
  /** The next seven days; empty when there is no forecast. */
  predictions: ForecastDay[]
  /** Null, not zero, when there is no forecast. */
  predictedTotal: number | null
  dailyAverage: number | null
}
