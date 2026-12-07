import { completionsByDay, startOfDay } from '../analytics/taskStats'
import type { DailyCount } from '../analytics/taskStats'
import type { Task } from '../tasks/types'

/*
 * Temporary client-side forecast for M2.
 *
 * This module is pure: task records and a date go in, a ForecastResult comes
 * out, and it knows nothing about the UI. In M4 the backend's forecasting
 * module replaces `forecastCompletions`; the pages only depend on the
 * ForecastResult shape.
 *
 * Method
 * - History is the most recent days up to and including today, at most
 *   HISTORY_WINDOW_DAYS of them, and never earlier than the day the first
 *   task was created. Days with zero completions count as zeros.
 * - With at least MIN_DAYS_FOR_WEEKDAY_AVERAGE days of history, each future
 *   day is predicted as the mean number of completions on that weekday.
 * - With less history, but at least MIN_DAYS_FOR_FORECAST days, every future
 *   day is predicted as the overall mean completions per day.
 * - With less than that, no forecast is produced.
 */

/** Number of future days predicted, starting tomorrow. */
export const FORECAST_HORIZON_DAYS = 7
/** At most eight weeks of history are used. */
export const HISTORY_WINDOW_DAYS = 56
/** Two full weeks, so every weekday has been observed at least twice. */
export const MIN_DAYS_FOR_WEEKDAY_AVERAGE = 14
/** One full week is the least history any forecast is based on. */
export const MIN_DAYS_FOR_FORECAST = 7

const MS_PER_DAY = 24 * 60 * 60 * 1000

export type ForecastMethod = 'weekday-average' | 'overall-average' | 'none'

export interface ForecastDay {
  /** Local midnight at the start of the day. */
  date: Date
  /** Expected completions; usually fractional. */
  predicted: number
}

export interface ForecastResult {
  method: ForecastMethod
  /** The daily history the forecast was calculated from, oldest first. */
  history: DailyCount[]
  /** One entry per future day, or empty when the method is "none". */
  days: ForecastDay[]
  /** Sum of the predicted values. */
  total: number
  /** Mean of the predicted values. */
  dailyAverage: number
}

const mean = (values: number[]) =>
  values.reduce((sum, value) => sum + value, 0) / values.length

/** Whole local days from `from` to `to`, counting both ends. */
function daysInclusive(from: Date, to: Date): number {
  const diff = startOfDay(to).getTime() - startOfDay(from).getTime()
  // Rounding absorbs the 23- and 25-hour days around clock changes.
  return Math.round(diff / MS_PER_DAY) + 1
}

export function forecastCompletions(
  tasks: Task[],
  today: Date = new Date(),
): ForecastResult {
  const none: ForecastResult = {
    method: 'none',
    history: [],
    days: [],
    total: 0,
    dailyAverage: 0,
  }
  if (tasks.length === 0) {
    return none
  }

  const firstCreated = new Date(
    Math.min(...tasks.map((task) => Date.parse(task.createdAt))),
  )
  const historyDays = Math.min(
    HISTORY_WINDOW_DAYS,
    Math.max(0, daysInclusive(firstCreated, today)),
  )
  const history = completionsByDay(tasks, historyDays, today)

  if (historyDays < MIN_DAYS_FOR_FORECAST) {
    return { ...none, history }
  }

  const overallAverage = mean(history.map((day) => day.count))
  const method: ForecastMethod =
    historyDays >= MIN_DAYS_FOR_WEEKDAY_AVERAGE
      ? 'weekday-average'
      : 'overall-average'

  const days = Array.from({ length: FORECAST_HORIZON_DAYS }, (_, index) => {
    const date = startOfDay(today, index + 1)
    if (method === 'overall-average') {
      return { date, predicted: overallAverage }
    }
    const sameWeekday = history
      .filter((day) => day.date.getDay() === date.getDay())
      .map((day) => day.count)
    return { date, predicted: mean(sameWeekday) }
  })

  const total = days.reduce((sum, day) => sum + day.predicted, 0)
  return { method, history, days, total, dailyAverage: total / days.length }
}

const oneDecimal = new Intl.NumberFormat('en-CA', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
})

/** Formats an expected count, e.g. "0.4". Predictions are averages. */
export function formatPrediction(value: number): string {
  return oneDecimal.format(value)
}
