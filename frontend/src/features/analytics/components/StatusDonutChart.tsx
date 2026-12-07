import type { ApexOptions } from 'apexcharts'
import 'apexcharts/donut'
import 'apexcharts/features/legend'
import { useMemo } from 'react'
import Chart from 'react-apexcharts/core'

import type { StatusCount } from '../taskStats'
import { statusLabels } from '../../tasks/taskOptions'
import type { TaskStatus } from '../../tasks/types'
import { chartColors } from '../chartTheme'

const CHART_HEIGHT = 240

const statusColors: Record<TaskStatus, string> = {
  todo: chartColors.neutral,
  in_progress: chartColors.primaryLight,
  done: chartColors.primary,
}

interface StatusDonutChartProps {
  data: StatusCount[]
  /** Shown instead of the chart when every count is zero. */
  emptyMessage?: string
}

/** Donut chart of how tasks are split across statuses. */
export function StatusDonutChart({
  data,
  emptyMessage = 'No tasks yet.',
}: StatusDonutChartProps) {
  const hasTasks = data.some((entry) => entry.count > 0)

  const series = useMemo(() => data.map((entry) => entry.count), [data])

  const options = useMemo<ApexOptions>(
    () => ({
      chart: {
        fontFamily: 'inherit',
        parentHeightOffset: 0,
        animations: { enabled: false },
      },
      labels: data.map((entry) => statusLabels[entry.status]),
      colors: data.map((entry) => statusColors[entry.status]),
      dataLabels: { enabled: false },
      legend: {
        show: true,
        position: 'bottom',
        offsetY: 8,
        markers: { size: 5, shape: 'circle', offsetX: -2 },
        itemMargin: { horizontal: 8, vertical: 4 },
      },
      tooltip: { fillSeriesColor: false },
    }),
    [data],
  )

  if (!hasTasks) {
    return (
      <div
        className="d-flex align-items-center justify-content-center text-secondary"
        style={{ height: CHART_HEIGHT }}
      >
        {emptyMessage}
      </div>
    )
  }

  return (
    <Chart type="donut" height={CHART_HEIGHT} options={options} series={series} />
  )
}
