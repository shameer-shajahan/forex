import { ArrowDownRight, ArrowUpRight, Minus } from 'lucide-react'
import { useState } from 'react'
import { useApi } from '../hooks/useApi.js'
import { api } from '../services/api.js'
import { direction, formatDate, formatPercent, formatRate } from '../utils/format.js'
import CurrencySelector from './CurrencySelector.jsx'
import { ErrorMessage } from './Feedback.jsx'
import Loading from './Loading.jsx'
import RateChart from './RateChart.jsx'

const PERIODS = [
  { days: 7, label: '7D' },
  { days: 30, label: '1M' },
  { days: 90, label: '3M' },
  { days: 365, label: '1Y' },
]

const CHANGE_ICON = { 1: ArrowUpRight, 0: Minus, '-1': ArrowDownRight }

/**
 * Rate history chart for one pair, with pair and period controls.
 *
 * `reloadKey`: change it to fetch again (the dashboard's "Try again").
 * `serverDown`: the page already shows that the server is unreachable, so
 * this panel shows a quiet note instead of repeating the error.
 */
export default function RateTrend({ from, to, onPairChange, currencies, reloadKey = 0, serverDown = false }) {
  const [days, setDays] = useState(30)
  const [showTable, setShowTable] = useState(false)
  const samePair = from === to
  const history = useApi(
    (config) => (samePair ? Promise.resolve(null) : api.getRateHistory(from, to, days, config)),
    [from, to, days, reloadKey],
  )
  const data = history.data
  const changeDirection = data ? direction(data.change_percent) : 0
  const ChangeIcon = CHANGE_ICON[changeDirection]

  return (
    <section className="panel" aria-labelledby="trend-title">
      <div className="panel-head">
        <h2 id="trend-title">
          {from}/{to} rate trend
        </h2>
        <div className="segmented" role="group" aria-label="Period">
          {PERIODS.map((period) => (
            <button
              key={period.days}
              type="button"
              aria-pressed={days === period.days}
              aria-label={`Last ${period.days} days`}
              onClick={() => setDays(period.days)}
            >
              {period.label}
            </button>
          ))}
        </div>
      </div>

      <div className="trend-controls">
        <CurrencySelector id="trend-from" label="Base" value={from} currencies={currencies}
          onChange={(value) => onPairChange({ from: value, to })} />
        <CurrencySelector id="trend-to" label="Quote" value={to} currencies={currencies}
          onChange={(value) => onPairChange({ from, to: value })} />
      </div>

      {samePair && <p className="field-error">Choose two different currencies to see a trend.</p>}
      {serverDown && !data && history.error ? (
        <p className="muted panel-note">The rate history is unavailable right now.</p>
      ) : (
        <ErrorMessage error={history.error} onRetry={history.reload} compact />
      )}
      {!data && history.loading && <Loading label="Loading rate history…" />}

      {data && !samePair && (
        <>
          <dl className="trend-stats">
            <div>
              <dt>Latest</dt>
              <dd>{formatRate(data.end_rate)}</dd>
            </div>
            <div>
              <dt>Change ({data.days} days)</dt>
              <dd className={`delta is-${['down', 'flat', 'up'][changeDirection + 1]}`}>
                <ChangeIcon size={16} aria-hidden="true" />
                {formatPercent(data.change_percent)}
              </dd>
            </div>
            <div>
              <dt>High</dt>
              <dd>{formatRate(data.high)}</dd>
            </div>
            <div>
              <dt>Low</dt>
              <dd>{formatRate(data.low)}</dd>
            </div>
          </dl>

          <RateChart
            points={data.points}
            pairLabel={`${data.from_currency}/${data.to_currency} over ${data.days} days`}
            refreshing={history.loading}
          />

          <div className="panel-foot">
            <p>
              1 {data.from_currency} in {data.to_currency}, daily closing rates from{' '}
              {formatDate(data.points[0].date)} to {formatDate(data.points.at(-1).date)}.
            </p>
            <button type="button" className="text-button" aria-expanded={showTable} onClick={() => setShowTable((v) => !v)}>
              {showTable ? 'Hide data table' : 'Show data table'}
            </button>
          </div>

          {showTable && (
            <div className="table-scroll table-scroll-tall">
              <table className="data-table">
                <caption className="visually-hidden">Daily {data.from_currency}/{data.to_currency} rates</caption>
                <thead>
                  <tr>
                    <th scope="col">Date</th>
                    <th scope="col" className="numeric">Rate</th>
                  </tr>
                </thead>
                <tbody>
                  {[...data.points].reverse().map((point) => (
                    <tr key={point.date}>
                      <td>{formatDate(point.date)}</td>
                      <td className="numeric">{formatRate(point.rate)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  )
}
