import { AuthError } from './authService'

/** "in 15 minutes", "in 1 minute", "in 40 seconds", or "shortly". */
export function formatWait(seconds: number | null): string {
  if (seconds === null || seconds <= 0) return 'shortly'
  if (seconds < 60) {
    const rounded = Math.ceil(seconds)
    return `in ${rounded} ${rounded === 1 ? 'second' : 'seconds'}`
  }
  const minutes = Math.ceil(seconds / 60)
  return `in ${minutes} ${minutes === 1 ? 'minute' : 'minutes'}`
}

/** The message shown above the form when signing in or registering fails. */
export function describeAuthError(
  error: unknown,
  action: 'sign-in' | 'registration',
): string {
  const code = error instanceof AuthError ? error.code : 'unknown'
  const wait = error instanceof AuthError ? error.retryAfterSeconds : null

  switch (code) {
    case 'invalid_credentials':
      return 'The email address or password is incorrect.'
    case 'rate_limited':
      return `Too many failed sign-in attempts. Try again ${formatWait(wait)}.`
    case 'unavailable':
      return action === 'sign-in'
        ? `Sign-in is temporarily unavailable. Try again ${formatWait(wait)}.`
        : 'The server had a problem. Try again shortly.'
    case 'network':
      return 'Could not reach the server. Check your connection and try again.'
    case 'invalid_input':
      return 'Check the details below and try again.'
    case 'email_taken':
      return 'An account with this email address already exists.'
    default:
      return action === 'sign-in'
        ? 'Sign-in failed. Please try again.'
        : 'The account could not be created. Please try again.'
  }
}
