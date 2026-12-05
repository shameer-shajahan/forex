import { useElementWidth } from '../hooks/useElementWidth.js'

const HEIGHT = 34
const PAD = 5 // room for the end dot and its ring

/**
 * A small trend line without axes (used on the quote board).
 * Numbers are converted to floats here only to compute pixel positions.
 */
export default function Sparkline({ points, label }) {
  const [ref, width] = useElementWidth()

  let line = null
  let end = null
  if (width > 0 && points.length > 1) {
    const values = points.map((point) => Number(point.rate))
    const min = Math.min(...values)
    const max = Math.max(...values)
    const range = max - min || 1
    const coords = values.map((value, index) => [
      PAD + (index / (values.length - 1)) * (width - PAD * 2),
      PAD + ((max - value) / range) * (HEIGHT - PAD * 2),
    ])
    line = coords.map(([x, y], index) => `${index ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`).join('')
    end = coords.at(-1)
  }

  return (
    <div ref={ref} className="sparkline">
      <svg width={width} height={HEIGHT} role="img" aria-label={label}>
        {line && (
          <>
            <path d={line} className="sparkline-line" />
            <circle cx={end[0]} cy={end[1]} r="4" className="sparkline-dot" />
          </>
        )}
      </svg>
    </div>
  )
}
