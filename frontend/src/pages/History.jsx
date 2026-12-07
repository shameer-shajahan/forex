import { History as HistoryIcon, SearchX } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import CurrencySelector from '../components/CurrencySelector.jsx'
import { EmptyState, ErrorMessage } from '../components/Feedback.jsx'
import Header from '../components/Header.jsx'
import HistoryTable from '../components/HistoryTable.jsx'
import Loading from '../components/Loading.jsx'
import Pagination from '../components/Pagination.jsx'
import { useApi } from '../hooks/useApi.js'
import { useCurrencies } from '../hooks/useCurrencies.js'
import { api } from '../services/api.js'
import { formatAmount, formatCount, formatDate, formatMargin, todayISO } from '../utils/format.js'

const PAGE_SIZE = 10
const NO_FILTERS = { fromCurrency: '', toCurrency: '', dateFrom: '', dateTo: '' }
// The range the API accepts.
const EARLIEST_DATE = '2000-01-01'
const LATEST_DATE = '2100-12-31'

/** "Today", "6 Dec 2026", "1 Dec 2026 – 6 Dec 2026", "From 1 Dec 2026", "All time" */
function periodLabel({ dateFrom, dateTo }) {
  if (dateFrom && dateFrom === dateTo) return dateFrom === todayISO() ? 'Today' : formatDate(dateFrom)
  if (dateFrom && dateTo) return `${formatDate(dateFrom)} – ${formatDate(dateTo)}`
  if (dateFrom) return `From ${formatDate(dateFrom)}`
  if (dateTo) return `Until ${formatDate(dateTo)}`
  return 'All time'
}

/** A dash for "nothing in this direction", read out as "none". */
function Dash() {
  return (
    <>
      <span aria-hidden="true">—</span>
      <span className="visually-hidden">none</span>
    </>
  )
}

/**
 * In, out, profit and margin per currency for every transaction that matches
 * the filters (all pages). Amounts are never added across currencies.
 */
function PeriodSummary({ filters, summary }) {
  const count = summary.transactions
  return (
    <div className="history-summary">
      <p className="history-summary-title">
        <strong>{periodLabel(filters)}</strong> · {formatCount(count)} {count === 1 ? 'transaction' : 'transactions'}
      </p>
      <div className="table-scroll">
        <table className="data-table summary-table">
          <caption className="visually-hidden">Cash in, cash out and profit per currency</caption>
          <thead>
            <tr>
              <th scope="col">Currency</th>
              <th scope="col" className="numeric">In (received)</th>
              <th scope="col" className="numeric">Out (given)</th>
              <th scope="col" className="numeric">Profit</th>
              <th scope="col" className="numeric">Margin</th>
            </tr>
          </thead>
          <tbody>
            {summary.by_currency.map((row) => (
              <tr key={row.currency}>
                <th scope="row">{row.currency}</th>
                <td className="numeric">{row.transactions_in ? formatAmount(row.amount_received) : <Dash />}</td>
                <td className="numeric">{row.transactions_out ? formatAmount(row.amount_given) : <Dash />}</td>
                <td className={row.transactions_out ? 'numeric profit' : 'numeric'}>
                  {row.transactions_out ? formatAmount(row.profit) : <Dash />}
                </td>
                <td className="numeric">
                  {row.profit_margin_percent == null ? <Dash /> : formatMargin(row.profit_margin_percent)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export default function History() {
  const currencies = useCurrencies()
  const [filters, setFilters] = useState(NO_FILTERS)
  const [page, setPage] = useState(1)
  const [deletingId, setDeletingId] = useState(null)
  const [deleteError, setDeleteError] = useState(null)

  const history = useApi(
    (config) => api.getHistory({ page, pageSize: PAGE_SIZE, ...filters }, config),
    [page, filters.fromCurrency, filters.toCurrency, filters.dateFrom, filters.dateTo],
  )
  const data = history.data
  const filtered = Object.values(filters).some(Boolean)
  const today = todayISO()
  const showingToday = filters.dateFrom === today && filters.dateTo === today

  function applyFilters(next) {
    setFilters((current) => ({ ...current, ...next }))
    setPage(1)
  }

  // ISO dates compare correctly as text. A start after the end (or the
  // reverse) moves the other date along, so the range is never empty.
  function changeDateFrom(dateFrom) {
    applyFilters(dateFrom && filters.dateTo && dateFrom > filters.dateTo ? { dateFrom, dateTo: dateFrom } : { dateFrom })
  }

  function changeDateTo(dateTo) {
    applyFilters(dateTo && filters.dateFrom && dateTo < filters.dateFrom ? { dateFrom: dateTo, dateTo } : { dateTo })
  }

  function clearFilters() {
    setFilters(NO_FILTERS)
    setPage(1)
  }

  async function handleDelete(id) {
    setDeletingId(id)
    setDeleteError(null)
    try {
      await api.deleteHistory(id)
      // Deleting the last row on a page: step back to the previous page.
      if (data.results.length === 1 && page > 1) setPage(page - 1)
      else history.reload()
    } catch (error) {
      setDeleteError(error)
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <>
      <Header
        title="History"
        description="Every transaction, newest first: what came in, what you gave out, the profit and its margin."
      />

      <div className="filter-row filter-row-history" role="search" aria-label="Filter conversions">
        <CurrencySelector id="filter-from" label="From" value={filters.fromCurrency}
          onChange={(value) => applyFilters({ fromCurrency: value })} currencies={currencies.data ?? []} emptyOption="Any currency" />
        <CurrencySelector id="filter-to" label="To" value={filters.toCurrency}
          onChange={(value) => applyFilters({ toCurrency: value })} currencies={currencies.data ?? []} emptyOption="Any currency" />
        <div className="field">
          <label htmlFor="filter-date-from">From date</label>
          <input id="filter-date-from" type="date" value={filters.dateFrom}
            min={EARLIEST_DATE} max={LATEST_DATE} onChange={(event) => changeDateFrom(event.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="filter-date-to">To date</label>
          <input id="filter-date-to" type="date" value={filters.dateTo}
            min={EARLIEST_DATE} max={LATEST_DATE} onChange={(event) => changeDateTo(event.target.value)} />
        </div>
        <div className="filter-actions">
          <button type="button" className="button button-quiet" aria-pressed={showingToday}
            onClick={() => applyFilters({ dateFrom: today, dateTo: today })}>
            Today
          </button>
          {filtered && (
            <button type="button" className="button button-quiet" onClick={clearFilters}>
              Clear filters
            </button>
          )}
        </div>
      </div>

      <section className="panel" aria-label="Conversion history">
        <ErrorMessage error={history.error} onRetry={history.reload} />
        <ErrorMessage error={deleteError} compact />
        {!data && history.loading && <Loading label="Loading history…" />}

        {data && data.count === 0 && !filtered && (
          <EmptyState icon={HistoryIcon} title="No conversions yet"
            action={<Link className="button button-primary" to="/convert">Convert currency</Link>}>
            Each conversion is saved here with the rate, the amount given to the customer and the office profit.
          </EmptyState>
        )}
        {data && data.count === 0 && filtered && (
          <EmptyState icon={SearchX} title="No conversions match these filters"
            action={<button type="button" className="button button-quiet" onClick={clearFilters}>Clear filters</button>}>
            Try other dates or currencies, or clear the filters to see everything.
          </EmptyState>
        )}

        {data && data.count > 0 && (
          <div className={history.loading ? 'is-refreshing' : undefined}>
            {data.summary && <PeriodSummary filters={filters} summary={data.summary} />}
            <HistoryTable rows={data.results} onDelete={handleDelete} deletingId={deletingId} />
            <Pagination page={page} pageSize={PAGE_SIZE} count={data.count} onPageChange={setPage} disabled={history.loading} />
          </div>
        )}
      </section>
    </>
  )
}
