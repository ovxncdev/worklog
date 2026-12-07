import { IconPlus } from '@tabler/icons-react'
import { useMemo, useState } from 'react'

import { PageBody } from '../components/layout/PageBody'
import { PageHeader } from '../components/layout/PageHeader'
import { Pagination } from '../components/ui/Pagination'
import { DeleteTaskModal } from '../features/tasks/components/DeleteTaskModal'
import { TaskFormModal } from '../features/tasks/components/TaskFormModal'
import { TaskTable } from '../features/tasks/components/TaskTable'
import { TaskToolbar } from '../features/tasks/components/TaskToolbar'
import { filterTasks, paginate, sortTasks } from '../features/tasks/taskList'
import { useTasks } from '../features/tasks/tasksContext'
import type {
  TaskFilters,
  TaskSort,
  TaskSortKey,
} from '../features/tasks/taskList'
import type { Task, TaskFormValues } from '../features/tasks/types'

const PAGE_SIZE = 10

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
  const { tasks, createTask, updateTask, deleteTask } = useTasks()
  const [filters, setFilters] = useState(initialFilters)
  const [sort, setSort] = useState(initialSort)
  const [page, setPage] = useState(1)
  const [formDialog, setFormDialog] = useState(closedDialog)
  const [deleteDialog, setDeleteDialog] = useState(closedDialog)

  const visibleTasks = useMemo(
    () => sortTasks(filterTasks(tasks, filters), sort),
    [tasks, filters, sort],
  )
  const pageData = paginate(visibleTasks, page, PAGE_SIZE)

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

  const handleFormSubmit = (values: TaskFormValues) => {
    if (formDialog.task) {
      updateTask(formDialog.task.id, values)
    } else {
      createTask(values)
    }
    setFormDialog(closeDialog)
  }

  const handleDeleteConfirm = () => {
    if (deleteDialog.task) {
      deleteTask(deleteDialog.task.id)
    }
    setDeleteDialog(closeDialog)
  }

  return (
    <>
      <PageHeader
        title="Tasks"
        actions={
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => setFormDialog(openDialog(null))}
          >
            <IconPlus className="icon" aria-hidden="true" />
            Create task
          </button>
        }
      />
      <PageBody>
        <div className="card">
          <TaskToolbar filters={filters} onChange={handleFiltersChange} />
          <TaskTable
            tasks={pageData.items}
            sort={sort}
            onSortChange={handleSortChange}
            onEdit={(task) => setFormDialog(openDialog(task))}
            onDelete={(task) => setDeleteDialog(openDialog(task))}
          />
          <div className="card-footer d-flex flex-wrap align-items-center gap-2">
            <p className="m-0 text-secondary">
              Showing {pageData.firstItem} to {pageData.lastItem} of{' '}
              {visibleTasks.length} tasks
            </p>
            <div className="ms-auto">
              <Pagination
                currentPage={pageData.currentPage}
                totalPages={pageData.totalPages}
                onPageChange={setPage}
              />
            </div>
          </div>
        </div>
      </PageBody>

      <TaskFormModal
        isOpen={formDialog.isOpen}
        task={formDialog.task}
        sessionKey={formDialog.sessionKey}
        onSubmit={handleFormSubmit}
        onClose={() => setFormDialog(closeDialog)}
      />
      <DeleteTaskModal
        isOpen={deleteDialog.isOpen}
        task={deleteDialog.task}
        onConfirm={handleDeleteConfirm}
        onClose={() => setDeleteDialog(closeDialog)}
      />
    </>
  )
}
