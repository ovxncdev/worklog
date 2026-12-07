import { IconUser } from '@tabler/icons-react'

/**
 * Top application header. Following Tabler's vertical layout it is shown
 * from the `lg` breakpoint up; on smaller screens the sidebar's top bar
 * takes its place.
 *
 * The account block is a static placeholder until authentication exists.
 */
export function Header() {
  return (
    <header className="navbar navbar-expand-md d-none d-lg-flex d-print-none">
      <div className="container-xl">
        <div className="d-flex align-items-center ms-auto">
          <span className="avatar avatar-sm">
            <IconUser className="icon" aria-hidden="true" />
          </span>
          <span className="ms-2 text-secondary">Account</span>
        </div>
      </div>
    </header>
  )
}
