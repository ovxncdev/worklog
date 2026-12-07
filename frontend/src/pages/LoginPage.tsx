import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router'

import { usePageTitle } from '../components/layout/usePageTitle'
import { useAuth } from '../features/auth/authContext'
import { AuthError } from '../features/auth/authService'
import { EmailField } from '../features/auth/components/EmailField'
import { PasswordField } from '../features/auth/components/PasswordField'
import {
  validateEmail,
  validateExistingPassword,
} from '../features/auth/validation'

export function LoginPage() {
  usePageTitle('Sign in')
  const { signIn, demoAccount } = useAuth()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showErrors, setShowErrors] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)

  const emailError = validateEmail(email)
  const passwordError = validateExistingPassword(password)

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setFormError(null)
    if (emailError || passwordError) {
      setShowErrors(true)
      return
    }

    setIsSubmitting(true)
    try {
      // On success the route guard leaves this page, so nothing more to do.
      await signIn({ email, password })
    } catch (error) {
      setIsSubmitting(false)
      setFormError(
        error instanceof AuthError && error.code === 'invalid_credentials'
          ? 'The email address or password is incorrect.'
          : 'Sign-in failed. Please try again.',
      )
    }
  }

  return (
    <>
      <div className="card card-md">
        <div className="card-body">
          <h2 className="h2 text-center mb-4">Sign in to your account</h2>
          {formError && (
            <div className="alert alert-danger" role="alert">
              {formError}
            </div>
          )}
          <form onSubmit={handleSubmit} noValidate>
            <EmailField
              id="login-email"
              value={email}
              onChange={setEmail}
              error={showErrors ? emailError : null}
            />
            <PasswordField
              id="login-password"
              label="Password"
              value={password}
              onChange={setPassword}
              error={showErrors ? passwordError : null}
              autoComplete="current-password"
            />
            <div className="form-footer">
              <button
                type="submit"
                className={`btn btn-primary w-100${isSubmitting ? ' btn-loading' : ''}`}
                disabled={isSubmitting}
              >
                Sign in
              </button>
            </div>
          </form>
        </div>
      </div>
      <div className="text-center text-secondary mt-3">
        Don't have an account yet? <Link to="/register">Create account</Link>
      </div>
      {demoAccount && (
        <div className="text-center text-secondary mt-3">
          Demo mode. Sign in with <strong>{demoAccount.email}</strong> and
          password <strong>{demoAccount.password}</strong>, or create an
          account.
        </div>
      )}
    </>
  )
}
