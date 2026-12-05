import { useState } from 'react'
import { formatCount } from '../utils/format.js'

const SIZE = 184
const OUTER = 88
const INNER = 60
const COLORS = ['var(--cat-1)', 'var(--cat-2)', 'var(--cat-3)', 'var(--cat-4)']

function point(radius, angle) {
  return [SIZE / 2 + radius * Math.cos(angle), SIZE / 2 + radius * Math.sin(angle)]
}

/** One ring segment between two angles (radians, 0 = 3 o'clock). */
function segmentPath(start, end) {
  const large = end - start > Math.PI ? 1 : 0
  const [x1, y1] = point(OUTER, start)
  const [x2, y2] = point(OUTER, end)
  const [x3, y3] = point(INNER, end)
  const [x4, y4] = point(INNER, start)
  return `M${x1},${y1}A${OUTER},${OUTER} 0 ${large} 1 ${x2},${y2}L${x3},${y3}A${INNER},${INNER} 0 ${large} 0 ${x4},${y4}Z`
}

/**
 * Donut of which currencies appear in conversions. Each conversion uses two
 * currencies, so the whole ring is 2 x total conversions. The top four keep
 * their own colour; everything else is folded into "Other".
 */
export default function CurrencyMix({ topCurrencies, totalConversions }) {
  const [activeKey, setActiveKey] = useState(null)
  const totalUses = totalConversions * 2

  const top = topCurrencies.slice(0, 4).map((currency, index) => ({
    key: currency.currency_code,
    label: currency.currency_code,
    name: currency.currency_name,
    value: currency.count,
    color: COLORS[index],
  }))
  const other = totalUses - top.reduce((sum, slice) => sum + slice.value, 0)
  const slices = other > 0
    ? [...top, { key: 'other', label: 'Other', name: 'All other currencies', value: other, color: 'var(--cat-other)' }]
    : top

  // Each segment starts where the previous one ended (first one at 12 o'clock).
  const segments = slices.reduce((list, slice) => {
    const start = list.length ? list.at(-1).end : -Math.PI / 2
    const end = start + (slice.value / totalUses) * Math.PI * 2
    return [...list, { ...slice, start, end, share: Math.round((slice.value / totalUses) * 100) }]
  }, [])
  const active = segments.find((segment) => segment.key === activeKey)

  return (
    <div className="currency-mix">
      <div className="donut">
        <svg width={SIZE} height={SIZE} viewBox={`0 0 ${SIZE} ${SIZE}`} aria-hidden="true">
          {segments.length === 1 ? (
            <circle cx={SIZE / 2} cy={SIZE / 2} r={(OUTER + INNER) / 2} fill="none"
              stroke={segments[0].color} strokeWidth={OUTER - INNER} />
          ) : (
            segments.map((segment) => (
              <path
                key={segment.key}
                d={segmentPath(segment.start, segment.end)}
                fill={segment.color}
                className={activeKey && activeKey !== segment.key ? 'donut-segment is-dimmed' : 'donut-segment'}
                onPointerEnter={() => setActiveKey(segment.key)}
                onPointerLeave={() => setActiveKey(null)}
              />
            ))
          )}
        </svg>
        <div className="donut-center">
          <strong>{active ? `${active.share}%` : formatCount(totalConversions)}</strong>
          <span>{active ? active.name : totalConversions === 1 ? 'conversion' : 'conversions'}</span>
        </div>
      </div>

      <ul className="legend">
        {segments.map((segment) => (
          <li
            key={segment.key}
            onPointerEnter={() => setActiveKey(segment.key)}
            onPointerLeave={() => setActiveKey(null)}
          >
            <span className="legend-dot" style={{ background: segment.color }} aria-hidden="true" />
            <span className="legend-label" title={segment.name}>{segment.label}</span>
            <span className="legend-value">
              {segment.share}% <span className="muted">({formatCount(segment.value)})</span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}
