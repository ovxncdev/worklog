import { createContext, useContext } from 'react'

import type { AuthService, Credentials, Session } from './authService'

export interface AuthContextValue {
  /** The current session, or null when signed out. */
  session: Session | null
  /** Which kind of AuthService is in use; shown on the Settings page. */
  mode: AuthService['mode']
  demoAccount: AuthService['demoAccount']
  signIn: (credentials: Credentials) => Promise<void>
  register: (credentials: Credentials) => Promise<void>
  signOut: () => Promise<void>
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
