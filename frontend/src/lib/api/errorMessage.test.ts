import { describe, expect, it } from 'vitest'

import { ApiError, NetworkError } from './client'
import { describeError } from './errorMessage'

describe('describeError', () => {
  it('explains a network failure', () => {
    expect(describeError(new NetworkError())).toMatch(/could not reach the server/i)
  })

  it('uses the first validation message of a 422', () => {
    const error = new ApiError(422, [
      { loc: ['body', 'title'], type: 'x', msg: 'String should have at most 200 characters' },
      { loc: ['body', 'status'], type: 'y', msg: 'Second problem' },
    ])

    expect(describeError(error)).toBe('String should have at most 200 characters')
  })

  it('never shows internal details of a server error', () => {
    const error = new ApiError(500, 'Internal server error.')

    expect(describeError(error)).toBe('The server had a problem. Try again shortly.')
  })

  it('explains a missing item and rate limiting', () => {
    expect(describeError(new ApiError(404, 'Task not found.'))).toMatch(/no longer exists/i)
    expect(describeError(new ApiError(429, 'Too many'))).toMatch(/too many requests/i)
  })

  it('falls back to a generic message for anything unexpected', () => {
    expect(describeError(new Error('boom'))).toBe('Something went wrong. Try again.')
    expect(describeError(undefined)).toBe('Something went wrong. Try again.')
  })
})
