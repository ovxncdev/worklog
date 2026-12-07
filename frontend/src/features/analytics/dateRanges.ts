/** The reporting periods offered on the Analytics page, in days. */
export const dateRangeOptions = [7, 30, 90] as const

export type DateRangeDays = (typeof dateRangeOptions)[number]
