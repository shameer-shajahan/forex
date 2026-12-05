import { useMemo, useState } from 'react'
import { useElementWidth } from '../hooks/useElementWidth.js'
import { formatDate, formatRate, formatShortDate, parseDate } from '../utils/format.js'

const HEIGHT = 260
const MARGIN = { top: 16, right: 76, bottom: 30, left: 60 }

/** Round a raw step up to 1, 2 or 5 times a power of ten (0.01, 0.02, 0.05, 0.1, ...). */
function niceStep(rawStep) {
  const exponent = Math.floor(Math.log10(rawStep))
  const fraction = rawStep / 10 ** exponent
  const nice = fraction <= 1 ? 1 : fraction <= 2 ? 2 : fraction <= 5 ? 5 : 10
  return nice * 10 ** exponent
}

function buildScale(values) {
  let min = Math.min(...values)
  let max = Math.max(...values)
  if (min === max) {
    const pad = Math.abs(min) * 0.01 || 1
    min -= pad
    max += pad
  }
  const step = niceStep((max - min) / 4)
  const low = Math.floor(min / step) * step
  const high = Math.ceil(max / step) * step
  const ticks = []
  for (let value = low; value <= high + step / 2; value += step) {
    ticks.push(Number(value.toFixed(12)))
  }
  const decimals = Math.max(0, -Math.floor(Math.log10(step)))
  return { low, high, ticks, decimals }
}

/**
 * Line chart of one currency pair over time.
 * - Hover (or focus + arrow keys) shows a crosshair and the rate for that day.
 * - The parent offers a table view, so no value is only reachable by hovering.
 * Rates are converted to floats here only to compute pixel positions.
 */
export default function RateChart({ points, pairLabel, refreshing = false }) {
  const [ref, width] = useElementWidth()
  const [activeIndex, setActiveIndex] = useState(null)

  const chart = useMemo(() => {
    if (width < 120 || points.length === 0) return null
    const values = points.map((point) => Number(point.rate))
    const times = points.map((point) => parseDate(point.date).getTime())
    const { low, high, ticks, decimals } = buildScale(values)
    const plotWidth = width - MARGIN.left - MARGIN.right
    const plotHeight = HEIGHT - MARGIN.top - MARGIN.bottom
    const first = times[0]
    const last = times.at(-1)
    const x = (time) =>
      MARGIN.left + (last === first ? plotWidth / 2 : ((time - first) / (last - first)) * plotWidth)
    const y = (value) => MARGIN.top + ((high - value) / (high - low)) * plotHeight

    const coords = values.map((value, index) => [x(times[index]), y(value)])
    const line = coords.map(([cx, cy], i) => `${i ? 'L' : 'M'}${cx.toFixed(1)},${cy.toFixed(1)}`).join('')
    const bottom = MARGIN.top + plotHeight
    const area = `${line}L${coords.at(-1)[0].toFixed(1)},${bottom}L${coords[0][0].toFixed(1)},${bottom}Z`

    const labelCount = Math.max(2, Math.min(6, Math.floor(plotWidth / 90)))
    const xLabels = [...new Set(
      Array.from({ length: labelCount }, (_, i) => Math.round((i * (points.length - 1)) / (labelCount - 1))),
    )]

    return {
      coords,
      line,
      area,
      bottom,
      yTicks: ticks.map((value) => ({ value, y: y(value), label: value.toFixed(decimals) })),
      xLabels,
    }
  }, [width, points])

  function indexAtPointer(event) {
    const box = event.currentTarget.getBoundingClientRect()
    const pointerX = event.clientX - box.left
    let nearest = 0
    chart.coords.forEach(([cx], index) => {
      if (Math.abs(cx - pointerX) < Math.abs(chart.coords[nearest][0] - pointerX)) nearest = index
    })
    return nearest
  }

  function handleKeyDown(event) {
    if (!chart) return
    const lastIndex = points.length - 1
    const current = activeIndex ?? lastIndex
    const moves = { ArrowLeft: current - 1, ArrowRight: current + 1, Home: 0, End: lastIndex }
    if (event.key in moves) {
      event.preventDefault()
      setActiveIndex(Math.min(lastIndex, Math.max(0, moves[event.key])))
    }
  }

  const latest = points.at(-1)
  const active = activeIndex !== null && chart ? { point: points[activeIndex], at: chart.coords[activeIndex] } : null

  return (
    <div
      ref={ref}
      className={`rate-chart${refreshing ? ' is-refreshing' : ''}`}
      tabIndex={0}
      aria-label={`${pairLabel} chart. Use the left and right arrow keys to read each day's rate.`}
      onKeyDown={handleKeyDown}
      onBlur={() => setActiveIndex(null)}
    >
      {chart && (
        <svg width={width} height={HEIGHT} aria-hidden="true">
          {chart.yTicks.map((tick) => (
            <g key={tick.value}>
              <line className="chart-grid" x1={MARGIN.left} x2={width - MARGIN.right} y1={tick.y} y2={tick.y} />
              <text className="chart-axis-label" x={MARGIN.left - 10} y={tick.y} textAnchor="end" dominantBaseline="middle">
                {tick.label}
              </text>
            </g>
          ))}
          {chart.xLabels.map((index) => (
            <text
              key={index}
              className="chart-axis-label"
              x={chart.coords[index][0]}
              y={HEIGHT - 8}
              textAnchor={index === 0 ? 'start' : index === points.length - 1 ? 'end' : 'middle'}
            >
              {formatShortDate(points[index].date)}
            </text>
          ))}

          <path d={chart.area} className="chart-area" />
          <path d={chart.line} className="chart-line" />

          {/* Direct label on the latest value */}
          <circle cx={chart.coords.at(-1)[0]} cy={chart.coords.at(-1)[1]} r="4" className="chart-dot" />
          <text className="chart-end-label" x={chart.coords.at(-1)[0] + 10} y={chart.coords.at(-1)[1]} dominantBaseline="middle">
            {formatRate(latest.rate)}
          </text>

          {active && (
            <g className="chart-crosshair">
              <line x1={active.at[0]} x2={active.at[0]} y1={MARGIN.top} y2={chart.bottom} />
              <circle cx={active.at[0]} cy={active.at[1]} r="4" className="chart-dot" />
            </g>
          )}

          {/* Transparent hit area: the pointer only needs to be near a date. */}
          <rect
            className="chart-hit-area"
            x={MARGIN.left - 8}
            y={MARGIN.top}
            width={width - MARGIN.left - MARGIN.right + 16}
            height={chart.bottom - MARGIN.top}
            onPointerMove={(event) => setActiveIndex(indexAtPointer(event))}
            onPointerLeave={() => setActiveIndex(null)}
          />
        </svg>
      )}

      {active && (
        <div
          className="chart-tooltip"
          style={{
            left: Math.min(Math.max(active.at[0], 70), width - 70),
            top: Math.max(active.at[1] - 64, 0),
          }}
          aria-hidden="true"
        >
          <strong>{formatRate(active.point.rate)}</strong>
          <span>{formatDate(active.point.date)}</span>
        </div>
      )}
      {/* Keyboard users hear the selected day's value. */}
      <p className="visually-hidden" aria-live="polite">
        {active ? `${formatDate(active.point.date)}: ${formatRate(active.point.rate)}` : ''}
      </p>
    </div>
  )
}
