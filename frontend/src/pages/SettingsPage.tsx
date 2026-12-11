import { IconLogout } from '@tabler/icons-react'

import { PageBody } from '../components/layout/PageBody'
import { PageHeader } from '../components/layout/PageHeader'
import { useAuth } from '../features/auth/authContext'

const dateTimeFormat = new Intl.DateTimeFormat('en-CA', {
  dateStyle: 'medium',
  timeStyle: 'short',
})

export function SettingsPage() {
  const { session, signOut } = useAuth()

  // This page sits behind RequireAuth, so a session always exists here.
  if (!session) {
    return null
  }

  // Forgets the token and clears every cached response for this user; the
  // route guard then shows the login page. There is no server call: the
  // API has no logout endpoint.
  const handleSignOut = () => signOut()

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
                    <div className="datagrid-title">Session expires</div>
                    <div className="datagrid-content">
                      {dateTimeFormat.format(new Date(session.expiresAt))}
                    </div>
                  </div>
                  <div className="datagrid-item">
                    <div className="datagrid-title">Session ends</div>
                    <div className="datagrid-content">
                      At that time, or sooner if you sign out or close this
                      browser tab
                    </div>
                  </div>
                </div>
              </div>
              <div className="card-footer">
                <button
                  type="button"
                  className="btn"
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
