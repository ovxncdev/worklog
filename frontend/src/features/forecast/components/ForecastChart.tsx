import type { ApexOptions } from 'apexcharts'
import 'apexcharts/features/annotations'
import 'apexcharts/features/legend'
import 'apexcharts/line'
import { useMemo } from 'react'
import Chart from 'react-apexcharts/core'

import { chartColors, xAxisCrosshairs } from '../../analytics/chartTheme'
import type { DailyCount } from '../../analytics/types'
import { formatPrediction } from '../formatPrediction'
import type { ForecastDay } from '../types'

const CHART_HEIGHT = 288

const dayLabel = new Intl.DateTimeFormat('en-CA', {
  month: 'short',
  day: 'numeric',
})

/** Whole numbers as they are, averages to one decimal. */
const formatValue = (value: number) =>
  Number.isInteger(value) ? String(value) : formatPrediction(value)

interface ForecastChartProps {
  /**
   * Actual completions per day, oldest first, ending today. The last entry
   * is today so far; the forecast itself was calculated without it.
   */
  history: DailyCount[]
  /** Predicted completions per day, starting tomorrow. */
  forecast: ForecastDay[]
}

/**
 * Line chart with two separate series on one time axis: actual completions
 * as a solid grey line and predictions as a dashed blue line. The dashed
 * line starts at today's actual value so the two join, and a "Today" marker
 * shows where history ends.
 */
export function ForecastChart({ history, forecast }: ForecastChartProps) {
  const { series, options } = useMemo(() => {
    const categories = [...history, ...forecast].map((day) =>
      dayLabel.format(day.date),
    )
    const todayIndex = history.length - 1
    const todayLabel = categories[todayIndex]

    const chartSeries = [
      {
        name: 'Actual completions',
        data: [...history.map((day) => day.count), ...forecast.map(() => null)],
      },
      {
        name: 'Predicted completions',
        data: [
          // The dashed line starts from today's actual value so it joins the
          // grey line without a gap. That first point is only a visual
          // anchor: it is not a prediction, is hidden from the tooltip, and
          // is not part of the forecast values or totals.
          ...history.map((day, index) =>
            index === todayIndex ? day.count : null,
          ),
          ...forecast.map((day) => day.predicted),
        ],
      },
    ]

    const chartOptions: ApexOptions = {
      chart: {
        fontFamily: 'inherit',
        parentHeightOffset: 0,
        toolbar: { show: false },
        zoom: { enabled: false },
        animations: { enabled: false },
      },
      colors: [chartColors.neutralLine, chartColors.primary],
      stroke: { width: 2, curve: 'straight', dashArray: [0, 6] },
      // Marker size must stay uniform at 0. With per-series sizes ApexCharts
      // positions the hover crosshair from the static marker elements, which
      // exist only on predicted points, so it never tracked the history.
      // The dots on predicted points are drawn as discrete markers instead.
      markers: {
        size: 0,
        hover: { size: 4 },
        discrete: forecast.map((_, index) => ({
          seriesIndex: 1,
          dataPointIndex: history.length + index,
          size: 3,
          fillColor: chartColors.primary,
          strokeColor: chartColors.primary,
        })),
      },
      tooltip: {
        shared: true,
        intersect: false,
        y: {
          // Each day belongs to one series only. Returning nothing for the
          // other hides its row instead of showing a misleading zero. Today
          // is an actual value, so the anchor point of the predicted series
          // is hidden as well.
          formatter: (value: number | null | undefined, opts) =>
            value == null ||
            (opts?.seriesIndex === 1 && opts.dataPointIndex === todayIndex)
              ? (undefined as unknown as string)
              : formatValue(value),
        },
      },
      dataLabels: { enabled: false },
      legend: {
        show: true,
        position: 'bottom',
        offsetY: 8,
        markers: { size: 5, shape: 'circle', offsetX: -2 },
        itemMargin: { horizontal: 8, vertical: 4 },
      },
      grid: {
        strokeDashArray: 4,
        padding: { top: 0, right: 8, bottom: 0, left: 4 },
      },
      annotations: {
        xaxis: [
          {
            x: todayLabel,
            borderColor: chartColors.neutralLine,
            strokeDashArray: 3,
            label: {
              text: 'Today',
              orientation: 'horizontal',
              textAnchor: 'end',
              offsetX: -6,
              borderWidth: 0,
              style: { background: 'transparent', color: 'var(--tblr-secondary)' },
            },
          },
        ],
      },
      xaxis: {
        categories,
        tickAmount: Math.min(6, categories.length - 1),
        labels: { rotate: 0 },
        axisBorder: { show: false },
        axisTicks: { show: false },
        tooltip: { enabled: false },
        crosshairs: xAxisCrosshairs,
      },
      yaxis: {
        min: 0,
        labels: {
          padding: 4,
          formatter: formatValue,
        },
      },
      responsive: [{ breakpoint: 576, options: { xaxis: { tickAmount: 3 } } }],
    }

    return { series: chartSeries, options: chartOptions }
  }, [history, forecast])

  return (
    <Chart type="line" height={CHART_HEIGHT} options={options} series={series} />
  )
}
