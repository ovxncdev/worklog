import { describe, expect, it } from 'vitest'

import { describeAuthError, formatWait } from './authMessages'
import { AuthError } from './authService'

describe('formatWait', () => {
  it.each([
    [900, 'in 15 minutes'],
    [840, 'in 14 minutes'],
    [61, 'in 2 minutes'],
    [60, 'in 1 minute'],
    [59, 'in 59 seconds'],
    [1, 'in 1 second'],
    [0, 'shortly'],
    [null, 'shortly'],
  ])('%s seconds -> %s', (seconds, text) => {
    expect(formatWait(seconds)).toBe(text)
  })
})

describe('describeAuthError', () => {
  it('uses one message for wrong credentials, whatever was wrong', () => {
    expect(describeAuthError(new AuthError('invalid_credentials'), 'sign-in')).toBe(
      'The email address or password is incorrect.',
    )
  })

  it('tells a rate-limited user how long to wait', () => {
    const error = new AuthError('rate_limited', { retryAfterSeconds: 840 })

    expect(describeAuthError(error, 'sign-in')).toBe(
      'Too many failed sign-in attempts. Try again in 14 minutes.',
    )
  })

  it('distinguishes an unavailable server from a network failure', () => {
    const unavailable = new AuthError('unavailable', { retryAfterSeconds: 30 })

    expect(describeAuthError(unavailable, 'sign-in')).toBe(
      'Sign-in is temporarily unavailable. Try again in 30 seconds.',
    )
    expect(describeAuthError(new AuthError('network'), 'sign-in')).toMatch(
      /could not reach the server/i,
    )
  })

  it('has a fallback for each action', () => {
    expect(describeAuthError(new Error('x'), 'sign-in')).toBe(
      'Sign-in failed. Please try again.',
    )
    expect(describeAuthError(new Error('x'), 'registration')).toBe(
      'The account could not be created. Please try again.',
    )
  })

  it('explains a taken email address', () => {
    expect(describeAuthError(new AuthError('email_taken'), 'registration')).toBe(
      'An account with this email address already exists.',
    )
  })
})
