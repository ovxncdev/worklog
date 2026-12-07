interface EmailFieldProps {
  id: string
  value: string
  onChange: (value: string) => void
  /** Validation message to show under the field, if any. */
  error: string | null
}

export function EmailField({ id, value, onChange, error }: EmailFieldProps) {
  const errorId = `${id}-error`

  return (
    <div className="mb-3">
      <label className="form-label" htmlFor={id}>
        Email address
      </label>
      <input
        id={id}
        type="email"
        className={`form-control${error ? ' is-invalid' : ''}`}
        placeholder="you@example.com"
        autoComplete="email"
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errorId : undefined}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
      {error && (
        <div className="invalid-feedback" id={errorId}>
          {error}
        </div>
      )}
    </div>
  )
}
