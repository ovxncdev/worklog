import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router'

import { usePageTitle } from '../components/layout/usePageTitle'
import { useAuth } from '../features/auth/authContext'
import { AuthError } from '../features/auth/authService'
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
  /** The address the service last refused as already registered. */
  const [takenEmail, setTakenEmail] = useState<string | null>(null)

  const emailError =
    validateEmail(email) ??
    (takenEmail !== null && email === takenEmail
      ? 'An account with this email address already exists.'
      : null)
  const passwordError = validateNewPassword(password)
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
      if (error instanceof AuthError && error.code === 'email_taken') {
        setTakenEmail(email)
      } else {
        setFormError('The account could not be created. Please try again.')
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
