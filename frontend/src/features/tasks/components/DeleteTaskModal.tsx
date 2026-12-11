import { Modal } from '../../../components/ui/Modal'
import type { Task } from '../types'

interface DeleteTaskModalProps {
  isOpen: boolean
  /** The task awaiting confirmation. Kept while the modal fades out. */
  task: Task | null
  onConfirm: () => void
  onClose: () => void
  /** True while the delete request is in flight. */
  isDeleting: boolean
  /** Why the last delete failed, if it did. */
  deleteError: string | null
}

/** Confirmation dialog shown before a task is deleted. */
export function DeleteTaskModal({
  isOpen,
  task,
  onConfirm,
  onClose,
  isDeleting,
  deleteError,
}: DeleteTaskModalProps) {
  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Delete task" size="sm">
      <div className="modal-body">
        {deleteError && (
          <div className="alert alert-danger" role="alert">
            {deleteError}
          </div>
        )}
        <div>
          Delete <strong>{task?.title}</strong>?
        </div>
        <div className="text-secondary mt-1">This cannot be undone.</div>
      </div>
      <div className="modal-footer">
        <button
          type="button"
          className="btn btn-link link-secondary"
          data-bs-dismiss="modal"
        >
          Cancel
        </button>
        <button
          type="button"
          className={`btn btn-danger ms-auto${isDeleting ? ' btn-loading' : ''}`}
          disabled={isDeleting}
          onClick={onConfirm}
        >
          Delete task
        </button>
      </div>
    </Modal>
  )
}
