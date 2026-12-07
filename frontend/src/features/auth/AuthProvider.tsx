import { useCallback, useMemo, useState } from 'react'
import type { ReactNode } from 'react'

import { AuthContext } from './authContext'
import type { AuthContextValue } from './authContext'
import type { AuthService, Credentials, Session } from './authService'

interface AuthProviderProps {
  /** The authentication implementation: mock for now, API-backed in M4. */
  service: AuthService
  children: ReactNode
}

/** Holds the current session and exposes it through useAuth(). */
export function AuthProvider({ service, children }: AuthProviderProps) {
  const [session, setSession] = useState<Session | null>(() =>
    service.restoreSession(),
  )

  const signIn = useCallback(
    async (credentials: Credentials) => {
      setSession(await service.signIn(credentials))
    },
    [service],
  )

  const register = useCallback(
    async (credentials: Credentials) => {
      setSession(await service.register(credentials))
    },
    [service],
  )

  const signOut = useCallback(async () => {
    await service.signOut()
    setSession(null)
  }, [service])

  const value = useMemo<AuthContextValue>(
    () => ({
      session,
      mode: service.mode,
      demoAccount: service.demoAccount,
      signIn,
      register,
      signOut,
    }),
    [session, service, signIn, register, signOut],
  )

  return <AuthContext value={value}>{children}</AuthContext>
}
