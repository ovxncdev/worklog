import { describe, expect, it } from 'vitest'

import {
  validateEmail,
  validateExistingPassword,
  validateNewPassword,
  validatePasswordConfirmation,
} from './validation'

describe('validateEmail', () => {
  it.each(['me@example.com', '  Me@Example.COM  ', 'a.b+c@sub.example.co'])(
    'accepts %j',
    (email) => {
      expect(validateEmail(email)).toBeNull()
    },
  )

  it('asks for an address when empty', () => {
    expect(validateEmail('   ')).toBe('Enter your email address.')
  })

  it.each(['plain', 'a@b', '@example.com', 'a b@example.com', 'a@@b.co'])(
    'rejects %j',
    (email) => {
      expect(validateEmail(email)).toBe('Enter a valid email address.')
    },
  )
})

describe('password rules', () => {
  it('signing in only needs a non-empty password', () => {
    expect(validateExistingPassword('x')).toBeNull()
    expect(validateExistingPassword('')).toBe('Enter your password.')
  })

  it('a new password must be 8 to 128 characters, matching the backend', () => {
    expect(validateNewPassword('')).toBe('Enter a password.')
    expect(validateNewPassword('x'.repeat(7))).toBe('Use at least 8 characters.')
    expect(validateNewPassword('x'.repeat(8))).toBeNull()
    expect(validateNewPassword('x'.repeat(128))).toBeNull()
    expect(validateNewPassword('x'.repeat(129))).toBe('Use at most 128 characters.')
  })

  it('the confirmation must match exactly', () => {
    expect(validatePasswordConfirmation('secret-one', '')).toBe('Enter the password again.')
    expect(validatePasswordConfirmation('secret-one', 'secret-two')).toBe(
      'The passwords do not match.',
    )
    expect(validatePasswordConfirmation('secret-one', 'secret-one')).toBeNull()
  })
})
