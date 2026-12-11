/*
 * The contract between the UI and whatever performs authentication.
 *
 * AuthProvider, the route guards and the pages depend only on this file.
 * The implementation is apiAuthService.ts, which talks to the backend; it
 * is chosen in one place, main.tsx. Tests supply their own implementation.
 */

export interface Session {
  email: string
  /** ISO 8601 timestamp of when this session started. */
  signedInAt: string
  /** ISO 8601 timestamp of when the access token expires. */
  expiresAt: string
}

export interface Credentials {
  email: string
  password: string
}

export type AuthErrorCode =
  /** Wrong email or password. The server never says which. */
  | 'invalid_credentials'
  | 'email_taken'
  /** Too many failed sign-ins; see `retryAfterSeconds`. */
  | 'rate_limited'
  /** The server cannot process sign-ins right now. */
  | 'unavailable'
  /** The server rejected a field; see `fieldErrors`. */
  | 'invalid_input'
  /** The server could not be reached at all. */
  | 'network'
  | 'unknown'

export type AuthField = 'email' | 'password'

interface AuthErrorDetails {
  retryAfterSeconds?: number | null
  fieldErrors?: Partial<Record<AuthField, string>>
}

/** Thrown by an AuthService when signing in or registering fails. */
export class AuthError extends Error {
  readonly code: AuthErrorCode
  readonly retryAfterSeconds: number | null
  readonly fieldErrors: Partial<Record<AuthField, string>>

  constructor(code: AuthErrorCode, details: AuthErrorDetails = {}) {
    super(code)
    this.name = 'AuthError'
    this.code = code
    this.retryAfterSeconds = details.retryAfterSeconds ?? null
    this.fieldErrors = details.fieldErrors ?? {}
  }
}

export interface AuthService {
  /**
   * The session to resume when the application loads, if any. Confirms the
   * stored token with the server, so an expired or revoked one is dropped.
   */
  restoreSession(): Promise<Session | null>
  /** Rejects with AuthError. */
  signIn(credentials: Credentials): Promise<Session>
  /** Creates the account, then signs in. Rejects with AuthError. */
  register(credentials: Credentials): Promise<Session>
  /** Forgets the session in this browser. */
  signOut(): void
  /** The current access token, or null when signed out or expired. */
  getAccessToken(): string | null
}
