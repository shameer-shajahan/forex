import { ArrowLeftRight } from 'lucide-react'
import { formatAmount, formatDate, formatDateTime, formatRate } from '../utils/format.js'
import { EmptyState } from './Feedback.jsx'

/** The outcome of a conversion: converted amount, both rates and the rate's date. */
export default function ResultCard({ result }) {
  if (!result) {
    return (
      <EmptyState icon={ArrowLeftRight} title="No conversion yet">
        Enter an amount, choose two currencies and select Convert.
      </EmptyState>
    )
  }

  const { from_currency: from, to_currency: to } = result

  return (
    <div className="result" aria-live="polite">
      <p className="result-source">
        {formatAmount(result.amount)} {from} =
      </p>
      <p className="result-amount">
        {formatAmount(result.converted_amount)} <span>{to}</span>
      </p>

      <dl className="result-details">
        <div>
          <dt>Exchange rate</dt>
          <dd>
            1 {from} = {formatRate(result.exchange_rate)} {to}
          </dd>
        </div>
        <div>
          <dt>Inverse rate</dt>
          <dd>
            1 {to} = {formatRate(result.inverse_rate)} {from}
          </dd>
        </div>
        <div>
          <dt>Rate published for</dt>
          <dd>{formatDate(result.rate_date)}</dd>
        </div>
        <div>
          <dt>Converted</dt>
          <dd>{formatDateTime(result.created_at)}</dd>
        </div>
      </dl>

      <p className="result-note">
        Calculated from the Twelve Data mid-market rate. Banks and brokers apply their own buy and
        sell prices, so an actual exchange will differ.
      </p>
    </div>
  )
}
