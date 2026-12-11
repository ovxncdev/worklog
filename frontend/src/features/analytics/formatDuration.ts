const SECONDS_PER_MINUTE = 60
const SECONDS_PER_HOUR = 60 * SECONDS_PER_MINUTE
const SECONDS_PER_DAY = 24 * SECONDS_PER_HOUR

const oneDecimal = new Intl.NumberFormat('en-CA', { maximumFractionDigits: 1 })

/**
 * Formats a duration given in SECONDS, in the largest sensible unit:
 * "25 min", "5.5 hours", "3.3 days".
 *
 * The API reports durations in seconds (`average_completion_seconds`).
 * JavaScript dates work in milliseconds, so the unit is in the function
 * name to keep the two from being mixed up.
 */
export function formatDurationSeconds(seconds: number): string {
  if (seconds < SECONDS_PER_HOUR) {
    const minutes = Math.max(1, Math.round(seconds / SECONDS_PER_MINUTE))
    return `${minutes} min`
  }
  if (seconds < SECONDS_PER_DAY) {
    const hours = oneDecimal.format(seconds / SECONDS_PER_HOUR)
    return `${hours} ${hours === '1' ? 'hour' : 'hours'}`
  }
  const days = oneDecimal.format(seconds / SECONDS_PER_DAY)
  return `${days} ${days === '1' ? 'day' : 'days'}`
}
