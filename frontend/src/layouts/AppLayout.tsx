import { Outlet } from 'react-router'

import { Header } from '../components/layout/Header'
import { Sidebar } from '../components/layout/Sidebar'

/** Tabler "vertical" layout: sidebar, top header, then the routed page. */
export function AppLayout() {
  return (
    <div className="page">
      <Sidebar />
      <Header />
      <div className="page-wrapper">
        <Outlet />
      </div>
    </div>
  )
}
