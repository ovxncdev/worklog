import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'

import { setUnauthorizedHandler } from '../../lib/api/client'
import { AuthContext } from './authContext'
import type { AuthContextValue, SessionNotice } from './authContext'
import type { AuthService, Credentials, Session } from './authService'

// setTimeout cannot wait longer than this (2^31 - 1 ms, about 24.8 days).
const MAX_TIMER_MS = 2_147_483_647

interface AuthProviderProps {
  service: AuthService
  children: ReactNode
}

/**
 * Holds the current session and exposes it through useAuth().
 *
 * A session ends in one of three ways, and each one clears every piece of
 * user-specific state held in the browser (the stored token and the whole
 * query cache):
 *  - the user signs out,
 *  - the token's expiry time arrives (a timer set when the session starts),
 *  - the server rejects the token (reported by the API client on any 401).
 */
export function AuthProvider({ service, children }: AuthProviderProps) {
  const queryClient = useQueryClient()
  const [isReady, setIsReady] = useState(false)
  const [session, setSession] = useState<Session | null>(null)
  const [notice, setNotice] = useState<SessionNotice>(null)

  const endSession = useCallback(
    (reason: SessionNotice) => {
      service.signOut()
      // Drops every cached response, so nothing fetched for this user can
      // be shown to whoever signs in next.
      queryClient.clear()
      setSession(null)
      setNotice(reason)
    },
    [service, queryClient],
  )

  // On load: resume the stored session if the server still accepts it.
  useEffect(() => {
    let isCurrent = true
    void service.restoreSession().then((restored) => {
      if (!isCurrent) return
      setSession(restored)
      setIsReady(true)
    })
    return () => {
      isCurrent = false
    }
  }, [service])

  // The server rejected the token on some request.
  useEffect(() => {
    setUnauthorizedHandler(() => endSession('expired'))
    return () => setUnauthorizedHandler(() => {})
  }, [endSession])

  // The token's own expiry time.
  useEffect(() => {
    if (!session) return
    const remaining = new Date(session.expiresAt).getTime() - Date.now()
    const timer = setTimeout(
      () => endSession('expired'),
      Math.min(Math.max(remaining, 0), MAX_TIMER_MS),
    )
    return () => clearTimeout(timer)
  }, [session, endSession])

  const start = useCallback(
    (next: Session) => {
      queryClient.clear()
      setNotice(null)
      setSession(next)
    },
    [queryClient],
  )

  const signIn = useCallback(
    async (credentials: Credentials) => start(await service.signIn(credentials)),
    [service, start],
  )

  const register = useCallback(
    async (credentials: Credentials) =>
      start(await service.register(credentials)),
    [service, start],
  )

  const signOut = useCallback(() => endSession('signed_out'), [endSession])

  const value = useMemo<AuthContextValue>(
    () => ({ isReady, session, notice, signIn, register, signOut }),
    [isReady, session, notice, signIn, register, signOut],
  )

  return <AuthContext value={value}>{children}</AuthContext>
}
