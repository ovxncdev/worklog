const dateFormatter = new Intl.DateTimeFormat('en-CA', {
  year: 'numeric',
  month: 'short',
  day: 'numeric',
})

/** Formats an ISO timestamp as a short local date, e.g. "Dec 7, 2026". */
export function formatDate(isoTimestamp: string): string {
  return dateFormatter.format(new Date(isoTimestamp))
}
