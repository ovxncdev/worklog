import { useState } from 'react'

import { PageBody } from '../components/layout/PageBody'
import { PageHeader } from '../components/layout/PageHeader'
import { QueryContent } from '../components/ui/QueryContent'
import { useAnalytics } from '../features/analytics/analyticsQueries'
import { CompletionHistoryChart } from '../features/analytics/components/CompletionHistoryChart'
import { DateRangeSelector } from '../features/analytics/components/DateRangeSelector'
import { PriorityBreakdown } from '../features/analytics/components/PriorityBreakdown'
import { StatusDonutChart } from '../features/analytics/components/StatusDonutChart'
import type { DateRangeDays } from '../features/analytics/dateRanges'

const CHART_HEIGHT = 240

const pluralTasks = (count: number) => `${count} ${count === 1 ? 'task' : 'tasks'}`

export function AnalyticsPage() {
  const [days, setDays] = useState<DateRangeDays>(30)

  /*
   * Everything on this page comes from GET /api/analytics for the chosen
   * window, counted by the backend in the browser's time zone.
   *
   * "Last N days" is today plus the N - 1 days before it.
   * - Completions are counted by completion date.
   * - Status and priority cover tasks created in the window, counted by
   *   their current status and priority.
   */
  const analytics = useAnalytics(days)
  const data = analytics.data

  const period = `the last ${days} days`
  const noneCreated = `No tasks were created in ${period}.`
  const errorTitle = 'The analytics could not be loaded.'

  return (
    <>
      <PageHeader
        title="Analytics"
        actions={<DateRangeSelector value={days} onChange={setDays} />}
      />
      <PageBody>
        <div className="row row-deck row-cards">
          <div className="col-12">
            <div className="card">
              <div className="card-header">
                <div>
                  <h3 className="card-title">Task completions</h3>
                  <p className="card-subtitle">
                    {data
                      ? `${pluralTasks(data.completedCount)} completed in ${period}, by completion date`
                      : `Completed in ${period}, by completion date`}
                  </p>
                </div>
              </div>
              <div className="card-body">
                <QueryContent
                  query={analytics}
                  errorTitle={errorTitle}
                  height={CHART_HEIGHT}
                >
                  {(result) => <CompletionHistoryChart data={result.completions} />}
                </QueryContent>
              </div>
            </div>
          </div>

          <div className="col-lg-6">
            <div className="card">
              <div className="card-header">
                <div>
                  <h3 className="card-title">Task distribution</h3>
                  <p className="card-subtitle">
                    {data
                      ? `${pluralTasks(data.createdCount)} created in ${period}, by current status`
                      : `Created in ${period}, by current status`}
                  </p>
                </div>
              </div>
              <div className="card-body">
                <QueryContent
                  query={analytics}
                  errorTitle={errorTitle}
                  height={CHART_HEIGHT}
                >
                  {(result) => (
                    <StatusDonutChart
                      data={result.statusDistribution}
                      emptyMessage={noneCreated}
                    />
                  )}
                </QueryContent>
              </div>
            </div>
          </div>

          <div className="col-lg-6">
            <div className="card">
              <div className="card-header">
                <div>
                  <h3 className="card-title">Priority breakdown</h3>
                  <p className="card-subtitle">
                    {data
                      ? `${pluralTasks(data.createdCount)} created in ${period}, by priority`
                      : `Created in ${period}, by priority`}
                  </p>
                </div>
              </div>
              <div className="card-body">
                <QueryContent query={analytics} errorTitle={errorTitle}>
                  {(result) => (
                    <PriorityBreakdown
                      data={result.priorityDistribution}
                      emptyMessage={noneCreated}
                    />
                  )}
                </QueryContent>
              </div>
            </div>
          </div>
        </div>
      </PageBody>
    </>
  )
}
