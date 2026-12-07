import { useState } from 'react'
import type { FormEvent } from 'react'

import { Modal } from '../../../components/ui/Modal'
import { priorityOptions, statusOptions } from '../taskOptions'
import type { Task, TaskFormValues } from '../types'

const TITLE_MAX_LENGTH = 200

const emptyValues: TaskFormValues = {
  title: '',
  description: '',
  status: 'todo',
  priority: 'medium',
}

interface TaskFormModalProps {
  isOpen: boolean
  /** The task being edited, or null when creating a new task. */
  task: Task | null
  /** Changes each time the modal is opened, so the form starts fresh. */
  sessionKey: number
  onSubmit: (values: TaskFormValues) => void
  onClose: () => void
}

/** One modal for both creating and editing a task. */
export function TaskFormModal({
  isOpen,
  task,
  sessionKey,
  onSubmit,
  onClose,
}: TaskFormModalProps) {
  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title={task ? 'Edit task' : 'Create task'}
    >
      <TaskForm key={sessionKey} task={task} onSubmit={onSubmit} />
    </Modal>
  )
}

interface TaskFormProps {
  task: Task | null
  onSubmit: (values: TaskFormValues) => void
}

function TaskForm({ task, onSubmit }: TaskFormProps) {
  const [values, setValues] = useState<TaskFormValues>(
    task
      ? {
          title: task.title,
          description: task.description,
          status: task.status,
          priority: task.priority,
        }
      : emptyValues,
  )
  const [showErrors, setShowErrors] = useState(false)

  const title = values.title.trim()
  const titleError = title === '' ? 'Enter a task title.' : null

  const setField = <Field extends keyof TaskFormValues>(
    field: Field,
    value: TaskFormValues[Field],
  ) => setValues((current) => ({ ...current, [field]: value }))

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (titleError) {
      setShowErrors(true)
      return
    }
    onSubmit({ ...values, title, description: values.description.trim() })
  }

  return (
    <form onSubmit={handleSubmit} noValidate>
      <div className="modal-body">
        <div className="mb-3">
          <label className="form-label required" htmlFor="task-title">
            Task title
          </label>
          <input
            id="task-title"
            type="text"
            className={`form-control${showErrors && titleError ? ' is-invalid' : ''}`}
            maxLength={TITLE_MAX_LENGTH}
            autoComplete="off"
            value={values.title}
            onChange={(event) => setField('title', event.target.value)}
          />
          {showErrors && titleError && (
            <div className="invalid-feedback">{titleError}</div>
          )}
        </div>
        <div className="mb-3">
          <label className="form-label" htmlFor="task-description">
            Description
          </label>
          <textarea
            id="task-description"
            className="form-control"
            rows={4}
            value={values.description}
            onChange={(event) => setField('description', event.target.value)}
          />
        </div>
        <div className="row g-3">
          <div className="col-sm-6">
            <label className="form-label" htmlFor="task-status">
              Status
            </label>
            <select
              id="task-status"
              className="form-select"
              value={values.status}
              onChange={(event) =>
                setField('status', event.target.value as Task['status'])
              }
            >
              {statusOptions.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>
          <div className="col-sm-6">
            <label className="form-label" htmlFor="task-priority">
              Priority
            </label>
            <select
              id="task-priority"
              className="form-select"
              value={values.priority}
              onChange={(event) =>
                setField('priority', event.target.value as Task['priority'])
              }
            >
              {priorityOptions.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>
      <div className="modal-footer">
        <button
          type="button"
          className="btn btn-link link-secondary"
          data-bs-dismiss="modal"
        >
          Cancel
        </button>
        <button type="submit" className="btn btn-primary ms-auto">
          {task ? 'Save changes' : 'Create task'}
        </button>
      </div>
    </form>
  )
}
