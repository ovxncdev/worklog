import { Link } from 'react-router'

import { PageBody } from '../components/layout/PageBody'
import { PageHeader } from '../components/layout/PageHeader'
import { QueryContent } from '../components/ui/QueryContent'
import { StatCard } from '../components/ui/StatCard'
import { useAnalytics, useStats } from '../features/analytics/analyticsQueries'
import { CompletionHistoryChart } from '../features/analytics/components/CompletionHistoryChart'
import { StatusDonutChart } from '../features/analytics/components/StatusDonutChart'
import { formatDurationSeconds } from '../features/analytics/formatDuration'
import { RecentTasksTable } from '../features/overview/components/RecentTasksTable'
import type { TaskListRequest } from '../features/tasks/taskList'
import { useTaskList } from '../features/tasks/taskQueries'
import { describeError } from '../lib/api/errorMessage'

const HISTORY_DAYS = 30
const CHART_HEIGHT = 240

const recentTasksRequest: TaskListRequest = {
  filters: { search: '', status: 'all', priority: 'all' },
  sort: { key: 'createdAt', direction: 'desc' },
  page: 1,
  pageSize: 5,
}

const wholeNumber = new Intl.NumberFormat('en-CA')
const NO_VALUE = '—'

export function OverviewPage() {
  // Three independent requests. Each card shows its own loading and error
  // state, so one slow or failed request does not blank the whole page.
  // All of them are refetched after any task is created, changed or deleted.
  const stats = useStats()
  const analytics = useAnalytics(HISTORY_DAYS)
  const recentTasks = useTaskList(recentTasksRequest)

  const summary = stats.data
  const isStatsLoading = stats.isPending
  const count = (value: number | undefined) =>
    value === undefined ? NO_VALUE : wholeNumber.format(value)

  return (
    <>
      <PageHeader title="Overview" />
      <PageBody>
        {stats.isError && !summary && (
          <div className="alert alert-danger d-flex align-items-center" role="alert">
            <div>
              The statistics could not be loaded. {describeError(stats.error)}
            </div>
            <button
              type="button"
              className="btn btn-sm ms-auto"
              onClick={() => void stats.refetch()}
            >
              Try again
            </button>
          </div>
        )}
        <div className="row row-deck row-cards">
          <div className="col-sm-6 col-lg-3">
            <StatCard
              label="Total tasks"
              value={count(summary?.totalTasks)}
              isLoading={isStatsLoading}
            />
          </div>
          <div className="col-sm-6 col-lg-3">
            <StatCard
              label="Completed tasks"
              value={count(summary?.completedTasks)}
              isLoading={isStatsLoading}
            />
          </div>
          <div className="col-sm-6 col-lg-3">
            <StatCard
              label="Pending tasks"
              value={count(summary?.pendingTasks)}
              isLoading={isStatsLoading}
            />
          </div>
          <div className="col-sm-6 col-lg-3">
            <StatCard
              label="Average completion time"
              value={
                summary?.averageCompletionSeconds == null
                  ? NO_VALUE
                  : formatDurationSeconds(summary.averageCompletionSeconds)
              }
              isLoading={isStatsLoading}
            />
          </div>

          <div className="col-lg-8">
            <div className="card">
              <div className="card-header">
                <div>
                  <h3 className="card-title">Task completions</h3>
                  <p className="card-subtitle">
                    Tasks completed per day, last {HISTORY_DAYS} days
                  </p>
                </div>
              </div>
              <div className="card-body">
                <QueryContent
                  query={analytics}
                  errorTitle="The chart could not be loaded."
                  height={CHART_HEIGHT}
                >
                  {(data) => <CompletionHistoryChart data={data.completions} />}
                </QueryContent>
              </div>
            </div>
          </div>
          <div className="col-lg-4">
            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Tasks by status</h3>
              </div>
              <div className="card-body">
                <QueryContent
                  query={stats}
                  errorTitle="The chart could not be loaded."
                  height={CHART_HEIGHT}
                >
                  {(data) => <StatusDonutChart data={data.statusDistribution} />}
                </QueryContent>
              </div>
            </div>
          </div>

          <div className="col-12">
            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Recent tasks</h3>
                <div className="card-actions">
                  <Link to="/tasks">View all tasks</Link>
                </div>
              </div>
              <QueryContent
                query={recentTasks}
                errorTitle="The recent tasks could not be loaded."
              >
                {(data) => <RecentTasksTable tasks={data.items} />}
              </QueryContent>
            </div>
          </div>
        </div>
      </PageBody>
    </>
  )
}
