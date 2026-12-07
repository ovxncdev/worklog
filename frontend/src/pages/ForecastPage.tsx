import { useMemo } from 'react'

import { PageBody } from '../components/layout/PageBody'
import { PageHeader } from '../components/layout/PageHeader'
import { StatCard } from '../components/ui/StatCard'
import { ForecastChart } from '../features/forecast/components/ForecastChart'
import { ForecastTable } from '../features/forecast/components/ForecastTable'
import {
  FORECAST_HORIZON_DAYS,
  HISTORY_WINDOW_DAYS,
  MIN_DAYS_FOR_FORECAST,
  MIN_DAYS_FOR_WEEKDAY_AVERAGE,
  forecastCompletions,
  formatPrediction,
} from '../features/forecast/forecast'
import type { ForecastResult } from '../features/forecast/forecast'
import { useTasks } from '../features/tasks/tasksContext'

/** How many of the most recent history days the chart shows. */
const CHART_HISTORY_DAYS = 21

export function ForecastPage() {
  const { tasks } = useTasks()

  // The only place this page touches the forecasting logic. In M4 this call
  // is replaced by the backend's forecast endpoint.
  const forecast = useMemo(() => forecastCompletions(tasks), [tasks])

  return (
    <>
      <PageHeader title="Forecast" />
      <PageBody>
        {forecast.method === 'none' ? (
          <div className="card">
            <div className="empty">
              <p className="empty-title">Not enough history to forecast</p>
              <p className="empty-subtitle text-secondary">
                A forecast needs at least {MIN_DAYS_FOR_FORECAST} days since
                your first task was created.{' '}
                {forecast.history.length === 0
                  ? 'There are no tasks yet.'
                  : `So far there ${forecast.history.length === 1 ? 'is 1 day' : `are ${forecast.history.length} days`} of history.`}
              </p>
            </div>
          </div>
        ) : (
          <div className="row row-deck row-cards">
            <div className="col-sm-6">
              <StatCard
                label={`Expected completions, next ${FORECAST_HORIZON_DAYS} days`}
                value={formatPrediction(forecast.total)}
              />
            </div>
            <div className="col-sm-6">
              <StatCard
                label="Expected daily average"
                value={formatPrediction(forecast.dailyAverage)}
              />
            </div>

            <div className="col-12">
              <div className="card">
                <div className="card-header">
                  <div>
                    <h3 className="card-title">Completions forecast</h3>
                    <p className="card-subtitle">
                      Actual completions per day, then the next{' '}
                      {FORECAST_HORIZON_DAYS} days predicted
                    </p>
                  </div>
                </div>
                <div className="card-body">
                  <ForecastChart
                    history={forecast.history.slice(-CHART_HISTORY_DAYS)}
                    forecast={forecast.days}
                  />
                </div>
              </div>
            </div>

            <div className="col-lg-7">
              <div className="card">
                <div className="card-header">
                  <h3 className="card-title">Daily predictions</h3>
                </div>
                <ForecastTable days={forecast.days} />
              </div>
            </div>

            <div className="col-lg-5">
              <div className="card">
                <div className="card-header">
                  <h3 className="card-title">How this is calculated</h3>
                </div>
                <div className="card-body">
                  <MethodExplanation forecast={forecast} />
                </div>
              </div>
            </div>
          </div>
        )}
      </PageBody>
    </>
  )
}

function MethodExplanation({ forecast }: { forecast: ForecastResult }) {
  const historyDays = forecast.history.length
  const completed = forecast.history.reduce((sum, day) => sum + day.count, 0)

  return (
    <>
      {forecast.method === 'weekday-average' ? (
        <p>
          Each day is predicted as the average number of tasks completed on
          that weekday. For example, the value for next Monday is the average
          across past Mondays.
        </p>
      ) : (
        <p>
          There are fewer than {MIN_DAYS_FOR_WEEKDAY_AVERAGE} days of history,
          which is too little to compare weekdays. Every day is predicted as
          the overall average number of tasks completed per day.
        </p>
      )}
      <p>
        Based on the last {historyDays} days up to today, in which{' '}
        {completed} {completed === 1 ? 'task was' : 'tasks were'} completed.
        Days with no completions count as zero. History starts when the first
        task was created and covers at most {HISTORY_WINDOW_DAYS} days.
      </p>
      <p className="text-secondary mb-0">
        Predictions are averages, so they are usually not whole numbers. This
        is a simple estimate with no measure of certainty.
      </p>
    </>
  )
}
