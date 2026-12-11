const oneDecimal = new Intl.NumberFormat('en-CA', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
})

/** Formats an expected count, e.g. "0.4". Predictions are averages. */
export function formatPrediction(value: number): string {
  return oneDecimal.format(value)
}
