/*
 * The one place the frontend talks HTTP to the backend.
 *
 * - Every request goes to the same origin under /api. In Docker, Nginx
 *   forwards that to the backend; in `npm run dev`, Vite's proxy does.
 *   There is no API URL to configure and no CORS.
 * - The access token is attached here, so feature code never handles it.
 * - Every failure becomes one of two error types: ApiError (the server
 *   answered with an error) or NetworkError (no answer at all).
 * - A 401 on an authenticated request means the session is no longer
 *   valid; the registered handler is told so it can sign the user out.
 */

const API_BASE = '/api'

/** One entry of a 422 response: which field, and what is wrong with it. */
export interface ValidationIssue {
  loc: (string | number)[]
  type: string
  msg: string
}

/** The server answered with an error status. */
export class ApiError extends Error {
  readonly status: number
  /** The backend's `detail`: a message, or a list for 422 responses. */
  readonly detail: string | ValidationIssue[]
  /** From the Retry-After header (429 and 503), in seconds. */
  readonly retryAfterSeconds: number | null

  constructor(
    status: number,
    detail: string | ValidationIssue[],
    retryAfterSeconds: number | null = null,
  ) {
    super(typeof detail === 'string' ? detail : `Request failed (${status})`)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
    this.retryAfterSeconds = retryAfterSeconds
  }

  /** The per-field problems of a 422 response; empty for other errors. */
  get issues(): ValidationIssue[] {
    return typeof this.detail === 'string' ? [] : this.detail
  }
}

/** The request never got an answer: offline, DNS, server down. */
export class NetworkError extends Error {
  constructor() {
    super('Network request failed')
    this.name = 'NetworkError'
  }
}

let accessTokenProvider: () => string | null = () => null
let unauthorizedHandler: () => void = () => {}

/** Where the client gets the current access token from. Set once at startup. */
export function setAccessTokenProvider(provider: () => string | null): void {
  accessTokenProvider = provider
}

/** Called when the server rejects the current token. */
export function setUnauthorizedHandler(handler: () => void): void {
  unauthorizedHandler = handler
}

type QueryValue = string | number | null | undefined

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'
  /** Sent as JSON. */
  body?: unknown
  /** Empty, null and undefined values are left out of the query string. */
  query?: Record<string, QueryValue>
  /** Set false for endpoints that take no token (login, register). */
  authenticated?: boolean
  /** Overrides the stored token; used while signing in. */
  token?: string
}

function buildUrl(path: string, query?: Record<string, QueryValue>): string {
  const params = new URLSearchParams()
  for (const [name, value] of Object.entries(query ?? {})) {
    if (value !== null && value !== undefined && value !== '') {
      params.set(name, String(value))
    }
  }
  const queryString = params.toString()
  return `${API_BASE}${path}${queryString ? `?${queryString}` : ''}`
}

async function readErrorDetail(
  response: Response,
): Promise<string | ValidationIssue[]> {
  try {
    const body: unknown = await response.json()
    const detail = (body as { detail?: unknown } | null)?.detail
    if (typeof detail === 'string' || Array.isArray(detail)) {
      return detail as string | ValidationIssue[]
    }
  } catch {
    // Not JSON (for example an Nginx error page). Fall through.
  }
  return response.statusText || `Request failed (${response.status})`
}

function readRetryAfter(response: Response): number | null {
  const seconds = Number(response.headers.get('Retry-After'))
  return Number.isFinite(seconds) && seconds > 0 ? seconds : null
}

export async function apiRequest<Result>(
  path: string,
  options: RequestOptions = {},
): Promise<Result> {
  const { method = 'GET', body, query, authenticated = true } = options
  const token = options.token ?? (authenticated ? accessTokenProvider() : null)

  const headers: Record<string, string> = { Accept: 'application/json' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (token) headers.Authorization = `Bearer ${token}`

  let response: Response
  try {
    response = await fetch(buildUrl(path, query), {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new NetworkError()
  }

  if (!response.ok) {
    const error = new ApiError(
      response.status,
      await readErrorDetail(response),
      readRetryAfter(response),
    )
    // Only a rejected *token* ends the session. A 401 from the login form
    // (wrong password) is an ordinary error for that form to show.
    if (response.status === 401 && authenticated && token && !options.token) {
      unauthorizedHandler()
    }
    throw error
  }

  if (response.status === 204) {
    return undefined as Result
  }
  return (await response.json()) as Result
}
