import { formatPrediction } from '../formatPrediction'
import type { ForecastDay } from '../types'

const dateFormat = new Intl.DateTimeFormat('en-CA', {
  year: 'numeric',
  month: 'short',
  day: 'numeric',
})
const weekdayFormat = new Intl.DateTimeFormat('en-CA', { weekday: 'long' })

interface ForecastTableProps {
  days: ForecastDay[]
}

/** One row per predicted day. */
export function ForecastTable({ days }: ForecastTableProps) {
  return (
    <div className="table-responsive">
      <table className="table table-vcenter card-table">
        <thead>
          <tr>
            <th>Date</th>
            <th>Weekday</th>
            <th className="text-end text-wrap">Predicted completions</th>
          </tr>
        </thead>
        <tbody>
          {days.map((day) => (
            <tr key={day.date.getTime()}>
              <td className="text-nowrap">{dateFormat.format(day.date)}</td>
              <td className="text-secondary">{weekdayFormat.format(day.date)}</td>
              <td className="text-end">{formatPrediction(day.predicted)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
