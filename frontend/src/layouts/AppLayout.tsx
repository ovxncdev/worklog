import { Outlet } from 'react-router'

import { Header } from '../components/layout/Header'
import { Sidebar } from '../components/layout/Sidebar'
import { TasksProvider } from '../features/tasks/TasksProvider'

/**
 * Tabler "vertical" layout: sidebar, top header, then the routed page.
 *
 * TasksProvider sits here so every page in the shell shares one set of task
 * records, and they survive navigation between pages.
 */
export function AppLayout() {
  return (
    <div className="page">
      <Sidebar />
      <Header />
      <div className="page-wrapper">
        <TasksProvider>
          <Outlet />
        </TasksProvider>
      </div>
    </div>
  )
}
