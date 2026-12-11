import { act, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { apiRequest, setAccessTokenProvider } from '../../lib/api/client'
import { jsonResponse, stubFetch } from '../../test/http'
import { TEST_SESSION, fakeAuthService, renderApp } from '../../test/renderApp'
import { AuthError } from './authService'

// The Settings page is the simplest protected page: it makes no API calls.
const PROTECTED = '/settings'

afterEach(() => {
  setAccessTokenProvider(() => null)
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

async function fillLogin(email = 'me@example.com', password = 'a-long-password') {
  const user = userEvent.setup()
  await user.type(await screen.findByLabelText('Email address'), email)
  await user.type(screen.getByLabelText('Password'), password)
  await user.click(screen.getByRole('button', { name: 'Sign in' }))
}

describe('route protection', () => {
  it('sends a signed-out visitor to the login page', async () => {
    const { router } = renderApp(PROTECTED)

    expect(await screen.findByText('Sign in to your account')).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/login')
  })

  it('shows nothing protected while the stored session is still being checked', () => {
    const service = fakeAuthService({ restoreSession: () => new Promise(() => {}) })

    renderApp(PROTECTED, service)

    expect(screen.getByRole('status')).toBeInTheDocument()
    expect(screen.queryByText('Sign in to your account')).not.toBeInTheDocument()
    expect(screen.queryByText('Session')).not.toBeInTheDocument()
  })

  it('resumes a stored session without asking to sign in', async () => {
    const service = fakeAuthService({ restoreSession: async () => TEST_SESSION })

    const { router } = renderApp(PROTECTED, service)

    expect(await screen.findByDisplayValue('me@example.com')).toBeInTheDocument()
    expect(router.state.location.pathname).toBe(PROTECTED)
  })

  it('keeps a signed-in user away from the login and registration pages', async () => {
    const service = fakeAuthService({ restoreSession: async () => TEST_SESSION })

    const { router } = renderApp('/login', service)

    await waitFor(() => expect(router.state.location.pathname).toBe('/'))
  })
})

describe('signing in', () => {
  it('returns to the page the visitor originally asked for', async () => {
    const signIn = vi.fn(async () => TEST_SESSION)
    const { router } = renderApp(PROTECTED, fakeAuthService({ signIn }))

    await fillLogin()

    await waitFor(() => expect(router.state.location.pathname).toBe(PROTECTED))
    expect(signIn).toHaveBeenCalledWith({
      email: 'me@example.com',
      password: 'a-long-password',
    })
    expect(await screen.findByDisplayValue('me@example.com')).toBeInTheDocument()
  })

  it('validates the form before calling the server', async () => {
    const signIn = vi.fn(async () => TEST_SESSION)
    renderApp('/login', fakeAuthService({ signIn }))

    await userEvent.click(await screen.findByRole('button', { name: 'Sign in' }))

    expect(screen.getByText('Enter your email address.')).toBeInTheDocument()
    expect(screen.getByText('Enter your password.')).toBeInTheDocument()
    expect(signIn).not.toHaveBeenCalled()
  })

  it.each([
    [new AuthError('invalid_credentials'), 'The email address or password is incorrect.'],
    [
      new AuthError('rate_limited', { retryAfterSeconds: 840 }),
      'Too many failed sign-in attempts. Try again in 14 minutes.',
    ],
    [
      new AuthError('unavailable', { retryAfterSeconds: 30 }),
      'Sign-in is temporarily unavailable. Try again in 30 seconds.',
    ],
    [new AuthError('network'), 'Could not reach the server. Check your connection and try again.'],
  ])('shows the right message for %o', async (error, message) => {
    const signIn = vi.fn().mockRejectedValue(error)
    const { router } = renderApp('/login', fakeAuthService({ signIn }))

    await fillLogin()

    expect(await screen.findByRole('alert')).toHaveTextContent(message)
    expect(router.state.location.pathname).toBe('/login')
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeEnabled()
  })
})

describe('registering', () => {
  async function fillRegistration(password = 'a-long-password', confirmation = password) {
    const user = userEvent.setup()
    await user.type(await screen.findByLabelText('Email address'), 'new@example.com')
    await user.type(screen.getByLabelText('Password'), password)
    await user.type(screen.getByLabelText('Confirm password'), confirmation)
    await user.click(screen.getByRole('button', { name: 'Create account' }))
    return user
  }

  it('creates the account and enters the application', async () => {
    const register = vi.fn(async () => TEST_SESSION)
    const { router } = renderApp('/register', fakeAuthService({ register }))

    await fillRegistration()

    await waitFor(() => expect(router.state.location.pathname).toBe('/'))
    expect(register).toHaveBeenCalledWith({
      email: 'new@example.com',
      password: 'a-long-password',
    })
  })

  it('checks length and confirmation before calling the server', async () => {
    const register = vi.fn(async () => TEST_SESSION)
    renderApp('/register', fakeAuthService({ register }))

    await fillRegistration('short', 'different')

    expect(screen.getByText('Use at least 8 characters.')).toBeInTheDocument()
    expect(screen.getByText('The passwords do not match.')).toBeInTheDocument()
    expect(register).not.toHaveBeenCalled()
  })

  it('shows a taken email under the field until the address is changed', async () => {
    const register = vi.fn().mockRejectedValue(new AuthError('email_taken'))
    renderApp('/register', fakeAuthService({ register }))

    const user = await fillRegistration()

    const message = 'An account with this email address already exists.'
    expect(await screen.findByText(message)).toBeInTheDocument()

    await user.type(screen.getByLabelText('Email address'), 'x')
    expect(screen.queryByText(message)).not.toBeInTheDocument()
  })

  it('shows a field error reported by the server', async () => {
    const register = vi.fn().mockRejectedValue(
      new AuthError('invalid_input', {
        fieldErrors: { email: 'value is not a valid email address' },
      }),
    )
    renderApp('/register', fakeAuthService({ register }))

    await fillRegistration()

    expect(
      await screen.findByText('value is not a valid email address'),
    ).toBeInTheDocument()
  })
})

describe('ending a session', () => {
  it('signing out forgets the session, clears cached data and shows the login page', async () => {
    const signOut = vi.fn()
    const service = fakeAuthService({ restoreSession: async () => TEST_SESSION, signOut })
    const { router, queryClient } = renderApp(PROTECTED, service)
    queryClient.setQueryData(['tasks', 'list'], { items: ['private'] })
    queryClient.setQueryData(['stats'], { totalTasks: 5 })

    await userEvent.click(await screen.findByRole('button', { name: 'Sign out' }))

    expect(await screen.findByText('Sign in to your account')).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/login')
    expect(signOut).toHaveBeenCalledTimes(1)
    expect(queryClient.getQueryCache().getAll()).toHaveLength(0)
    // A deliberate sign-out is not reported as an expired session.
    expect(screen.queryByText(/session has expired/i)).not.toBeInTheDocument()
  })

  it('after signing out, the next sign-in starts at Overview, not back at Settings', async () => {
    const service = fakeAuthService({ restoreSession: async () => TEST_SESSION })
    const { router } = renderApp(PROTECTED, service)

    await userEvent.click(await screen.findByRole('button', { name: 'Sign out' }))
    await screen.findByText('Sign in to your account')

    expect(router.state.location.state).toBeNull()
  })

  it('ends the session when the token expiry time arrives', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    vi.setSystemTime(new Date('2026-12-07T15:00:00Z'))
    const signOut = vi.fn()
    const session = { ...TEST_SESSION, expiresAt: '2026-12-07T15:30:00.000Z' }
    const service = fakeAuthService({ restoreSession: async () => session, signOut })
    const { queryClient } = renderApp(PROTECTED, service)
    await screen.findByDisplayValue('me@example.com')
    queryClient.setQueryData(['stats'], { totalTasks: 5 })

    // One second before expiry: still signed in.
    await act(() => vi.advanceTimersByTimeAsync(30 * 60 * 1000 - 1000))
    expect(screen.getByDisplayValue('me@example.com')).toBeInTheDocument()

    await act(() => vi.advanceTimersByTimeAsync(1000))

    expect(await screen.findByRole('status')).toHaveTextContent(
      'Your session has expired. Sign in again to continue.',
    )
    expect(signOut).toHaveBeenCalledTimes(1)
    expect(queryClient.getQueryCache().getAll()).toHaveLength(0)
  })

  it('ends the session when the server rejects the token', async () => {
    const signOut = vi.fn()
    const service = fakeAuthService({ restoreSession: async () => TEST_SESSION, signOut })
    const { router } = renderApp(PROTECTED, service)
    await screen.findByDisplayValue('me@example.com')
    setAccessTokenProvider(() => 'revoked-token')
    stubFetch(() => jsonResponse({ detail: 'Not authenticated.' }, 401))

    await act(async () => {
      await apiRequest('/tasks').catch(() => {})
    })

    expect(await screen.findByRole('status')).toHaveTextContent(/session has expired/i)
    expect(signOut).toHaveBeenCalledTimes(1)
    // The page they were on is remembered for after they sign in again.
    expect(router.state.location.state).toEqual({ from: PROTECTED })
  })
})
