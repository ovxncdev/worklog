import { IconEye, IconEyeOff } from '@tabler/icons-react'
import { useState } from 'react'

interface PasswordFieldProps {
  id: string
  label: string
  value: string
  onChange: (value: string) => void
  /** Validation message to show under the field, if any. */
  error: string | null
  /** "current-password" when signing in, "new-password" when registering. */
  autoComplete: 'current-password' | 'new-password'
  hint?: string
}

/** Tabler flat input group: a password input with a show/hide control. */
export function PasswordField({
  id,
  label,
  value,
  onChange,
  error,
  autoComplete,
  hint,
}: PasswordFieldProps) {
  const [isVisible, setIsVisible] = useState(false)
  const ToggleIcon = isVisible ? IconEyeOff : IconEye
  const errorId = `${id}-error`

  return (
    <div className="mb-3">
      <label className="form-label" htmlFor={id}>
        {label}
      </label>
      <div className="input-group input-group-flat">
        <input
          id={id}
          type={isVisible ? 'text' : 'password'}
          className={`form-control${error ? ' is-invalid' : ''}`}
          autoComplete={autoComplete}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? errorId : undefined}
          value={value}
          onChange={(event) => onChange(event.target.value)}
        />
        <span className="input-group-text">
          <button
            type="button"
            className="link-secondary border-0 bg-transparent p-0"
            aria-label={isVisible ? 'Hide password' : 'Show password'}
            aria-pressed={isVisible}
            onClick={() => setIsVisible((visible) => !visible)}
          >
            <ToggleIcon className="icon icon-1" aria-hidden="true" />
          </button>
        </span>
      </div>
      {error ? (
        <div className="invalid-feedback d-block" id={errorId}>
          {error}
        </div>
      ) : (
        hint && <small className="form-hint">{hint}</small>
      )}
    </div>
  )
}
