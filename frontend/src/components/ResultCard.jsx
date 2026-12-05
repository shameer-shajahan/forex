import { ArrowLeftRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { formatAmount, formatDate, formatDateTime, formatMargin, formatRate } from '../utils/format.js'
import { EmptyState } from './Feedback.jsx'

/**
 * The outcome of a conversion at the exchange office: what to give the
 * customer (the market amount minus the office margin), the market amount,
 * the office's profit, and the rates used.
 */
export default function ResultCard({ result }) {
  if (!result) {
    return (
      <EmptyState icon={ArrowLeftRight} title="No conversion yet">
        Enter an amount, choose two currencies and select Convert.
      </EmptyState>
    )
  }

  const { from_currency: from, to_currency: to } = result
  const margin = formatMargin(result.margin_percent)
  const noMargin = Number(result.margin_percent) === 0

  return (
    <div className="result" aria-live="polite">
      <p className="result-source">
        For {formatAmount(result.amount)} {from}, give the customer
      </p>
      <p className="result-amount">
        {formatAmount(result.amount_given)} <span>{to}</span>
      </p>

      <dl className="result-details">
        <div>
          <dt>Market amount</dt>
          <dd>
            {formatAmount(result.converted_amount)} {to}
          </dd>
        </div>
        <div>
          <dt>Office profit ({margin})</dt>
          <dd>
            {formatAmount(result.profit)} {to}
          </dd>
        </div>
        <div>
          <dt>Office rate</dt>
          <dd>
            1 {from} = {formatRate(result.office_rate)} {to}
          </dd>
        </div>
        <div>
          <dt>Market rate</dt>
          <dd>
            1 {from} = {formatRate(result.exchange_rate)} {to}
          </dd>
        </div>
        <div>
          <dt>Rate date</dt>
          <dd>{formatDate(result.rate_date)}</dd>
        </div>
        <div>
          <dt>Converted</dt>
          <dd>{formatDateTime(result.created_at)}</dd>
        </div>
      </dl>

      <p className="result-note">
        {noMargin ? (
          <>
            No office margin is set, so the customer gets the full market amount.{' '}
            <Link to="/settings">Set a margin</Link>
          </>
        ) : (
          <>The market amount uses the Twelve Data mid-market rate; the customer gets it minus your {margin} margin.</>
        )}
      </p>
    </div>
  )
}
