export type TaskStatus = 'todo' | 'in_progress' | 'done'

export type TaskPriority = 'low' | 'medium' | 'high'

export interface Task {
  id: string
  title: string
  description: string
  status: TaskStatus
  priority: TaskPriority
  /** ISO 8601 timestamp, set once when the task is created. */
  createdAt: string
  /** ISO 8601 timestamp, set while the status is "done"; otherwise null. */
  completedAt: string | null
}

/** The fields a user can edit. Dates are managed automatically. */
export type TaskFormValues = Pick<
  Task,
  'title' | 'description' | 'status' | 'priority'
>
