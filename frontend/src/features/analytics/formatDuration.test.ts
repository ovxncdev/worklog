import { describe, expect, it } from 'vitest'

import { formatDurationSeconds } from './formatDuration'

describe('formatDurationSeconds', () => {
  it.each([
    [0, '1 min'],
    [59, '1 min'],
    [90, '2 min'],
    [25 * 60, '25 min'],
    [3600, '1 hour'],
    [2 * 3600, '2 hours'],
    [5.5 * 3600, '5.5 hours'],
    [24 * 3600, '1 day'],
    [285_120, '3.3 days'],
    [14 * 24 * 3600, '14 days'],
  ])('%d seconds -> %s', (seconds, text) => {
    expect(formatDurationSeconds(seconds)).toBe(text)
  })

  it('takes seconds, not milliseconds', () => {
    // The API reports 7200 for two hours. Read as milliseconds that would
    // be 7.2 seconds and display as "1 min".
    expect(formatDurationSeconds(7200)).toBe('2 hours')
  })
})
