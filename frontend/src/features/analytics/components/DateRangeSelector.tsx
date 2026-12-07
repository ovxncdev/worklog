import { dateRangeOptions } from '../dateRanges'
import type { DateRangeDays } from '../dateRanges'

interface DateRangeSelectorProps {
  value: DateRangeDays
  onChange: (days: DateRangeDays) => void
}

/** Tabler segmented control for choosing the reporting period. */
export function DateRangeSelector({ value, onChange }: DateRangeSelectorProps) {
  return (
    <div className="nav nav-segmented" role="group" aria-label="Date range">
      {dateRangeOptions.map((days) => (
        <button
          key={days}
          type="button"
          className={`nav-link${days === value ? ' active' : ''}`}
          aria-pressed={days === value}
          aria-label={`Last ${days} days`}
          onClick={() => onChange(days)}
        >
          {/* "Last" is dropped on phones so the control fits beside the title. */}
          <span className="d-none d-sm-inline">Last&nbsp;</span>
          {days} days
        </button>
      ))}
    </div>
  )
}
