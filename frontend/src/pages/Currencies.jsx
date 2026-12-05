import { ArrowUpDown, Search } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import CurrencySelector from '../components/CurrencySelector.jsx'
import { EmptyState, ErrorMessage } from '../components/Feedback.jsx'
import Header from '../components/Header.jsx'
import Loading from '../components/Loading.jsx'
import { useApi } from '../hooks/useApi.js'
import { useCurrencies } from '../hooks/useCurrencies.js'
import { api } from '../services/api.js'
import { formatCount, formatDate, formatDateTime, formatRate } from '../utils/format.js'

function RateLookup({ currencies }) {
  const [pair, setPair] = useState({ from: 'USD', to: 'EUR' })
  const samePair = pair.from === pair.to
  const rate = useApi(
    (config) => (samePair ? Promise.resolve(null) : api.getRate(pair.from, pair.to, config)),
    [pair.from, pair.to],
  )

  return (
    <section className="panel" aria-labelledby="lookup-title">
      <div className="panel-head">
        <h2 id="lookup-title">Rate lookup</h2>
      </div>
      <div className="lookup-controls">
        <CurrencySelector id="lookup-from" label="Base currency" value={pair.from} currencies={currencies}
          onChange={(from) => setPair({ ...pair, from })} />
        <button type="button" className="swap-button" aria-label="Swap currencies" title="Swap currencies"
          onClick={() => setPair({ from: pair.to, to: pair.from })}>
          <ArrowUpDown size={18} aria-hidden="true" />
        </button>
        <CurrencySelector id="lookup-to" label="Quote currency" value={pair.to} currencies={currencies}
          onChange={(to) => setPair({ ...pair, to })} />
      </div>

      {samePair && <p className="field-error">Choose two different currencies.</p>}
      <ErrorMessage error={rate.error} onRetry={rate.reload} compact />
      {!rate.data && rate.loading && <Loading label="Loading rate…" inline />}

      {rate.data && !samePair && (
        <div className={`lookup-result${rate.loading ? ' is-refreshing' : ''}`} aria-live="polite">
          <p className="lookup-rate">
            1 {rate.data.from_currency} = <strong>{formatRate(rate.data.exchange_rate)}</strong> {rate.data.to_currency}
          </p>
          <p className="muted">
            1 {rate.data.to_currency} = {formatRate(rate.data.inverse_rate)} {rate.data.from_currency}
          </p>
          <p className="muted">
            Rate for {formatDate(rate.data.rate_date)}.{' '}
            {rate.data.cached ? 'Served from FXConvert’s cache, retrieved' : 'Retrieved from Twelve Data'}{' '}
            {formatDateTime(rate.data.fetched_at)}.
          </p>
          <Link className="text-link" to={`/convert?from=${rate.data.from_currency}&to=${rate.data.to_currency}`}>
            Convert {rate.data.from_currency} to {rate.data.to_currency}
          </Link>
        </div>
      )}
    </section>
  )
}

export default function Currencies() {
  const currencies = useCurrencies()
  // The search text lives in the URL (?q=yen), so the header search and
  // shared links open this page already filtered.
  const [params, setParams] = useSearchParams()
  const query = params.get('q') ?? ''
  const setQuery = (value) => setParams(value ? { q: value } : {}, { replace: true })

  const matches = useMemo(() => {
    const text = query.trim().toLowerCase()
    return (currencies.data ?? []).filter(
      (c) => !text || c.currency_code.toLowerCase().includes(text) || c.currency_name.toLowerCase().includes(text),
    )
  }, [currencies.data, query])

  return (
    <>
      <Header
        title="Currencies"
        description="Every currency you can convert, with a quick rate lookup for any pair."
        search={false}
      />

      <RateLookup currencies={currencies.data ?? []} />

      <section className="panel" aria-labelledby="currency-list-title">
        <div className="panel-head">
          <h2 id="currency-list-title">Supported currencies</h2>
          {currencies.data && <span className="muted">{formatCount(currencies.data.length)} currencies</span>}
        </div>

        <div className="search-field">
          <Search size={16} aria-hidden="true" />
          <label htmlFor="currency-search" className="visually-hidden">Search currencies</label>
          <input id="currency-search" type="search" placeholder="Search by code or name, e.g. yen"
            value={query} onChange={(event) => setQuery(event.target.value)} />
        </div>

        <ErrorMessage error={currencies.error} onRetry={currencies.reload} />
        {!currencies.data && currencies.loading && <Loading label="Loading currencies…" />}

        {currencies.data && matches.length === 0 && (
          <EmptyState icon={Search} title={`No currency matches “${query}”`}>
            Try the three-letter code (such as CHF) or part of the name.
          </EmptyState>
        )}

        {matches.length > 0 && (
          <div className="table-scroll table-scroll-tall">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">Code</th>
                  <th scope="col">Name</th>
                  <th scope="col">Symbol</th>
                  <th scope="col"><span className="visually-hidden">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {matches.map((c) => (
                  <tr key={c.currency_code}>
                    <td className="strong">{c.currency_code}</td>
                    <td>{c.currency_name}</td>
                    <td>{c.symbol}</td>
                    <td className="actions">
                      <Link className="text-link" to={`/convert?from=${c.currency_code}`}
                        aria-label={`Convert from ${c.currency_name}`}>
                        Convert
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  )
}
