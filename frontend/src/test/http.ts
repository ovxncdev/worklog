import { vi } from 'vitest'

/** A JSON Response, as the backend would send it. */
export function jsonResponse(
  body: unknown,
  status = 200,
  headers: Record<string, string> = {},
): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', ...headers },
  })
}

export interface RecordedRequest {
  method: string
  /** Path and query string, e.g. "/api/tasks?page=1". */
  url: string
  headers: Record<string, string>
  body: unknown
}

/**
 * Replaces global fetch with a stub that answers from `responder` and
 * records every request it receives.
 */
export function stubFetch(
  responder: (request: RecordedRequest) => Response | Promise<Response>,
): RecordedRequest[] {
  const requests: RecordedRequest[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
      const request: RecordedRequest = {
        method: init.method ?? 'GET',
        url: String(input),
        headers: (init.headers ?? {}) as Record<string, string>,
        body: typeof init.body === 'string' ? JSON.parse(init.body) : undefined,
      }
      requests.push(request)
      return responder(request)
    }),
  )
  return requests
}
