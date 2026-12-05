import { ChartSpline, Coins, DollarSign, Euro, JapaneseYen, PoundSterling } from 'lucide-react'
import { formatRate, splitQuote } from '../utils/format.js'
import ChangePill from './ChangePill.jsx'

const ICONS = { EUR: Euro, GBP: PoundSterling, JPY: JapaneseYen, USD: DollarSign }

/**
 * Headline card for one currency pair: rate, change since the previous
 * published rate, and the previous rate for comparison. The price shows the
 * "big figure" lighter and the pips darker, as FX quotes are read.
 */
export default function PairKpi({ pair, tone, selected, onSelect }) {
  const Icon = ICONS[pair.base === 'USD' ? pair.quote : pair.base] ?? Coins
  const { bigFigure, pips, pipette } = splitQuote(pair.rate, pair.quote)

  return (
    <article className="kpi-card">
      <div className="kpi-head">
        <span className={`icon-badge tone-${tone}`}>
          <Icon size={18} aria-hidden="true" />
        </span>
        <h2 className="kpi-title">{pair.pair}</h2>
        <button
          type="button"
          className="round-button"
          aria-pressed={selected}
          aria-label={`Show ${pair.pair} in the rate trend chart`}
          title="Show in chart"
          onClick={() => onSelect(pair)}
        >
          <ChartSpline size={16} aria-hidden="true" />
        </button>
      </div>
      <div className="kpi-body">
        <p className="kpi-value" aria-label={formatRate(pair.rate)}>
          <span className="big-figure" aria-hidden="true">{bigFigure}</span>
          <span aria-hidden="true">
            {pips}
            {pipette}
          </span>
        </p>
        <ChangePill value={pair.change_percent} />
        <p className="kpi-compare">Previous {formatRate(pair.previous_rate)}</p>
      </div>
    </article>
  )
}
