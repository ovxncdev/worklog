import { useMemo } from 'react'
import { Link } from 'react-router'

import { PageBody } from '../components/layout/PageBody'
import { PageHeader } from '../components/layout/PageHeader'
import { StatCard } from '../components/ui/StatCard'
import {
  completionsByDay,
  countByStatus,
  formatDuration,
  summarizeTasks,
} from '../features/analytics/taskStats'
import { CompletionHistoryChart } from '../features/analytics/components/CompletionHistoryChart'
import { StatusDonutChart } from '../features/analytics/components/StatusDonutChart'
import { RecentTasksTable } from '../features/overview/components/RecentTasksTable'
import { sortTasks } from '../features/tasks/taskList'
import { useTasks } from '../features/tasks/tasksContext'

const HISTORY_DAYS = 30
const RECENT_TASK_COUNT = 5

const wholeNumber = new Intl.NumberFormat('en-CA')

export function OverviewPage() {
  const { tasks } = useTasks()

  // Everything below is derived from the shared task records, so it updates
  // whenever a task is created, edited, completed or deleted.
  const summary = useMemo(() => summarizeTasks(tasks), [tasks])
  const statusCounts = useMemo(() => countByStatus(tasks), [tasks])
  const history = useMemo(() => completionsByDay(tasks, HISTORY_DAYS), [tasks])
  const recentTasks = useMemo(
    () =>
      sortTasks(tasks, { key: 'createdAt', direction: 'desc' }).slice(
        0,
        RECENT_TASK_COUNT,
      ),
    [tasks],
  )

  return (
    <>
      <PageHeader title="Overview" />
      <PageBody>
        <div className="row row-deck row-cards">
          <div className="col-sm-6 col-lg-3">
            <StatCard
              label="Total tasks"
              value={wholeNumber.format(summary.total)}
            />
          </div>
          <div className="col-sm-6 col-lg-3">
            <StatCard
              label="Completed tasks"
              value={wholeNumber.format(summary.completed)}
            />
          </div>
          <div className="col-sm-6 col-lg-3">
            <StatCard
              label="Pending tasks"
              value={wholeNumber.format(summary.pending)}
            />
          </div>
          <div className="col-sm-6 col-lg-3">
            <StatCard
              label="Average completion time"
              value={
                summary.averageCompletionMs === null
                  ? '—'
                  : formatDuration(summary.averageCompletionMs)
              }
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
                <CompletionHistoryChart data={history} />
              </div>
            </div>
          </div>
          <div className="col-lg-4">
            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Tasks by status</h3>
              </div>
              <div className="card-body">
                <StatusDonutChart data={statusCounts} />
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
              <RecentTasksTable tasks={recentTasks} />
            </div>
          </div>
        </div>
      </PageBody>
    </>
  )
}
