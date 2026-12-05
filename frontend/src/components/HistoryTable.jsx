import { ArrowRight, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { formatAmount, formatDate, formatDateTime, formatMargin, formatRate } from '../utils/format.js'

/**
 * Conversion records as a table. Market amount, given and profit are in the
 * target ("to") currency. With `onDelete`, each row gets a delete button
 * that asks for confirmation inside the row (no pop-up dialog).
 */
export default function HistoryTable({ rows, onDelete, deletingId = null, compact = false }) {
  const [confirmingId, setConfirmingId] = useState(null)

  return (
    <div className="table-scroll">
      <table className="data-table">
        <thead>
          <tr>
            <th scope="col">Date</th>
            <th scope="col">Pair</th>
            <th scope="col" className="numeric">Amount</th>
            <th scope="col" className="numeric">Rate</th>
            <th scope="col" className="numeric">Market amount</th>
            <th scope="col" className="numeric">Given</th>
            <th scope="col" className="numeric">Profit</th>
            {!compact && <th scope="col">Rate date</th>}
            {onDelete && (
              <th scope="col">
                <span className="visually-hidden">Actions</span>
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id}>
              <td className="nowrap">{formatDateTime(row.created_at)}</td>
              <td className="nowrap">
                <span className="pair-cell">
                  {row.from_currency}
                  <ArrowRight size={14} aria-label="to" />
                  {row.to_currency}
                </span>
              </td>
              <td className="numeric">{formatAmount(row.amount)}</td>
              <td className="numeric">{formatRate(row.exchange_rate)}</td>
              <td className="numeric">{formatAmount(row.converted_amount)}</td>
              <td className="numeric strong">{formatAmount(row.amount_given)}</td>
              <td className="numeric">
                {formatAmount(row.profit)} <span className="margin-note">({formatMargin(row.margin_percent)})</span>
              </td>
              {!compact && <td className="nowrap">{formatDate(row.rate_date)}</td>}
              {onDelete && (
                <td className="actions">
                  {confirmingId === row.id ? (
                    <span className="confirm-delete">
                      <button
                        type="button"
                        className="button button-danger button-small"
                        disabled={deletingId === row.id}
                        onClick={() => onDelete(row.id)}
                      >
                        {deletingId === row.id ? 'Deleting…' : 'Delete'}
                      </button>
                      <button type="button" className="button button-quiet button-small" onClick={() => setConfirmingId(null)}>
                        Cancel
                      </button>
                    </span>
                  ) : (
                    <button
                      type="button"
                      className="icon-button"
                      aria-label={`Delete conversion of ${row.amount} ${row.from_currency} to ${row.to_currency}`}
                      title="Delete"
                      onClick={() => setConfirmingId(row.id)}
                    >
                      <Trash2 size={16} aria-hidden="true" />
                    </button>
                  )}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
