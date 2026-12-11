import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'

import { invalidateTaskData, queryKeys } from '../../lib/queryClient'
import type { TaskListRequest } from './taskList'
import { createTask, deleteTask, fetchTasks, updateTask } from './tasksApi'
import type { TaskFormValues } from './types'

/** One page of the signed-in user's tasks, for the given request. */
export function useTaskList(request: TaskListRequest) {
  return useQuery({
    queryKey: [...queryKeys.tasks, 'list', request],
    queryFn: () => fetchTasks(request),
    // While the next page or a new search loads, keep showing the current
    // rows instead of flashing an empty table.
    placeholderData: keepPreviousData,
  })
}

/*
 * Mutations. Each one, on success, marks every task-derived query stale
 * (task lists, statistics, analytics, forecast), so whichever page is shown
 * next is refetched from the server rather than patched locally.
 */

export function useSaveTask() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, values }: { id: string | null; values: TaskFormValues }) =>
      id === null ? createTask(values) : updateTask(id, values),
    onSuccess: () => invalidateTaskData(queryClient),
  })
}

export function useDeleteTask() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => deleteTask(id),
    onSuccess: () => invalidateTaskData(queryClient),
  })
}
