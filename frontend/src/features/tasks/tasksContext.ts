import { createContext, useContext } from 'react'

import type { Task, TaskFormValues } from './types'

export interface TasksContextValue {
  tasks: Task[]
  createTask: (values: TaskFormValues) => void
  updateTask: (id: string, values: TaskFormValues) => void
  deleteTask: (id: string) => void
}

export const TasksContext = createContext<TasksContextValue | null>(null)

/** Shared task records and the operations that change them. */
export function useTasks(): TasksContextValue {
  const value = useContext(TasksContext)
  if (!value) {
    throw new Error('useTasks must be used inside <TasksProvider>.')
  }
  return value
}
