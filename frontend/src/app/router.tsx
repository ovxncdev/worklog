import { createBrowserRouter } from 'react-router'

import { AppLayout } from '../layouts/AppLayout'
import { AnalyticsPage } from '../pages/AnalyticsPage'
import { ForecastPage } from '../pages/ForecastPage'
import { NotFoundPage } from '../pages/NotFoundPage'
import { OverviewPage } from '../pages/OverviewPage'
import { SettingsPage } from '../pages/SettingsPage'
import { TasksPage } from '../pages/TasksPage'

// Every route below renders inside the application shell (sidebar + header).
// Login and Registration will be added later as sibling routes outside
// AppLayout, so they render without the shell.
export const router = createBrowserRouter([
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
])
