import { describeError } from '../../lib/api/errorMessage'

interface ErrorStateProps {
  /** What failed, e.g. "The tasks could not be loaded." */
  title: string
  error: unknown
  onRetry: () => void
  /** Fixed height in pixels, to match the content it stands in for. */
  height?: number
}

/** Shown in place of content that failed to load, with a way to retry. */
export function ErrorState({ title, error, onRetry, height }: ErrorStateProps) {
  return (
    <div
      className="d-flex flex-column align-items-center justify-content-center text-center py-4"
      style={height ? { height } : undefined}
      role="alert"
    >
      <div>{title}</div>
      <div className="text-secondary mb-3">{describeError(error)}</div>
      <button type="button" className="btn btn-sm" onClick={onRetry}>
        Try again
      </button>
    </div>
  )
}
