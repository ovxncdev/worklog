import { AuthError } from './authService'
import type { AuthService, Credentials, Session } from './authService'

/*
 * TEMPORARY mock authentication, for frontend demonstration only.
 *
 * It provides no security: there is no server, and anyone can read this
 * file. It exists so the login, registration, sign-out and protected-route
 * flows can be exercised before the backend is built. Delete this file in
 * M4 when the API-backed AuthService replaces it.
 *
 * What is kept where:
 * - Accounts (email and password) live in the `accounts` map below, in
 *   memory only. They are never written to browser storage and are lost on
 *   reload, apart from the built-in demo account.
 * - The session (email and sign-in time, never a password) is kept in
 *   sessionStorage so a reload stays signed in. It ends when the browser
 *   tab is closed or on sign-out.
 */

const SESSION_STORAGE_KEY = 'worklog.mock-session'
/** Simulated network delay, so loading states are visible. */
const SIMULATED_DELAY_MS = 400

const demoAccount: Credentials = {
  email: 'demo@worklog.test',
  password: 'worklog-demo',
}

/** Normalised email -> password. Memory only. */
const accounts = new Map<string, string>([
  [demoAccount.email, demoAccount.password],
])

const normaliseEmail = (email: string) => email.trim().toLowerCase()

const delay = () =>
  new Promise<void>((resolve) => setTimeout(resolve, SIMULATED_DELAY_MS))

function startSession(email: string): Session {
  const session: Session = { email, signedInAt: new Date().toISOString() }
  try {
    sessionStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(session))
  } catch {
    // Storage unavailable: the session still works until the next reload.
  }
  return session
}

function isSession(value: unknown): value is Session {
  return (
    typeof value === 'object' &&
    value !== null &&
    typeof (value as Session).email === 'string' &&
    typeof (value as Session).signedInAt === 'string'
  )
}

export const mockAuthService: AuthService = {
  mode: 'mock',
  demoAccount,

  restoreSession() {
    try {
      const stored = sessionStorage.getItem(SESSION_STORAGE_KEY)
      const parsed: unknown = stored ? JSON.parse(stored) : null
      return isSession(parsed) ? parsed : null
    } catch {
      return null
    }
  },

  async signIn({ email, password }) {
    await delay()
    const key = normaliseEmail(email)
    if (accounts.get(key) !== password) {
      throw new AuthError('invalid_credentials')
    }
    return startSession(key)
  },

  async register({ email, password }) {
    await delay()
    const key = normaliseEmail(email)
    if (accounts.has(key)) {
      throw new AuthError('email_taken')
    }
    accounts.set(key, password)
    return startSession(key)
  },

  async signOut() {
    try {
      sessionStorage.removeItem(SESSION_STORAGE_KEY)
    } catch {
      // Nothing to clear.
    }
  },
}
