import { createBrowserRouter } from 'react-router'
import type { RouteObject } from 'react-router'

import { GuestOnly, RequireAuth } from '../features/auth/components/RouteGuards'
import { AppLayout } from '../layouts/AppLayout'
import { AuthLayout } from '../layouts/AuthLayout'
import { AnalyticsPage } from '../pages/AnalyticsPage'
import { ForecastPage } from '../pages/ForecastPage'
import { LoginPage } from '../pages/LoginPage'
import { NotFoundPage } from '../pages/NotFoundPage'
import { OverviewPage } from '../pages/OverviewPage'
import { RegisterPage } from '../pages/RegisterPage'
import { SettingsPage } from '../pages/SettingsPage'
import { TasksPage } from '../pages/TasksPage'

/*
 * Two groups of routes:
 * - Signed-out pages (Login, Registration) render in the centred AuthLayout
 *   and are only reachable while signed out.
 * - Everything else renders inside the application shell and requires a
 *   session; without one, RequireAuth redirects to /login.
 */
export const routes: RouteObject[] = [
  {
    element: <GuestOnly />,
    children: [
      {
        element: <AuthLayout />,
        children: [
          { path: 'login', element: <LoginPage /> },
          { path: 'register', element: <RegisterPage /> },
        ],
      },
    ],
  },
  {
    element: <RequireAuth />,
    children: [
      {
        element: <AppLayout />,
        children: [
          { index: true, element: <OverviewPage /> },
          { path: 'tasks', element: <TasksPage /> },
          { path: 'analytics', element: <AnalyticsPage /> },
          { path: 'forecast', element: <ForecastPage /> },
          { path: 'settings', element: <SettingsPage /> },
          { path: '*', element: <NotFoundPage /> },
        ],
      },
    ],
  },
]

export const router = createBrowserRouter(routes)
