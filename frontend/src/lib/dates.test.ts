import { describe, expect, it } from 'vitest'

import { browserTimeZone, parseCalendarDate } from './dates'

describe('parseCalendarDate', () => {
  it('reads a date as that calendar day at local midnight', () => {
    const date = parseCalendarDate('2026-12-07')

    // The local getters must give back exactly the day in the string. With
    // `new Date("2026-12-07")` they would give 6 December west of UTC.
    expect([date.getFullYear(), date.getMonth() + 1, date.getDate()]).toEqual([2026, 12, 7])
    expect([date.getHours(), date.getMinutes()]).toEqual([0, 0])
  })

  it('handles month and year boundaries', () => {
    expect(parseCalendarDate('2026-01-01').getMonth()).toBe(0)
    expect(parseCalendarDate('2026-12-31').getDate()).toBe(31)
    expect(parseCalendarDate('2028-02-29').getDate()).toBe(29)
  })

  it.each(['', '2026-12-7', '07/12/2026', '2026-12-07T00:00:00Z', 'tomorrow'])(
    'rejects %j',
    (value) => {
      expect(() => parseCalendarDate(value)).toThrow(/not a calendar date/i)
    },
  )
})

describe('browserTimeZone', () => {
  it('returns an IANA zone name', () => {
    expect(browserTimeZone()).toMatch(/^[A-Za-z_]+(\/[A-Za-z_+-]+)*$/)
  })
})
