import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { RouterProvider, createMemoryRouter } from 'react-router'

import { routes } from '../app/router'
import { AuthProvider } from '../features/auth/AuthProvider'
import type { AuthService, Session } from '../features/auth/authService'

export const TEST_SESSION: Session = {
  email: 'me@example.com',
  signedInAt: '2026-12-07T15:00:00.000Z',
  expiresAt: '2099-01-01T00:00:00.000Z',
}

/** An in-memory AuthService whose behaviour each test can override. */
export function fakeAuthService(overrides: Partial<AuthService> = {}): AuthService {
  return {
    restoreSession: async () => null,
    signIn: async () => TEST_SESSION,
    register: async () => TEST_SESSION,
    signOut: () => {},
    getAccessToken: () => null,
    ...overrides,
  }
}

/**
 * Renders the real application (real routes, guards, pages and providers)
 * at `path`, with the given AuthService and a query client that does not
 * retry, so failures surface immediately.
 */
export function renderApp(path: string, service: AuthService = fakeAuthService()) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  const view = render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider service={service}>
        <RouterProvider router={router} />
      </AuthProvider>
    </QueryClientProvider>,
  )
  return { ...view, router, queryClient }
}
