import type { ApexOptions } from 'apexcharts'
import 'apexcharts/bar'
import { useMemo } from 'react'
import Chart from 'react-apexcharts/core'

import type { DailyCount } from '../../analytics/taskStats'
import { chartColors } from '../chartTheme'

const CHART_HEIGHT = 240

const dayLabel = new Intl.DateTimeFormat('en-CA', {
  month: 'short',
  day: 'numeric',
})

interface CompletionHistoryChartProps {
  data: DailyCount[]
}

/** Bar chart of tasks completed per day. */
export function CompletionHistoryChart({ data }: CompletionHistoryChartProps) {
  const hasCompletions = data.some((day) => day.count > 0)

  const series = useMemo(
    () => [{ name: 'Completed tasks', data: data.map((day) => day.count) }],
    [data],
  )

  const options = useMemo<ApexOptions>(
    () => ({
      chart: {
        fontFamily: 'inherit',
        parentHeightOffset: 0,
        toolbar: { show: false },
        zoom: { enabled: false },
        animations: { enabled: false },
      },
      colors: [chartColors.primary],
      fill: { opacity: 1 },
      plotOptions: { bar: { columnWidth: '60%' } },
      dataLabels: { enabled: false },
      legend: { show: false },
      grid: {
        strokeDashArray: 4,
        padding: { top: -20, right: 0, bottom: -4, left: -4 },
      },
      xaxis: {
        categories: data.map((day) => dayLabel.format(day.date)),
        // One label roughly every five days keeps the axis readable.
        tickAmount: 6,
        labels: { rotate: 0, padding: 0 },
        axisBorder: { show: false },
        axisTicks: { show: false },
        tooltip: { enabled: false },
      },
      yaxis: {
        min: 0,
        // Counts are whole numbers; never show fractional gridlines.
        stepSize: 1,
        labels: { padding: 4, formatter: (value) => value.toFixed(0) },
      },
      // Fewer date labels on narrow screens so they do not overlap.
      responsive: [{ breakpoint: 576, options: { xaxis: { tickAmount: 3 } } }],
    }),
    [data],
  )

  if (!hasCompletions) {
    return (
      <div
        className="d-flex align-items-center justify-content-center text-secondary"
        style={{ height: CHART_HEIGHT }}
      >
        No tasks were completed in this period.
      </div>
    )
  }

  return (
    <Chart type="bar" height={CHART_HEIGHT} options={options} series={series} />
  )
}
