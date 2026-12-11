import { QueryClientProvider } from '@tanstack/react-query'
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
import { apiAuthService } from './features/auth/apiAuthService'
import { AuthProvider } from './features/auth/AuthProvider'
import { setAccessTokenProvider } from './lib/api/client'
import { createQueryClient } from './lib/queryClient'

// Wiring, in one place:
// - the API client asks the auth service for the current access token;
// - the query client caches server data and is cleared when a session ends;
// - AuthProvider owns the session and is given the real, API-backed service.
setAccessTokenProvider(apiAuthService.getAccessToken)
const queryClient = createQueryClient()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <AuthProvider service={apiAuthService}>
        <RouterProvider router={router} />
      </AuthProvider>
    </QueryClientProvider>
  </StrictMode>,
)
