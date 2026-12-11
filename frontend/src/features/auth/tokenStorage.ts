/*
 * Where the access token is kept in the browser.
 *
 * sessionStorage: the token survives a page reload, is private to this tab
 * and is removed when the tab closes. It is never written to localStorage
 * or a cookie. See docs/frontend-integration.md for the trade-off.
 *
 * Only the token and two timestamps are stored. No password, ever.
 */

const STORAGE_KEY = 'worklog.session'

export interface StoredSession {
  accessToken: string
  /** Milliseconds since the epoch at which the token stops being valid. */
  expiresAt: number
  /** ISO 8601 timestamp of when the user signed in. */
  signedInAt: string
}

function isStoredSession(value: unknown): value is StoredSession {
  const candidate = value as StoredSession | null
  return (
    typeof candidate === 'object' &&
    candidate !== null &&
    typeof candidate.accessToken === 'string' &&
    candidate.accessToken !== '' &&
    typeof candidate.expiresAt === 'number' &&
    typeof candidate.signedInAt === 'string'
  )
}

export function saveSession(session: StoredSession): void {
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(session))
  } catch {
    // Storage unavailable: the session works until the next reload.
  }
}

export function clearSession(): void {
  try {
    sessionStorage.removeItem(STORAGE_KEY)
  } catch {
    // Nothing to clear.
  }
}

/** The stored session, or null if there is none, it is malformed or expired. */
export function loadSession(now: number = Date.now()): StoredSession | null {
  let parsed: unknown
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY)
    parsed = raw ? JSON.parse(raw) : null
  } catch {
    parsed = null
  }
  if (!isStoredSession(parsed) || parsed.expiresAt <= now) {
    clearSession()
    return null
  }
  return parsed
}
