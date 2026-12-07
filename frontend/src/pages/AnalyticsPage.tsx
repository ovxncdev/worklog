import { useMemo, useState } from 'react'

import { PageBody } from '../components/layout/PageBody'
import { PageHeader } from '../components/layout/PageHeader'
import { CompletionHistoryChart } from '../features/analytics/components/CompletionHistoryChart'
import { DateRangeSelector } from '../features/analytics/components/DateRangeSelector'
import { PriorityBreakdown } from '../features/analytics/components/PriorityBreakdown'
import { StatusDonutChart } from '../features/analytics/components/StatusDonutChart'
import type { DateRangeDays } from '../features/analytics/dateRanges'
import {
  completionsByDay,
  countByPriority,
  countByStatus,
  lastDaysRange,
  tasksCreatedIn,
} from '../features/analytics/taskStats'
import { useTasks } from '../features/tasks/tasksContext'

const pluralTasks = (count: number) => `${count} ${count === 1 ? 'task' : 'tasks'}`

export function AnalyticsPage() {
  const { tasks } = useTasks()
  const [days, setDays] = useState<DateRangeDays>(30)

  /*
   * Date semantics (see lastDaysRange): "last N days" is today plus the
   * N - 1 days before it, as whole days in the browser's time zone.
   *
   * - Completions are counted by completion date.
   * - Status and priority cover tasks created in the range, counted by
   *   their current status and priority.
   */
  const stats = useMemo(() => {
    const createdInRange = tasksCreatedIn(tasks, lastDaysRange(days))
    const completions = completionsByDay(tasks, days)
    return {
      completions,
      completedCount: completions.reduce((sum, day) => sum + day.count, 0),
      createdCount: createdInRange.length,
      statusCounts: countByStatus(createdInRange),
      priorityCounts: countByPriority(createdInRange),
    }
  }, [tasks, days])

  const period = `the last ${days} days`
  const noneCreated = `No tasks were created in ${period}.`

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
                    {pluralTasks(stats.completedCount)} completed in {period},
                    by completion date
                  </p>
                </div>
              </div>
              <div className="card-body">
                <CompletionHistoryChart data={stats.completions} />
              </div>
            </div>
          </div>

          <div className="col-lg-6">
            <div className="card">
              <div className="card-header">
                <div>
                  <h3 className="card-title">Task distribution</h3>
                  <p className="card-subtitle">
                    {pluralTasks(stats.createdCount)} created in {period}, by
                    current status
                  </p>
                </div>
              </div>
              <div className="card-body">
                <StatusDonutChart
                  data={stats.statusCounts}
                  emptyMessage={noneCreated}
                />
              </div>
            </div>
          </div>

          <div className="col-lg-6">
            <div className="card">
              <div className="card-header">
                <div>
                  <h3 className="card-title">Priority breakdown</h3>
                  <p className="card-subtitle">
                    {pluralTasks(stats.createdCount)} created in {period}, by
                    priority
                  </p>
                </div>
              </div>
              <div className="card-body">
                <PriorityBreakdown
                  data={stats.priorityCounts}
                  emptyMessage={noneCreated}
                />
              </div>
            </div>
          </div>
        </div>
      </PageBody>
    </>
  )
}
