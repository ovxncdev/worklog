/** The same three values the API and the database use. */
export type TaskStatus = 'todo' | 'in-progress' | 'done'

export type TaskPriority = 'low' | 'medium' | 'high'

export interface Task {
  id: string
  title: string
  /** Empty string when the task has no description. */
  description: string
  status: TaskStatus
  priority: TaskPriority
  /** ISO 8601 timestamps, set by the server. */
  createdAt: string
  updatedAt: string
  /** Set by the server while the status is "done"; otherwise null. */
  completedAt: string | null
}

/** The fields a user can edit. Everything else is managed by the server. */
export type TaskFormValues = Pick<
  Task,
  'title' | 'description' | 'status' | 'priority'
>
