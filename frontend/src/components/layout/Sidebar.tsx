import { useState } from 'react'
import { Link, NavLink, useMatch } from 'react-router'

import { navigationItems } from '../../app/navigation'
import type { NavigationItem } from '../../app/navigation'

const MENU_ID = 'sidebar-menu'

/**
 * Light vertical sidebar. From the `lg` breakpoint up it is a fixed column;
 * below that Tabler turns it into a top bar with a collapsible menu.
 *
 * The collapse is driven by React state rather than Bootstrap's collapse
 * plugin, so the menu can close itself when a link is followed.
 */
export function Sidebar() {
  const [isMenuOpen, setIsMenuOpen] = useState(false)
  const closeMenu = () => setIsMenuOpen(false)

  return (
    <aside className="navbar navbar-vertical navbar-expand-lg">
      <div className="container-fluid">
        <button
          type="button"
          className={`navbar-toggler${isMenuOpen ? '' : ' collapsed'}`}
          aria-controls={MENU_ID}
          aria-expanded={isMenuOpen}
          aria-label="Toggle navigation"
          onClick={() => setIsMenuOpen((open) => !open)}
        >
          <span className="navbar-toggler-icon" />
        </button>

        <Link to="/" className="navbar-brand" onClick={closeMenu}>
          Worklog
        </Link>

        <div
          id={MENU_ID}
          className={`collapse navbar-collapse${isMenuOpen ? ' show' : ''}`}
        >
          <ul className="navbar-nav pt-lg-3">
            {navigationItems.map((item) => (
              <SidebarItem key={item.path} item={item} onNavigate={closeMenu} />
            ))}
          </ul>
        </div>
      </div>
    </aside>
  )
}

interface SidebarItemProps {
  item: NavigationItem
  onNavigate: () => void
}

function SidebarItem({ item, onNavigate }: SidebarItemProps) {
  const { path, label, icon: ItemIcon } = item
  const isRoot = path === '/'

  // Tabler styles the active entry through `.nav-item.active` on the <li>,
  // so the match is computed here. NavLink still sets aria-current itself.
  const isActive = useMatch({ path, end: isRoot }) !== null

  return (
    <li className={`nav-item${isActive ? ' active' : ''}`}>
      <NavLink to={path} end={isRoot} className="nav-link" onClick={onNavigate}>
        <span className="nav-link-icon d-md-none d-lg-inline-block">
          <ItemIcon className="icon" aria-hidden="true" />
        </span>
        <span className="nav-link-title">{label}</span>
      </NavLink>
    </li>
  )
}
