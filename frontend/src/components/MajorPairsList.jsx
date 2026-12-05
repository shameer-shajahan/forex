import { formatRate } from '../utils/format.js'
import ChangePill from './ChangePill.jsx'
import Sparkline from './Sparkline.jsx'

/** All major pairs as rows: name, two-week trend, latest rate and change. Click to chart one. */
export default function MajorPairsList({ pairs, selectedPair, onSelect }) {
  return (
    <ul className="pair-rows">
      {pairs.map((pair) => (
        <li key={pair.pair}>
          <button
            type="button"
            className="pair-row"
            aria-pressed={pair.pair === selectedPair}
            onClick={() => onSelect(pair)}
          >
            <span className="pair-row-name">{pair.pair}</span>
            <Sparkline points={pair.history} label={`${pair.pair} over the last ${pair.history.length} days`} />
            <span className="pair-row-rate">{formatRate(pair.rate)}</span>
            <ChangePill value={pair.change_percent} />
          </button>
        </li>
      ))}
    </ul>
  )
}
