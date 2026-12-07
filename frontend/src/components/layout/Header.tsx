import { IconUser } from '@tabler/icons-react'

import { useAuth } from '../../features/auth/authContext'

/**
 * Top application header. Following Tabler's vertical layout it is shown
 * from the `lg` breakpoint up; on smaller screens the sidebar's top bar
 * takes its place.
 *
 * The account block shows who is signed in. Sign-out is on the Settings page.
 */
export function Header() {
  const { session } = useAuth()

  return (
    <header className="navbar navbar-expand-md d-none d-lg-flex d-print-none">
      <div className="container-xl">
        <div className="d-flex align-items-center ms-auto">
          <span className="avatar avatar-sm">
            <IconUser className="icon" aria-hidden="true" />
          </span>
          <span className="ms-2 text-secondary">{session?.email}</span>
        </div>
      </div>
    </header>
  )
}
