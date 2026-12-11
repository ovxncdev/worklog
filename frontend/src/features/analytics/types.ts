import type { TaskPriority, TaskStatus } from '../tasks/types'

/** Completions on one calendar day. `date` is local midnight of that day. */
export interface DailyCount {
  date: Date
  count: number
}

export interface StatusCount {
  status: TaskStatus
  count: number
}

export interface PriorityCount {
  priority: TaskPriority
  count: number
  /** Share of the counted tasks, 0 to 100. */
  percent: number
}

/** GET /api/stats: totals over all of the user's tasks. */
export interface Stats {
  totalTasks: number
  completedTasks: number
  /** Everything that is not done. */
  pendingTasks: number
  /** Mean creation-to-completion time in SECONDS; null with none completed. */
  averageCompletionSeconds: number | null
  /** All tasks by current status. */
  statusDistribution: StatusCount[]
}

/** GET /api/analytics: figures for a window of days ending today. */
export interface Analytics {
  days: number
  /** Tasks completed per day, by completion date; one entry per day. */
  completions: DailyCount[]
  completedCount: number
  /** Tasks created in the window; the basis of both distributions. */
  createdCount: number
  statusDistribution: StatusCount[]
  /** Highest priority first. */
  priorityDistribution: PriorityCount[]
}
