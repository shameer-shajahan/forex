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

const PAGE_SIZE = 10
const NO_FILTERS = { fromCurrency: '', toCurrency: '' }

export default function History() {
  const currencies = useCurrencies()
  const [filters, setFilters] = useState(NO_FILTERS)
  const [page, setPage] = useState(1)
  const [deletingId, setDeletingId] = useState(null)
  const [deleteError, setDeleteError] = useState(null)

  const history = useApi(
    (config) => api.getHistory({ page, pageSize: PAGE_SIZE, ...filters }, config),
    [page, filters.fromCurrency, filters.toCurrency],
  )
  const data = history.data
  const filtered = Boolean(filters.fromCurrency || filters.toCurrency)

  function changeFilter(field) {
    return (value) => {
      setFilters((current) => ({ ...current, [field]: value }))
      setPage(1)
    }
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
      <Header title="History" description="Every conversion you have made, newest first." />

      <div className="filter-row" role="search" aria-label="Filter conversions">
        <CurrencySelector id="filter-from" label="From" value={filters.fromCurrency}
          onChange={changeFilter('fromCurrency')} currencies={currencies.data ?? []} emptyOption="Any currency" />
        <CurrencySelector id="filter-to" label="To" value={filters.toCurrency}
          onChange={changeFilter('toCurrency')} currencies={currencies.data ?? []} emptyOption="Any currency" />
        {filtered && (
          <button type="button" className="button button-quiet" onClick={() => { setFilters(NO_FILTERS); setPage(1) }}>
            Clear filters
          </button>
        )}
      </div>

      <section className="panel" aria-label="Conversion history">
        <ErrorMessage error={history.error} onRetry={history.reload} />
        <ErrorMessage error={deleteError} compact />
        {!data && history.loading && <Loading label="Loading history…" />}

        {data && data.count === 0 && !filtered && (
          <EmptyState icon={HistoryIcon} title="No conversions yet"
            action={<Link className="button button-primary" to="/convert">Convert currency</Link>}>
            Each conversion is saved here with the rate used and the date it was published for.
          </EmptyState>
        )}
        {data && data.count === 0 && filtered && (
          <EmptyState icon={SearchX} title="No conversions match these filters"
            action={<button type="button" className="button button-quiet" onClick={() => setFilters(NO_FILTERS)}>Clear filters</button>}>
            Try a different currency, or clear the filters to see everything.
          </EmptyState>
        )}

        {data && data.count > 0 && (
          <div className={history.loading ? 'is-refreshing' : undefined}>
            <HistoryTable rows={data.results} onDelete={handleDelete} deletingId={deletingId} />
            <Pagination page={page} pageSize={PAGE_SIZE} count={data.count} onPageChange={setPage} disabled={history.loading} />
          </div>
        )}
      </section>
    </>
  )
}
