import { IconLogout } from '@tabler/icons-react'
import { useState } from 'react'
import { useNavigate } from 'react-router'

import { PageBody } from '../components/layout/PageBody'
import { PageHeader } from '../components/layout/PageHeader'
import { useAuth } from '../features/auth/authContext'

const dateTimeFormat = new Intl.DateTimeFormat('en-CA', {
  dateStyle: 'medium',
  timeStyle: 'short',
})

export function SettingsPage() {
  const { session, mode, signOut } = useAuth()
  const [isSigningOut, setIsSigningOut] = useState(false)
  const navigate = useNavigate()

  // This page sits behind RequireAuth, so a session always exists here.
  if (!session) {
    return null
  }

  const handleSignOut = async () => {
    setIsSigningOut(true)
    await signOut()
    // Go to a clean login page, so the next sign-in starts at Overview
    // rather than returning to Settings.
    navigate('/login', { replace: true })
  }

  return (
    <>
      <PageHeader title="Settings" />
      <PageBody>
        <div className="row row-cards">
          <div className="col-lg-6">
            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Account</h3>
              </div>
              <div className="card-body">
                <label className="form-label" htmlFor="account-email">
                  Email address
                </label>
                <input
                  id="account-email"
                  type="email"
                  className="form-control"
                  value={session.email}
                  readOnly
                />
                <small className="form-hint">
                  Your email address cannot be changed here.
                </small>
              </div>
            </div>
          </div>

          <div className="col-lg-6">
            <div className="card">
              <div className="card-header">
                <h3 className="card-title">Session</h3>
              </div>
              <div className="card-body">
                <div className="datagrid">
                  <div className="datagrid-item">
                    <div className="datagrid-title">Signed in as</div>
                    <div className="datagrid-content">{session.email}</div>
                  </div>
                  <div className="datagrid-item">
                    <div className="datagrid-title">Signed in since</div>
                    <div className="datagrid-content">
                      {dateTimeFormat.format(new Date(session.signedInAt))}
                    </div>
                  </div>
                  <div className="datagrid-item">
                    <div className="datagrid-title">Session ends</div>
                    <div className="datagrid-content">
                      {mode === 'mock'
                        ? 'When you sign out or close this browser tab'
                        : 'When you sign out'}
                    </div>
                  </div>
                  <div className="datagrid-item">
                    <div className="datagrid-title">Authentication</div>
                    <div className="datagrid-content">
                      {mode === 'mock'
                        ? 'Demo mode: simulated in this browser, no server'
                        : 'Worklog server'}
                    </div>
                  </div>
                </div>
              </div>
              <div className="card-footer">
                <button
                  type="button"
                  className={`btn${isSigningOut ? ' btn-loading' : ''}`}
                  disabled={isSigningOut}
                  onClick={handleSignOut}
                >
                  <IconLogout className="icon" aria-hidden="true" />
                  Sign out
                </button>
              </div>
            </div>
          </div>
        </div>
      </PageBody>
    </>
  )
}
