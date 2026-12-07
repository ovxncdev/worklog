import { TaskStatusLabel } from '../../tasks/components/TaskStatusLabel'
import { formatDate } from '../../tasks/formatDate'
import { priorityLabels } from '../../tasks/taskOptions'
import type { Task } from '../../tasks/types'

interface RecentTasksTableProps {
  tasks: Task[]
}

/** Read-only table of the most recently created tasks. */
export function RecentTasksTable({ tasks }: RecentTasksTableProps) {
  if (tasks.length === 0) {
    return <div className="card-body text-secondary">No tasks yet.</div>
  }

  return (
    <div className="table-responsive">
      <table className="table table-vcenter card-table">
        <thead>
          <tr>
            <th>Task title</th>
            <th>Status</th>
            <th>Priority</th>
            <th>Created</th>
          </tr>
        </thead>
        <tbody>
          {tasks.map((task) => (
            <tr key={task.id}>
              <td>{task.title}</td>
              <td className="text-nowrap">
                <TaskStatusLabel status={task.status} />
              </td>
              <td className="text-nowrap">{priorityLabels[task.priority]}</td>
              <td className="text-nowrap text-secondary">
                {formatDate(task.createdAt)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
