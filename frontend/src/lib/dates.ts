/*
 * Calendar dates from the API.
 *
 * The analytics and forecast endpoints return dates as "YYYY-MM-DD": a
 * calendar day in the time zone the request asked for, with no time and no
 * offset. `new Date("2026-12-07")` would read that as midnight UTC, which
 * is still 6 December in Toronto, so every chart label would be a day
 * early. These helpers keep a calendar date a calendar date.
 */

const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})$/

/** "2026-12-07" as local midnight on 7 December, whatever the time zone. */
export function parseCalendarDate(isoDate: string): Date {
  const match = ISO_DATE.exec(isoDate)
  if (!match) {
    throw new Error(`Not a calendar date: ${isoDate}`)
  }
  const [, year, month, day] = match
  return new Date(Number(year), Number(month) - 1, Number(day))
}

/**
 * The browser's IANA time zone, e.g. "America/Toronto". Sent to the API so
 * that "today" and each day's bucket match what the user sees.
 */
export function browserTimeZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
  } catch {
    return 'UTC'
  }
}
