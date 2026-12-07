import {
  IconChartBar,
  IconChecklist,
  IconLayoutDashboard,
  IconSettings,
  IconTrendingUp,
} from '@tabler/icons-react'
import type { Icon } from '@tabler/icons-react'

export interface NavigationItem {
  path: string
  label: string
  icon: Icon
}

/** Main application pages, in sidebar order. */
export const navigationItems: NavigationItem[] = [
  { path: '/', label: 'Overview', icon: IconLayoutDashboard },
  { path: '/tasks', label: 'Tasks', icon: IconChecklist },
  { path: '/analytics', label: 'Analytics', icon: IconChartBar },
  { path: '/forecast', label: 'Forecast', icon: IconTrendingUp },
  { path: '/settings', label: 'Settings', icon: IconSettings },
]
