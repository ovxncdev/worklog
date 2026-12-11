import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError, NetworkError } from '../../lib/api/client'
import { jsonResponse, stubFetch } from '../../test/http'
import type { RecordedRequest } from '../../test/http'
import { apiAuthService, toAuthError } from './apiAuthService'
import { AuthError } from './authService'
import { loadSession, saveSession } from './tokenStorage'

const NOW = new Date('2026-12-07T15:00:00.000Z')
const credentials = { email: 'me@example.com', password: 'a-long-password' }
const user = {
  id: 'u1',
  email: 'me@example.com',
  is_active: true,
  created_at: '2026-11-01T10:00:00Z',
}
const token = { access_token: 'jwt-token', token_type: 'bearer', expires_in: 1800 }

/** A backend where the given credentials are the only valid ones. */
function backend(overrides: Partial<Record<string, (r: RecordedRequest) => Response>> = {}) {
  return stubFetch((request) => {
    const route = `${request.method} ${request.url}`
    if (overrides[route]) return overrides[route](request)
    if (route === 'POST /api/auth/login') return jsonResponse(token)
    if (route === 'POST /api/auth/register') return jsonResponse(user, 201)
    if (route === 'GET /api/auth/me') return jsonResponse(user)
    return jsonResponse({ detail: 'Not Found' }, 404)
  })
}

beforeEach(() => {
  vi.useFakeTimers()
  vi.setSystemTime(NOW)
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('signIn', () => {
  it('logs in, confirms the user, and returns the session', async () => {
    const requests = backend()

    const session = await apiAuthService.signIn(credentials)

    expect(requests.map((r) => `${r.method} ${r.url}`)).toEqual([
      'POST /api/auth/login',
      'GET /api/auth/me',
    ])
    expect(requests[0].body).toEqual(credentials)
    expect(requests[0].headers.Authorization).toBeUndefined()
    expect(requests[1].headers.Authorization).toBe('Bearer jwt-token')
    expect(session).toEqual({
      email: 'me@example.com',
      signedInAt: '2026-12-07T15:00:00.000Z',
      expiresAt: '2026-12-07T15:30:00.000Z',
    })
  })

  it('converts the token lifetime from seconds to milliseconds', async () => {
    backend()

    await apiAuthService.signIn(credentials)

    // expires_in is 1800 SECONDS: 30 minutes, not 1.8 seconds.
    expect(loadSession()!.expiresAt - NOW.getTime()).toBe(30 * 60 * 1000)
  })

  it('stores the token but never the password', async () => {
    backend()

    await apiAuthService.signIn(credentials)

    const raw = sessionStorage.getItem('worklog.session')!
    expect(raw).toContain('jwt-token')
    expect(raw).not.toContain(credentials.password)
    expect(raw).not.toContain(credentials.email)
    expect(localStorage.length).toBe(0)
  })

  it('reports wrong credentials and stores nothing', async () => {
    backend({
      'POST /api/auth/login': () =>
        jsonResponse({ detail: 'Incorrect email address or password.' }, 401),
    })

    await expect(apiAuthService.signIn(credentials)).rejects.toMatchObject({
      name: 'AuthError',
      code: 'invalid_credentials',
    })
    expect(sessionStorage.length).toBe(0)
  })

  it('reports rate limiting with the wait time', async () => {
    backend({
      'POST /api/auth/login': () =>
        jsonResponse({ detail: 'Too many failed sign-in attempts.' }, 429, {
          'Retry-After': '840',
        }),
    })

    await expect(apiAuthService.signIn(credentials)).rejects.toMatchObject({
      code: 'rate_limited',
      retryAfterSeconds: 840,
    })
  })

  it('reports an unavailable server (rate limiter down)', async () => {
    backend({
      'POST /api/auth/login': () =>
        jsonResponse({ detail: 'Sign-in is temporarily unavailable.' }, 503, {
          'Retry-After': '30',
        }),
    })

    await expect(apiAuthService.signIn(credentials)).rejects.toMatchObject({
      code: 'unavailable',
      retryAfterSeconds: 30,
    })
  })

  it('reports a network failure', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('offline')))

    await expect(apiAuthService.signIn(credentials)).rejects.toMatchObject({
      code: 'network',
    })
  })

  it('stores nothing if the account lookup fails after a successful login', async () => {
    backend({
      'GET /api/auth/me': () => jsonResponse({ detail: 'Not authenticated.' }, 401),
    })

    await expect(apiAuthService.signIn(credentials)).rejects.toBeInstanceOf(AuthError)
    expect(sessionStorage.length).toBe(0)
  })
})

describe('register', () => {
  it('creates the account and then signs in', async () => {
    const requests = backend()

    const session = await apiAuthService.register(credentials)

    expect(requests.map((r) => `${r.method} ${r.url}`)).toEqual([
      'POST /api/auth/register',
      'POST /api/auth/login',
      'GET /api/auth/me',
    ])
    expect(session.email).toBe('me@example.com')
    expect(loadSession()?.accessToken).toBe('jwt-token')
  })

  it('reports an email that is already registered, without signing in', async () => {
    const requests = backend({
      'POST /api/auth/register': () =>
        jsonResponse({ detail: 'An account with this email address already exists.' }, 409),
    })

    await expect(apiAuthService.register(credentials)).rejects.toMatchObject({
      code: 'email_taken',
    })
    expect(requests).toHaveLength(1)
    expect(sessionStorage.length).toBe(0)
  })

  it('maps server validation errors to their fields', async () => {
    backend({
      'POST /api/auth/register': () =>
        jsonResponse(
          {
            detail: [
              { loc: ['body', 'email'], type: 'value_error', msg: 'Not a valid email' },
              { loc: ['body', 'password'], type: 'string_too_short', msg: 'Too short' },
              { loc: ['body', 'password'], type: 'other', msg: 'Second password issue' },
            ],
          },
          422,
        ),
    })

    await expect(apiAuthService.register(credentials)).rejects.toMatchObject({
      code: 'invalid_input',
      fieldErrors: { email: 'Not a valid email', password: 'Too short' },
    })
  })
})

describe('restoreSession', () => {
  const stored = {
    accessToken: 'stored-token',
    expiresAt: NOW.getTime() + 10 * 60 * 1000,
    signedInAt: '2026-12-07T14:40:00.000Z',
  }

  it('is null with nothing stored, without calling the server', async () => {
    const requests = backend()

    await expect(apiAuthService.restoreSession()).resolves.toBeNull()
    expect(requests).toHaveLength(0)
  })

  it('resumes a stored session the server still accepts', async () => {
    saveSession(stored)
    const requests = backend()

    const session = await apiAuthService.restoreSession()

    expect(requests[0].headers.Authorization).toBe('Bearer stored-token')
    expect(session).toEqual({
      email: 'me@example.com',
      signedInAt: '2026-12-07T14:40:00.000Z',
      expiresAt: '2026-12-07T15:10:00.000Z',
    })
  })

  it('forgets a token the server rejects', async () => {
    saveSession(stored)
    backend({
      'GET /api/auth/me': () => jsonResponse({ detail: 'Not authenticated.' }, 401),
    })

    await expect(apiAuthService.restoreSession()).resolves.toBeNull()
    expect(sessionStorage.length).toBe(0)
  })

  it('keeps the token when the server simply cannot be reached', async () => {
    saveSession(stored)
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('offline')))

    await expect(apiAuthService.restoreSession()).resolves.toBeNull()
    expect(loadSession()?.accessToken).toBe('stored-token')
  })

  it('does not call the server for a token that has already expired', async () => {
    saveSession({ ...stored, expiresAt: NOW.getTime() - 1 })
    const requests = backend()

    await expect(apiAuthService.restoreSession()).resolves.toBeNull()
    expect(requests).toHaveLength(0)
    expect(sessionStorage.length).toBe(0)
  })
})

describe('signOut and getAccessToken', () => {
  it('returns the token while signed in and nothing after signing out', async () => {
    backend()
    await apiAuthService.signIn(credentials)
    expect(apiAuthService.getAccessToken()).toBe('jwt-token')

    apiAuthService.signOut()

    expect(apiAuthService.getAccessToken()).toBeNull()
    expect(sessionStorage.length).toBe(0)
  })

  it('stops returning the token once it has expired', async () => {
    backend()
    await apiAuthService.signIn(credentials)

    vi.setSystemTime(NOW.getTime() + 30 * 60 * 1000)

    expect(apiAuthService.getAccessToken()).toBeNull()
  })
})

describe('toAuthError', () => {
  it.each([
    [new ApiError(401, 'x'), 'invalid_credentials'],
    [new ApiError(409, 'x'), 'email_taken'],
    [new ApiError(429, 'x'), 'rate_limited'],
    [new ApiError(422, []), 'invalid_input'],
    [new ApiError(500, 'x'), 'unavailable'],
    [new ApiError(503, 'x'), 'unavailable'],
    [new ApiError(418, 'x'), 'unknown'],
    [new NetworkError(), 'network'],
    [new Error('anything'), 'unknown'],
  ])('maps %o to %s', (error, code) => {
    expect(toAuthError(error).code).toBe(code)
  })
})
