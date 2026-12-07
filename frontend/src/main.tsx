import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { RouterProvider } from 'react-router/dom'

// Tabler's compiled stylesheet (includes Bootstrap 5), then our small overrides.
import '@tabler/core/dist/css/tabler.min.css'
// Tabler's styling for third-party plugins; used here for ApexCharts.
import '@tabler/core/dist/css/tabler-vendors.min.css'
import './styles/theme.css'

// Tabler's JavaScript (includes Bootstrap's plugins). Loading it enables the
// data-bs-* behaviours used by dropdowns and modal dismiss buttons.
import '@tabler/core'

import { router } from './app/router'
import { AuthProvider } from './features/auth/AuthProvider'
import { mockAuthService } from './features/auth/mockAuthService'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {/* Temporary: swap mockAuthService for the API-backed service in M4. */}
    <AuthProvider service={mockAuthService}>
      <RouterProvider router={router} />
    </AuthProvider>
  </StrictMode>,
)
