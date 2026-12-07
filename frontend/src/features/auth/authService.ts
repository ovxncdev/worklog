/*
 * The contract between the UI and whatever performs authentication.
 *
 * Everything in the UI (AuthProvider, the route guards, the Login,
 * Registration and Settings pages) depends only on this file. The temporary
 * implementation is mockAuthService.ts; in M4 an API-backed implementation
 * of the same interface replaces it, and the choice is made in one place:
 * main.tsx.
 */

export interface Session {
  email: string
  /** ISO 8601 timestamp of when this session started. */
  signedInAt: string
}

export interface Credentials {
  email: string
  password: string
}

export type AuthErrorCode = 'invalid_credentials' | 'email_taken'

/** Thrown by an AuthService when a request is refused. */
export class AuthError extends Error {
  readonly code: AuthErrorCode

  constructor(code: AuthErrorCode) {
    super(code)
    this.name = 'AuthError'
    this.code = code
  }
}

export interface AuthService {
  /** "mock" is simulated in the browser; "api" talks to the backend. */
  readonly mode: 'mock' | 'api'
  /** A ready-made account to show on the login page. Mock only. */
  readonly demoAccount?: Credentials
  /** The session to resume when the application loads, if any. */
  restoreSession(): Session | null
  /** Rejects with AuthError("invalid_credentials"). */
  signIn(credentials: Credentials): Promise<Session>
  /** Creates the account and signs in. Rejects with AuthError("email_taken"). */
  register(credentials: Credentials): Promise<Session>
  signOut(): Promise<void>
}
