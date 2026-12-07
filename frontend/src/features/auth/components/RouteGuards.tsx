import { Navigate, Outlet, useLocation } from 'react-router'

import { useAuth } from '../authContext'

/*
 * Frontend route protection. It only controls what the UI shows; real
 * access control is the backend's job once it exists.
 */

interface LocationState {
  from?: string
}

/** Renders child routes only when signed in; otherwise goes to /login. */
export function RequireAuth() {
  const { session } = useAuth()
  const location = useLocation()

  if (!session) {
    // Remember where the visitor was heading so sign-in can return there.
    const from = location.pathname + location.search
    return <Navigate to="/login" replace state={{ from } satisfies LocationState} />
  }
  return <Outlet />
}

/** Renders child routes only when signed out; otherwise enters the app. */
export function GuestOnly() {
  const { session } = useAuth()
  const location = useLocation()

  if (session) {
    const state = location.state as LocationState | null
    return <Navigate to={state?.from ?? '/'} replace />
  }
  return <Outlet />
}
