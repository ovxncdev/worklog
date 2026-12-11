import { IconPlus } from '@tabler/icons-react'
import { useMemo, useState } from 'react'

import { PageBody } from '../components/layout/PageBody'
import { PageHeader } from '../components/layout/PageHeader'
import { ErrorState } from '../components/ui/ErrorState'
import { LoadingState } from '../components/ui/LoadingState'
import { Pagination } from '../components/ui/Pagination'
import { DeleteTaskModal } from '../features/tasks/components/DeleteTaskModal'
import { TaskFormModal } from '../features/tasks/components/TaskFormModal'
import { TaskTable } from '../features/tasks/components/TaskTable'
import { TaskToolbar } from '../features/tasks/components/TaskToolbar'
import type {
  TaskFilters,
  TaskListRequest,
  TaskSort,
  TaskSortKey,
} from '../features/tasks/taskList'
import {
  useDeleteTask,
  useSaveTask,
  useTaskList,
} from '../features/tasks/taskQueries'
import type { Task, TaskFormValues } from '../features/tasks/types'
import { describeError } from '../lib/api/errorMessage'
import { useDebouncedValue } from '../lib/useDebouncedValue'

const PAGE_SIZE = 10
/** Wait this long after the last keystroke before searching. */
const SEARCH_DEBOUNCE_MS = 300

const initialFilters: TaskFilters = { search: '', status: 'all', priority: 'all' }
const initialSort: TaskSort = { key: 'createdAt', direction: 'desc' }

interface TaskDialogState {
  isOpen: boolean
  /** Kept after closing so the content stays put while the modal fades out. */
  task: Task | null
  /** Incremented on every open so the form remounts with fresh state. */
  sessionKey: number
}

const closedDialog: TaskDialogState = { isOpen: false, task: null, sessionKey: 0 }

export function TasksPage() {
  const [filters, setFilters] = useState(initialFilters)
  const [sort, setSort] = useState(initialSort)
  const [page, setPage] = useState(1)
  const [formDialog, setFormDialog] = useState(closedDialog)
  const [deleteDialog, setDeleteDialog] = useState(closedDialog)

  // Searching, filtering, sorting and paging are all done by the server;
  // this page only describes what it wants and renders what comes back.
  const debouncedSearch = useDebouncedValue(filters.search, SEARCH_DEBOUNCE_MS)
  const request = useMemo<TaskListRequest>(
    () => ({
      filters: { ...filters, search: debouncedSearch },
      sort,
      page,
      pageSize: PAGE_SIZE,
    }),
    [filters, debouncedSearch, sort, page],
  )
  const taskList = useTaskList(request)
  const saveTask = useSaveTask()
  const deleteTask = useDeleteTask()

  const data = taskList.data
  const firstItem = data && data.total > 0 ? (data.page - 1) * data.pageSize + 1 : 0
  const lastItem = data ? firstItem + Math.max(data.items.length - 1, 0) : 0
  const isFiltered =
    debouncedSearch.trim() !== '' ||
    filters.status !== 'all' ||
    filters.priority !== 'all'

  const openDialog = (task: Task | null) => (current: TaskDialogState) => ({
    isOpen: true,
    task,
    sessionKey: current.sessionKey + 1,
  })
  const closeDialog = (current: TaskDialogState) =>
    current.isOpen ? { ...current, isOpen: false } : current

  const handleFiltersChange = (nextFilters: TaskFilters) => {
    setFilters(nextFilters)
    setPage(1)
  }

  const handleSortChange = (key: TaskSortKey) => {
    setSort((current) => ({
      key,
      direction:
        current.key === key && current.direction === 'asc' ? 'desc' : 'asc',
    }))
    setPage(1)
  }

  const openForm = (task: Task | null) => {
    saveTask.reset()
    setFormDialog(openDialog(task))
  }

  const openDelete = (task: Task) => {
    deleteTask.reset()
    setDeleteDialog(openDialog(task))
  }

  const handleFormSubmit = (values: TaskFormValues) => {
    // The modal stays open until the server confirms, so a failure can be
    // shown next to the data the user typed.
    saveTask.mutate(
      { id: formDialog.task?.id ?? null, values },
      { onSuccess: () => setFormDialog(closeDialog) },
    )
  }

  const handleDeleteConfirm = () => {
    const task = deleteDialog.task
    if (!task) return
    deleteTask.mutate(task.id, {
      onSuccess: () => {
        setDeleteDialog(closeDialog)
        // Deleting the last row of a later page would leave it empty.
        if (data && data.items.length === 1 && page > 1) {
          setPage(page - 1)
        }
      },
    })
  }

  return (
    <>
      <PageHeader
        title="Tasks"
        actions={
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => openForm(null)}
          >
            <IconPlus className="icon" aria-hidden="true" />
            Create task
          </button>
        }
      />
      <PageBody>
        <div className="card">
          <TaskToolbar filters={filters} onChange={handleFiltersChange} />
          {data ? (
            <>
              <TaskTable
                tasks={data.items}
                sort={sort}
                onSortChange={handleSortChange}
                onEdit={openForm}
                onDelete={openDelete}
                emptyMessage={
                  isFiltered
                    ? 'No tasks match the current search and filters.'
                    : 'No tasks yet. Use "Create task" to add your first one.'
                }
              />
              <div className="card-footer d-flex flex-wrap align-items-center gap-2">
                <p className="m-0 text-secondary">
                  Showing {firstItem} to {lastItem} of {data.total} tasks
                </p>
                <div className="ms-auto">
                  <Pagination
                    currentPage={data.page}
                    totalPages={Math.max(1, data.pages)}
                    onPageChange={setPage}
                  />
                </div>
              </div>
            </>
          ) : taskList.isError ? (
            <ErrorState
              title="The tasks could not be loaded."
              error={taskList.error}
              onRetry={() => void taskList.refetch()}
            />
          ) : (
            <LoadingState label="Loading tasks…" />
          )}
        </div>
      </PageBody>

      <TaskFormModal
        isOpen={formDialog.isOpen}
        task={formDialog.task}
        sessionKey={formDialog.sessionKey}
        onSubmit={handleFormSubmit}
        onClose={() => setFormDialog(closeDialog)}
        isSubmitting={saveTask.isPending}
        submitError={saveTask.isError ? describeError(saveTask.error) : null}
      />
      <DeleteTaskModal
        isOpen={deleteDialog.isOpen}
        task={deleteDialog.task}
        onConfirm={handleDeleteConfirm}
        onClose={() => setDeleteDialog(closeDialog)}
        isDeleting={deleteTask.isPending}
        deleteError={deleteTask.isError ? describeError(deleteTask.error) : null}
      />
    </>
  )
}
