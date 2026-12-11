import { describe, expect, it } from 'vitest'

import { clearSession, loadSession, saveSession } from './tokenStorage'

const NOW = 1_800_000_000_000
const session = {
  accessToken: 'header.payload.signature',
  expiresAt: NOW + 30 * 60 * 1000,
  signedInAt: new Date(NOW).toISOString(),
}

describe('tokenStorage', () => {
  it('round-trips a session through sessionStorage', () => {
    saveSession(session)

    expect(loadSession(NOW)).toEqual(session)
  })

  it('uses sessionStorage, not localStorage', () => {
    saveSession(session)

    expect(sessionStorage.length).toBe(1)
    expect(localStorage.length).toBe(0)
  })

  it('stores only the token and two timestamps', () => {
    saveSession(session)

    const stored = JSON.parse(sessionStorage.getItem('worklog.session')!)
    expect(Object.keys(stored).sort()).toEqual(['accessToken', 'expiresAt', 'signedInAt'])
  })

  it('returns nothing when there is no session', () => {
    expect(loadSession(NOW)).toBeNull()
  })

  it('treats a session as valid until its expiry time and not after', () => {
    saveSession(session)

    expect(loadSession(session.expiresAt - 1)).not.toBeNull()
    expect(loadSession(session.expiresAt)).toBeNull()
  })

  it('removes an expired session from storage', () => {
    saveSession(session)

    loadSession(session.expiresAt + 1)

    expect(sessionStorage.length).toBe(0)
  })

  it.each([
    'not json',
    '{}',
    '{"accessToken":"","expiresAt":9999999999999,"signedInAt":"x"}',
    '{"accessToken":"t","expiresAt":"soon","signedInAt":"x"}',
    'null',
  ])('discards malformed content %j', (raw) => {
    sessionStorage.setItem('worklog.session', raw)

    expect(loadSession(NOW)).toBeNull()
    expect(sessionStorage.length).toBe(0)
  })

  it('clears the session', () => {
    saveSession(session)

    clearSession()

    expect(loadSession(NOW)).toBeNull()
  })
})
