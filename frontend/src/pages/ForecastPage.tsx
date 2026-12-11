import { PageBody } from '../components/layout/PageBody'
import { PageHeader } from '../components/layout/PageHeader'
import { ErrorState } from '../components/ui/ErrorState'
import { LoadingState } from '../components/ui/LoadingState'
import { StatCard } from '../components/ui/StatCard'
import { ForecastChart } from '../features/forecast/components/ForecastChart'
import { ForecastTable } from '../features/forecast/components/ForecastTable'
import { useForecast } from '../features/forecast/forecastQueries'
import { formatPrediction } from '../features/forecast/formatPrediction'
import type { Forecast } from '../features/forecast/types'

/** How many days of actual completions the chart shows, ending today. */
const CHART_ACTUAL_DAYS = 21

const pluralDays = (count: number) => `${count} ${count === 1 ? 'day' : 'days'}`

export function ForecastPage() {
  // The forecast is calculated entirely by the backend. This page only
  // lays out what GET /api/forecast returns.
  const query = useForecast()
  const forecast = query.data

  return (
    <>
      <PageHeader title="Forecast" />
      <PageBody>
        {!forecast ? (
          <div className="card">
            {query.isError ? (
              <ErrorState
                title="The forecast could not be loaded."
                error={query.error}
                onRetry={() => void query.refetch()}
              />
            ) : (
              <LoadingState label="Loading forecast…" />
            )}
          </div>
        ) : forecast.method === 'insufficient_history' ||
          forecast.predictedTotal === null ||
          forecast.dailyAverage === null ? (
          <div className="card">
            <div className="empty">
              <p className="empty-title">Not enough history to forecast</p>
              <p className="empty-subtitle text-secondary">
                A forecast needs at least {pluralDays(forecast.minHistoryDays)}{' '}
                of complete history since your first task was created.{' '}
                {forecast.historyDays === 0
                  ? 'There is no complete day of history yet.'
                  : `So far there ${forecast.historyDays === 1 ? 'is 1 day' : `are ${forecast.historyDays} days`}.`}
              </p>
            </div>
          </div>
        ) : (
          <div className="row row-deck row-cards">
            <div className="col-sm-6">
              <StatCard
                label={`Expected completions, next ${forecast.predictions.length} days`}
                value={formatPrediction(forecast.predictedTotal)}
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
                      {forecast.predictions.length} days predicted
                    </p>
                  </div>
                </div>
                <div className="card-body">
                  <ForecastChart
                    history={[
                      ...forecast.history.slice(-(CHART_ACTUAL_DAYS - 1)),
                      forecast.today,
                    ]}
                    forecast={forecast.predictions}
                  />
                </div>
              </div>
            </div>

            <div className="col-lg-7">
              <div className="card">
                <div className="card-header">
                  <h3 className="card-title">Daily predictions</h3>
                </div>
                <ForecastTable days={forecast.predictions} />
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

function MethodExplanation({ forecast }: { forecast: Forecast }) {
  const completed = forecast.history.reduce((sum, day) => sum + day.count, 0)

  return (
    <>
      {forecast.method === 'weekday_average' ? (
        <p>
          Each day is predicted as the average number of tasks completed on
          that weekday. For example, the value for next Monday is the average
          across past Mondays.
        </p>
      ) : (
        <p>
          There is less than two weeks of history, which is too little to
          compare weekdays. Every day is predicted as the overall average
          number of tasks completed per day.
        </p>
      )}
      <p>
        Based on the last {pluralDays(forecast.historyDays)} up to yesterday,
        in which {completed} {completed === 1 ? 'task was' : 'tasks were'}{' '}
        completed. Today is left out because it is not over yet. Days with no
        completions count as zero. History starts when the first task was
        created and covers at most {forecast.maxHistoryDays} days.
      </p>
      <p className="text-secondary mb-0">
        Predictions are averages, so they are usually not whole numbers. This
        is a simple estimate with no measure of certainty.
      </p>
    </>
  )
}
