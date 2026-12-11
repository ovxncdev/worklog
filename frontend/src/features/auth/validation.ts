/*
 * Client-side form checks, for immediate feedback. They mirror the rules
 * the backend enforces (email format, password length 8 to 128); the
 * backend remains the authority and its errors are shown as well.
 */

export const PASSWORD_MIN_LENGTH = 8
/** The backend refuses longer passwords, to bound the cost of hashing. */
export const PASSWORD_MAX_LENGTH = 128

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export function validateEmail(email: string): string | null {
  const value = email.trim()
  if (value === '') return 'Enter your email address.'
  if (!EMAIL_PATTERN.test(value)) return 'Enter a valid email address.'
  return null
}

/** For signing in: any non-empty password may be submitted. */
export function validateExistingPassword(password: string): string | null {
  return password === '' ? 'Enter your password.' : null
}

/** For registration: the password must meet the minimum length. */
export function validateNewPassword(password: string): string | null {
  if (password === '') return 'Enter a password.'
  if (password.length < PASSWORD_MIN_LENGTH) {
    return `Use at least ${PASSWORD_MIN_LENGTH} characters.`
  }
  if (password.length > PASSWORD_MAX_LENGTH) {
    return `Use at most ${PASSWORD_MAX_LENGTH} characters.`
  }
  return null
}

export function validatePasswordConfirmation(
  password: string,
  confirmation: string,
): string | null {
  if (confirmation === '') return 'Enter the password again.'
  if (confirmation !== password) return 'The passwords do not match.'
  return null
}
