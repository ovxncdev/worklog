interface LoadingStateProps {
  label?: string
  /** Fixed height in pixels, to match the content it stands in for. */
  height?: number
}

/** Centred Tabler spinner shown while data is being fetched. */
export function LoadingState({ label = 'Loading…', height }: LoadingStateProps) {
  return (
    <div
      className="d-flex align-items-center justify-content-center text-secondary py-4"
      style={height ? { height } : undefined}
      role="status"
    >
      <span className="spinner-border spinner-border-sm me-2" aria-hidden="true" />
      {label}
    </div>
  )
}
