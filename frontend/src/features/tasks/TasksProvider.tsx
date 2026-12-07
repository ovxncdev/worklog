import { useCallback, useMemo, useState } from 'react'
import type { ReactNode } from 'react'

import { sampleTasks } from './sampleTasks'
import { TasksContext } from './tasksContext'
import type { TasksContextValue } from './tasksContext'
import type { Task, TaskFormValues } from './types'

interface TasksProviderProps {
  children: ReactNode
  /** Starting records. Defaults to the temporary sample data. */
  initialTasks?: Task[]
}

/**
 * Holds the task records shared by every page inside the application shell.
 *
 * Temporary for M2: the data lives in memory and resets on reload. In M4 the
 * same four members of the context will be backed by API calls, so pages
 * that use `useTasks()` should not need to change.
 */
export function TasksProvider({
  children,
  initialTasks = sampleTasks,
}: TasksProviderProps) {
  const [tasks, setTasks] = useState<Task[]>(initialTasks)

  const createTask = useCallback((values: TaskFormValues) => {
    const now = new Date().toISOString()
    setTasks((current) => [
      {
        id: crypto.randomUUID(),
        ...values,
        createdAt: now,
        completedAt: values.status === 'done' ? now : null,
      },
      ...current,
    ])
  }, [])

  const updateTask = useCallback((id: string, values: TaskFormValues) => {
    const now = new Date().toISOString()
    setTasks((current) =>
      current.map((task) =>
        task.id === id
          ? {
              ...task,
              ...values,
              // Keep the original completion date if it was already done.
              completedAt:
                values.status === 'done' ? (task.completedAt ?? now) : null,
            }
          : task,
      ),
    )
  }, [])

  const deleteTask = useCallback((id: string) => {
    setTasks((current) => current.filter((task) => task.id !== id))
  }, [])

  const value = useMemo<TasksContextValue>(
    () => ({ tasks, createTask, updateTask, deleteTask }),
    [tasks, createTask, updateTask, deleteTask],
  )

  return <TasksContext value={value}>{children}</TasksContext>
}
