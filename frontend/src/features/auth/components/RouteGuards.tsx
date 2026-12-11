import { Navigate, Outlet, useLocation } from 'react-router'

import { useAuth } from '../authContext'

/*
 * Frontend route protection. It decides what the UI shows. The real access
 * control is the backend's: every API request is checked there, and each
 * user can only ever be sent their own data.
 */

interface LocationState {
  from?: string
}

/** Shown for the moment it takes to check a stored session on page load. */
function SessionCheck() {
  return (
    <div className="page page-center">
      <div className="container container-tight py-4 text-center" role="status">
        <div className="spinner-border text-secondary" aria-hidden="true" />
        <div className="visually-hidden">Loading…</div>
      </div>
    </div>
  )
}

/** Renders child routes only when signed in; otherwise goes to /login. */
export function RequireAuth() {
  const { isReady, session, notice } = useAuth()
  const location = useLocation()

  if (!isReady) return <SessionCheck />
  if (!session) {
    // After a deliberate sign-out the next sign-in starts at Overview.
    if (notice === 'signed_out') {
      return <Navigate to="/login" replace />
    }
    // Otherwise remember where the visitor was heading, so signing in
    // (again) returns there.
    const from = location.pathname + location.search
    return <Navigate to="/login" replace state={{ from } satisfies LocationState} />
  }
  return <Outlet />
}

/** Renders child routes only when signed out; otherwise enters the app. */
export function GuestOnly() {
  const { isReady, session } = useAuth()
  const location = useLocation()

  if (!isReady) return <SessionCheck />
  if (session) {
    const state = location.state as LocationState | null
    return <Navigate to={state?.from ?? '/'} replace />
  }
  return <Outlet />
}
