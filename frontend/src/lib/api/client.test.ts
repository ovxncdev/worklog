import { afterEach, describe, expect, it, vi } from 'vitest'

import { jsonResponse, stubFetch } from '../../test/http'
import {
  ApiError,
  NetworkError,
  apiRequest,
  setAccessTokenProvider,
  setUnauthorizedHandler,
} from './client'

afterEach(() => {
  setAccessTokenProvider(() => null)
  setUnauthorizedHandler(() => {})
  vi.unstubAllGlobals()
})

describe('requests', () => {
  it('calls the same-origin /api path and returns the JSON body', async () => {
    const requests = stubFetch(() => jsonResponse({ ok: true }))

    const result = await apiRequest<{ ok: boolean }>('/stats')

    expect(result).toEqual({ ok: true })
    expect(requests[0].url).toBe('/api/stats')
    expect(requests[0].method).toBe('GET')
  })

  it('builds the query string and leaves out empty values', async () => {
    const requests = stubFetch(() => jsonResponse({}))

    await apiRequest('/tasks', {
      query: { search: 'a b', status: '', priority: undefined, page: 2, tz: null },
    })

    expect(requests[0].url).toBe('/api/tasks?search=a+b&page=2')
  })

  it('encodes values such as time zone names', async () => {
    const requests = stubFetch(() => jsonResponse({}))

    await apiRequest('/forecast', { query: { tz: 'America/Toronto' } })

    expect(requests[0].url).toBe('/api/forecast?tz=America%2FToronto')
  })

  it('sends a body as JSON', async () => {
    const requests = stubFetch(() => jsonResponse({}, 201))

    await apiRequest('/tasks', { method: 'POST', body: { title: 'T' } })

    expect(requests[0].method).toBe('POST')
    expect(requests[0].headers['Content-Type']).toBe('application/json')
    expect(requests[0].body).toEqual({ title: 'T' })
  })

  it('returns undefined for 204 No Content', async () => {
    stubFetch(() => new Response(null, { status: 204 }))

    await expect(apiRequest('/tasks/1', { method: 'DELETE' })).resolves.toBeUndefined()
  })
})

describe('access token', () => {
  it('is attached as a Bearer header when there is one', async () => {
    setAccessTokenProvider(() => 'token-123')
    const requests = stubFetch(() => jsonResponse({}))

    await apiRequest('/tasks')

    expect(requests[0].headers.Authorization).toBe('Bearer token-123')
  })

  it('is not attached when signed out', async () => {
    const requests = stubFetch(() => jsonResponse({}))

    await apiRequest('/tasks')

    expect(requests[0].headers.Authorization).toBeUndefined()
  })

  it('is not attached to unauthenticated endpoints such as login', async () => {
    setAccessTokenProvider(() => 'token-123')
    const requests = stubFetch(() => jsonResponse({}))

    await apiRequest('/auth/login', {
      method: 'POST',
      body: {},
      authenticated: false,
    })

    expect(requests[0].headers.Authorization).toBeUndefined()
  })
})

describe('errors', () => {
  it('turns an error response into an ApiError with the server detail', async () => {
    stubFetch(() => jsonResponse({ detail: 'Task not found.' }, 404))

    const error = await apiRequest('/tasks/x').catch((e: unknown) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 404, detail: 'Task not found.', issues: [] })
  })

  it('exposes the per-field issues of a 422', async () => {
    const issues = [
      { loc: ['body', 'title'], type: 'string_too_long', msg: 'Too long' },
    ]
    stubFetch(() => jsonResponse({ detail: issues }, 422))

    const error = (await apiRequest('/tasks', { method: 'POST', body: {} }).catch(
      (e: unknown) => e,
    )) as ApiError

    expect(error.status).toBe(422)
    expect(error.issues).toEqual(issues)
  })

  it('reads Retry-After in seconds', async () => {
    stubFetch(() =>
      jsonResponse({ detail: 'Too many attempts' }, 429, { 'Retry-After': '900' }),
    )

    const error = (await apiRequest('/auth/login', {
      method: 'POST',
      body: {},
      authenticated: false,
    }).catch((e: unknown) => e)) as ApiError

    expect(error.retryAfterSeconds).toBe(900)
  })

  it('copes with an error body that is not JSON', async () => {
    stubFetch(
      () => new Response('<html>Bad Gateway</html>', { status: 502, statusText: 'Bad Gateway' }),
    )

    const error = (await apiRequest('/stats').catch((e: unknown) => e)) as ApiError

    expect(error.status).toBe(502)
    expect(error.detail).toBe('Bad Gateway')
  })

  it('turns a failed connection into a NetworkError', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))

    await expect(apiRequest('/stats')).rejects.toBeInstanceOf(NetworkError)
  })
})

describe('rejected token', () => {
  it('tells the handler when an authenticated request gets a 401', async () => {
    const onUnauthorized = vi.fn()
    setAccessTokenProvider(() => 'expired-token')
    setUnauthorizedHandler(onUnauthorized)
    stubFetch(() => jsonResponse({ detail: 'Not authenticated.' }, 401))

    await expect(apiRequest('/tasks')).rejects.toBeInstanceOf(ApiError)

    expect(onUnauthorized).toHaveBeenCalledTimes(1)
  })

  it('does not treat a wrong password on the login form as an expired session', async () => {
    const onUnauthorized = vi.fn()
    setAccessTokenProvider(() => 'still-valid-token')
    setUnauthorizedHandler(onUnauthorized)
    stubFetch(() => jsonResponse({ detail: 'Incorrect email address or password.' }, 401))

    await expect(
      apiRequest('/auth/login', { method: 'POST', body: {}, authenticated: false }),
    ).rejects.toBeInstanceOf(ApiError)

    expect(onUnauthorized).not.toHaveBeenCalled()
  })

  it('does not call the handler for other errors', async () => {
    const onUnauthorized = vi.fn()
    setAccessTokenProvider(() => 'token')
    setUnauthorizedHandler(onUnauthorized)
    stubFetch(() => jsonResponse({ detail: 'Task not found.' }, 404))

    await expect(apiRequest('/tasks/x')).rejects.toBeInstanceOf(ApiError)

    expect(onUnauthorized).not.toHaveBeenCalled()
  })
})
