import { useId, useState } from 'react'
import { useElementWidth } from '../hooks/useElementWidth.js'
import { formatCount } from '../utils/format.js'

const HEIGHT = 250
const MARGIN = { top: 64, right: 4, bottom: 30, left: 36 }
const FULL_NAMES = ['Mondays', 'Tuesdays', 'Wednesdays', 'Thursdays', 'Fridays', 'Saturdays', 'Sundays']

/** Integer axis: 0..max in at most 4 clean steps. */
function integerTicks(maxValue) {
  const step = Math.max(1, Math.ceil(maxValue / 4))
  const top = Math.max(step, Math.ceil(maxValue / step) * step)
  const ticks = []
  for (let value = 0; value <= top; value += step) ticks.push(value)
  return { ticks, top }
}

/** Column with rounded top corners and a square base. */
function columnPath(x, y, width, height, radius) {
  const r = Math.min(radius, width / 2, height)
  const bottom = y + height
  return `M${x},${bottom}V${y + r}Q${x},${y} ${x + r},${y}H${x + width - r}Q${x + width},${y} ${x + width},${y + r}V${bottom}Z`
}

/**
 * Conversions per weekday. The busiest day is highlighted (dark fill plus a
 * hatch pattern, so it does not rely on colour alone) and labelled by default;
 * hovering or arrow keys move the label to any other day.
 */
export default function WeekdayBars({ days, weeks }) {
  const [ref, width] = useElementWidth()
  const [activeIndex, setActiveIndex] = useState(null)
  // useId() can contain ":" or "«»", which break url(#...) references in SVG.
  const hatchId = `hatch-${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`

  const counts = days.map((day) => day.count)
  const peak = Math.max(...counts)
  const peakIndex = peak > 0 ? counts.indexOf(peak) : null
  const shownIndex = activeIndex ?? peakIndex
  const { ticks, top } = integerTicks(peak)

  const plotWidth = Math.max(0, width - MARGIN.left - MARGIN.right)
  const plotHeight = HEIGHT - MARGIN.top - MARGIN.bottom
  const band = plotWidth / days.length
  const barWidth = Math.min(40, band * 0.56)
  const y = (value) => MARGIN.top + plotHeight - (value / top) * plotHeight
  const barX = (index) => MARGIN.left + band * index + (band - barWidth) / 2

  function handleKeyDown(event) {
    const current = shownIndex ?? 0
    const moves = { ArrowLeft: current - 1, ArrowRight: current + 1, Home: 0, End: days.length - 1 }
    if (event.key in moves) {
      event.preventDefault()
      setActiveIndex(Math.min(days.length - 1, Math.max(0, moves[event.key])))
    }
  }

  const shown = shownIndex !== null ? days[shownIndex] : null

  return (
    <div
      ref={ref}
      className="weekday-bars"
      tabIndex={0}
      aria-label={`Conversions by weekday over the last ${weeks} weeks. Use the arrow keys to read each day.`}
      onKeyDown={handleKeyDown}
      onBlur={() => setActiveIndex(null)}
    >
      {width > 0 && (
        <svg width={width} height={HEIGHT} aria-hidden="true" onPointerLeave={() => setActiveIndex(null)}>
          <defs>
            <pattern id={hatchId} width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
              <line x1="0" y1="0" x2="0" y2="7" className="bar-hatch-line" />
            </pattern>
          </defs>

          {ticks.map((tick) => (
            <g key={tick}>
              <line className="chart-grid" x1={MARGIN.left} x2={width - MARGIN.right} y1={y(tick)} y2={y(tick)} />
              <text className="chart-axis-label" x={MARGIN.left - 10} y={y(tick)} textAnchor="end" dominantBaseline="middle">
                {formatCount(tick)}
              </text>
            </g>
          ))}

          {days.map((day, index) => {
            const isPeak = index === peakIndex
            const height = y(0) - y(day.count)
            return (
              <g key={day.weekday}>
                {day.count > 0 && (
                  <>
                    <path
                      d={columnPath(barX(index), y(day.count), barWidth, height, 8)}
                      className={isPeak ? 'bar-column is-peak' : index === activeIndex ? 'bar-column is-active' : 'bar-column'}
                    />
                    {isPeak && <path d={columnPath(barX(index), y(day.count), barWidth, height, 8)} fill={`url(#${hatchId})`} />}
                  </>
                )}
                <text
                  className={index === shownIndex ? 'chart-axis-label is-strong' : 'chart-axis-label'}
                  x={MARGIN.left + band * index + band / 2}
                  y={HEIGHT - 8}
                  textAnchor="middle"
                >
                  {day.label}
                </text>
                {/* Whole column band is the hover target, not just the bar. */}
                <rect
                  className="chart-hit-area"
                  x={MARGIN.left + band * index}
                  y={MARGIN.top - 8}
                  width={band}
                  height={plotHeight + 8}
                  onPointerEnter={() => setActiveIndex(index)}
                />
              </g>
            )
          })}
        </svg>
      )}

      {shown && width > 0 && (
        <div
          className="bar-tooltip"
          style={{
            left: Math.min(Math.max(barX(shownIndex) + barWidth / 2, 90), width - 90),
            top: Math.max(y(shown.count) - 58, 0),
          }}
          aria-hidden="true"
        >
          <strong>
            <span className="tooltip-dot" />
            {formatCount(shown.count)} {shown.count === 1 ? 'conversion' : 'conversions'}
          </strong>
          <span>
            {FULL_NAMES[shownIndex]}, last {weeks} weeks
          </span>
        </div>
      )}

      {/* The same numbers as text, for screen readers. */}
      <table className="visually-hidden">
        <caption>Conversions by weekday, last {weeks} weeks</caption>
        <tbody>
          {days.map((day, index) => (
            <tr key={day.weekday}>
              <th scope="row">{FULL_NAMES[index]}</th>
              <td>{day.count}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
