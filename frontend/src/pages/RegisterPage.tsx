import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router'

import { usePageTitle } from '../components/layout/usePageTitle'
import { useAuth } from '../features/auth/authContext'
import { describeAuthError } from '../features/auth/authMessages'
import { AuthError } from '../features/auth/authService'
import type { AuthField } from '../features/auth/authService'
import { EmailField } from '../features/auth/components/EmailField'
import { PasswordField } from '../features/auth/components/PasswordField'
import {
  PASSWORD_MIN_LENGTH,
  validateEmail,
  validateNewPassword,
  validatePasswordConfirmation,
} from '../features/auth/validation'

export function RegisterPage() {
  usePageTitle('Create account')
  const { register } = useAuth()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [showErrors, setShowErrors] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  /**
   * What the server refused on the last attempt, and for which values. A
   * message is shown under a field only until that field is edited.
   */
  const [rejected, setRejected] = useState<{
    values: Record<AuthField, string>
    errors: Partial<Record<AuthField, string>>
  } | null>(null)

  const serverError = (field: AuthField, value: string) =>
    rejected && rejected.values[field] === value
      ? (rejected.errors[field] ?? null)
      : null

  const emailError = validateEmail(email) ?? serverError('email', email)
  const passwordError =
    validateNewPassword(password) ?? serverError('password', password)
  const confirmationError = validatePasswordConfirmation(password, confirmation)

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setFormError(null)
    setShowErrors(true)
    if (emailError || passwordError || confirmationError) {
      return
    }

    setIsSubmitting(true)
    try {
      // On success the route guard leaves this page, so nothing more to do.
      await register({ email, password })
    } catch (error) {
      setIsSubmitting(false)
      const values = { email, password }
      if (error instanceof AuthError && error.code === 'email_taken') {
        setRejected({
          values,
          errors: { email: describeAuthError(error, 'registration') },
        })
      } else if (
        error instanceof AuthError &&
        error.code === 'invalid_input' &&
        Object.keys(error.fieldErrors).length > 0
      ) {
        setRejected({ values, errors: error.fieldErrors })
      } else {
        setFormError(describeAuthError(error, 'registration'))
      }
    }
  }

  return (
    <>
      <div className="card card-md">
        <div className="card-body">
          <h2 className="h2 text-center mb-4">Create your account</h2>
          {formError && (
            <div className="alert alert-danger" role="alert">
              {formError}
            </div>
          )}
          <form onSubmit={handleSubmit} noValidate>
            <EmailField
              id="register-email"
              value={email}
              onChange={setEmail}
              error={showErrors ? emailError : null}
            />
            <PasswordField
              id="register-password"
              label="Password"
              value={password}
              onChange={setPassword}
              error={showErrors ? passwordError : null}
              autoComplete="new-password"
              hint={`At least ${PASSWORD_MIN_LENGTH} characters.`}
            />
            <PasswordField
              id="register-password-confirmation"
              label="Confirm password"
              value={confirmation}
              onChange={setConfirmation}
              error={showErrors ? confirmationError : null}
              autoComplete="new-password"
            />
            <div className="form-footer">
              <button
                type="submit"
                className={`btn btn-primary w-100${isSubmitting ? ' btn-loading' : ''}`}
                disabled={isSubmitting}
              >
                Create account
              </button>
            </div>
          </form>
        </div>
      </div>
      <div className="text-center text-secondary mt-3">
        Already have an account? <Link to="/login">Sign in</Link>
      </div>
    </>
  )
}
