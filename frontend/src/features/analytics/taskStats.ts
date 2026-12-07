import { priorityOptions, statusOptions } from '../tasks/taskOptions'
import type { Task, TaskPriority, TaskStatus } from '../tasks/types'

/*
 * Statistics derived from task records.
 *
 * Temporary home for M2: these are computed in the browser from the shared
 * sample data. In M4 the backend's analytics module becomes the source.
 */

const MS_PER_HOUR = 60 * 60 * 1000
const MS_PER_DAY = 24 * MS_PER_HOUR

export interface TaskSummary {
  total: number
  completed: number
  /** Every task that is not done: "To do" plus "In progress". */
  pending: number
  /** Mean time from creation to completion, or null with no completed tasks. */
  averageCompletionMs: number | null
}

export function summarizeTasks(tasks: Task[]): TaskSummary {
  let completed = 0
  let completionMsTotal = 0

  for (const task of tasks) {
    if (task.status === 'done' && task.completedAt) {
      completed += 1
      completionMsTotal += Date.parse(task.completedAt) - Date.parse(task.createdAt)
    }
  }

  return {
    total: tasks.length,
    completed,
    pending: tasks.length - completed,
    averageCompletionMs: completed > 0 ? completionMsTotal / completed : null,
  }
}

export interface StatusCount {
  status: TaskStatus
  count: number
}

/** Task counts per status, in workflow order. */
export function countByStatus(tasks: Task[]): StatusCount[] {
  return statusOptions.map(({ value }) => ({
    status: value,
    count: tasks.filter((task) => task.status === value).length,
  }))
}

export interface PriorityCount {
  priority: TaskPriority
  count: number
  /** Share of all counted tasks, 0 to 100. Zero when there are no tasks. */
  percent: number
}

/** Task counts per priority, highest priority first. */
export function countByPriority(tasks: Task[]): PriorityCount[] {
  return [...priorityOptions].reverse().map(({ value }) => {
    const count = tasks.filter((task) => task.priority === value).length
    return {
      priority: value,
      count,
      percent: tasks.length > 0 ? (count / tasks.length) * 100 : 0,
    }
  })
}

/** Local midnight at the start of the day `offset` days from `date`. */
export function startOfDay(date: Date, offset = 0): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate() + offset)
}

/**
 * A range of whole local calendar days.
 *
 * "Last N days" means today plus the N - 1 days before it, in the browser's
 * time zone: `start` is local midnight N - 1 days ago and `end` is local
 * midnight tomorrow. A timestamp is in range when start <= t < end.
 */
export interface DateRange {
  days: number
  start: Date
  end: Date
}

export function lastDaysRange(days: number, today: Date = new Date()): DateRange {
  return {
    days,
    start: startOfDay(today, -(days - 1)),
    end: startOfDay(today, 1),
  }
}

export function isInRange(isoTimestamp: string, range: DateRange): boolean {
  const time = Date.parse(isoTimestamp)
  return time >= range.start.getTime() && time < range.end.getTime()
}

/** Tasks whose creation date falls inside the range. */
export function tasksCreatedIn(tasks: Task[], range: DateRange): Task[] {
  return tasks.filter((task) => isInRange(task.createdAt, range))
}

export interface DailyCount {
  /** Local midnight at the start of the day. */
  date: Date
  count: number
}

const dayKey = (date: Date) =>
  `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`

/**
 * Tasks completed on each of the last `days` local calendar days, oldest
 * first and ending today. Days with no completions are included as zero.
 */
export function completionsByDay(
  tasks: Task[],
  days: number,
  today: Date = new Date(),
): DailyCount[] {
  const counts = new Map<string, number>()
  for (const task of tasks) {
    if (task.status === 'done' && task.completedAt) {
      const key = dayKey(new Date(task.completedAt))
      counts.set(key, (counts.get(key) ?? 0) + 1)
    }
  }

  return Array.from({ length: days }, (_, index) => {
    const date = startOfDay(today, -(days - 1 - index))
    return { date, count: counts.get(dayKey(date)) ?? 0 }
  })
}

const oneDecimal = new Intl.NumberFormat('en-CA', { maximumFractionDigits: 1 })

/** Formats a duration in the largest sensible unit, e.g. "3.4 days". */
export function formatDuration(ms: number): string {
  if (ms < MS_PER_HOUR) {
    const minutes = Math.max(1, Math.round(ms / 60_000))
    return `${minutes} min`
  }
  if (ms < MS_PER_DAY) {
    const hours = oneDecimal.format(ms / MS_PER_HOUR)
    return `${hours} ${hours === '1' ? 'hour' : 'hours'}`
  }
  const days = oneDecimal.format(ms / MS_PER_DAY)
  return `${days} ${days === '1' ? 'day' : 'days'}`
}
