import { ApiError, NetworkError, apiRequest } from '../../lib/api/client'
import { AuthError } from './authService'
import type {
  AuthField,
  AuthService,
  Credentials,
  Session,
} from './authService'
import { clearSession, loadSession, saveSession } from './tokenStorage'
import type { StoredSession } from './tokenStorage'

/*
 * Authentication against the Worklog API.
 *
 *   POST /api/auth/register   create an account
 *   POST /api/auth/login      exchange credentials for a 30-minute token
 *   GET  /api/auth/me         who the token belongs to
 *
 * There is no refresh token and no server-side logout: a session lasts
 * until the token expires or the user signs out, whichever comes first.
 */

interface TokenResponse {
  access_token: string
  token_type: 'bearer'
  /** Lifetime in seconds. */
  expires_in: number
}

interface UserResponse {
  id: string
  email: string
  is_active: boolean
  created_at: string
}

function toSession(user: UserResponse, stored: StoredSession): Session {
  return {
    email: user.email,
    signedInAt: stored.signedInAt,
    expiresAt: new Date(stored.expiresAt).toISOString(),
  }
}

/** Translates any failure of a sign-in or registration into an AuthError. */
export function toAuthError(error: unknown): AuthError {
  if (error instanceof AuthError) return error
  if (error instanceof NetworkError) return new AuthError('network')
  if (!(error instanceof ApiError)) return new AuthError('unknown')

  switch (error.status) {
    case 401:
      return new AuthError('invalid_credentials')
    case 409:
      return new AuthError('email_taken')
    case 429:
      return new AuthError('rate_limited', {
        retryAfterSeconds: error.retryAfterSeconds,
      })
    case 422: {
      const fieldErrors: Partial<Record<AuthField, string>> = {}
      for (const issue of error.issues) {
        const field = issue.loc[issue.loc.length - 1]
        if (field === 'email' || field === 'password') {
          fieldErrors[field] ??= issue.msg
        }
      }
      return new AuthError('invalid_input', { fieldErrors })
    }
    default:
      return error.status >= 500
        ? new AuthError('unavailable', {
            retryAfterSeconds: error.retryAfterSeconds,
          })
        : new AuthError('unknown')
  }
}

async function signIn(credentials: Credentials): Promise<Session> {
  try {
    const token = await apiRequest<TokenResponse>('/auth/login', {
      method: 'POST',
      body: credentials,
      authenticated: false,
    })
    const now = Date.now()
    const stored: StoredSession = {
      accessToken: token.access_token,
      expiresAt: now + token.expires_in * 1000,
      signedInAt: new Date(now).toISOString(),
    }
    const user = await apiRequest<UserResponse>('/auth/me', {
      token: stored.accessToken,
    })
    // Stored only once both calls have succeeded.
    saveSession(stored)
    return toSession(user, stored)
  } catch (error) {
    throw toAuthError(error)
  }
}

export const apiAuthService: AuthService = {
  async restoreSession() {
    const stored = loadSession()
    if (!stored) return null
    try {
      const user = await apiRequest<UserResponse>('/auth/me', {
        token: stored.accessToken,
      })
      return toSession(user, stored)
    } catch (error) {
      // The server says the token is no good: forget it. For any other
      // failure (offline, server restarting) keep it, so a reload a moment
      // later can still resume the session.
      if (error instanceof ApiError && error.status === 401) {
        clearSession()
      }
      return null
    }
  },

  signIn,

  async register(credentials) {
    try {
      await apiRequest<UserResponse>('/auth/register', {
        method: 'POST',
        body: credentials,
        authenticated: false,
      })
    } catch (error) {
      throw toAuthError(error)
    }
    // Registration does not return a token; sign in with the same details.
    return signIn(credentials)
  },

  signOut() {
    clearSession()
  },

  getAccessToken() {
    return loadSession()?.accessToken ?? null
  },
}
