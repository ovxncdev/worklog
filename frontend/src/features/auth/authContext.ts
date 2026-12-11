import { createContext, useContext } from 'react'

import type { Credentials, Session } from './authService'

/**
 * How the last session ended, if one has ended since the page loaded.
 * - "expired": the token ran out or the server rejected it. The login page
 *   says so, and signing in returns to the page the user was on.
 * - "signed_out": the user chose to leave. The next sign-in starts afresh.
 */
export type SessionNotice = 'expired' | 'signed_out' | null

export interface AuthContextValue {
  /** False until the stored session, if any, has been checked on load. */
  isReady: boolean
  /** The current session, or null when signed out. */
  session: Session | null
  notice: SessionNotice
  signIn: (credentials: Credentials) => Promise<void>
  register: (credentials: Credentials) => Promise<void>
  signOut: () => void
}

export const AuthContext = createContext<AuthContextValue | null>(null)

/** The current session and the operations that change it. */
export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext)
  if (!value) {
    throw new Error('useAuth must be used inside <AuthProvider>.')
  }
  return value
}
