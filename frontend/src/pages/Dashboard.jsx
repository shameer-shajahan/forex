import { ArrowLeftRight, ChartColumn, Clock, PieChart } from 'lucide-react'
import { useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import CurrencyMix from '../components/CurrencyMix.jsx'
import { EmptyState, ErrorMessage } from '../components/Feedback.jsx'
import Header from '../components/Header.jsx'
import Loading from '../components/Loading.jsx'
import MajorPairsList from '../components/MajorPairsList.jsx'
import PairKpi from '../components/PairKpi.jsx'
import RateTrend from '../components/RateTrend.jsx'
import WeekdayBars from '../components/WeekdayBars.jsx'
import { useApi } from '../hooks/useApi.js'
import { useCurrencies } from '../hooks/useCurrencies.js'
import { api, isServerDown } from '../services/api.js'
import { formatAmount, formatCount, formatDate, formatDateTime, formatRate } from '../utils/format.js'

const KPI_TONES = ['sage', 'lavender', 'sand']

function greeting() {
  const hour = new Date().getHours()
  if (hour < 12) return 'Good morning'
  if (hour < 18) return 'Good afternoon'
  return 'Good evening'
}

function CardHead({ title, id, children }) {
  return (
    <div className="panel-head">
      <h2 id={id}>{title}</h2>
      {children}
    </div>
  )
}

function RecentConversions({ rows }) {
  if (rows.length === 0) {
    return (
      <EmptyState icon={ArrowLeftRight} title="No conversions yet"
        action={<Link className="button button-primary" to="/convert">Convert currency</Link>}>
        Conversions you make are listed here.
      </EmptyState>
    )
  }
  return (
    <ul className="activity-list">
      {rows.map((row) => (
        <li key={row.id}>
          <span className="icon-tile tone-sage">
            <ArrowLeftRight size={16} aria-hidden="true" />
          </span>
          <span className="activity-main">
            <strong>
              {row.from_currency} to {row.to_currency}
            </strong>
            <span>{formatDateTime(row.created_at)}</span>
          </span>
          <span className="activity-amount">
            <strong>
              {formatAmount(row.converted_amount)} {row.to_currency}
            </strong>
            <span>
              {formatAmount(row.amount)} {row.from_currency}
            </span>
          </span>
        </li>
      ))}
    </ul>
  )
}

/** Shown inside a panel whose data could not be loaded (the reason is shown once, above). */
function Unavailable() {
  return <p className="muted panel-note">Unavailable right now.</p>
}

function LatestRates({ rates }) {
  if (rates.length === 0) {
    return (
      <EmptyState icon={Clock} title="No rates retrieved yet">
        Rates appear here as they are fetched for conversions and lookups.
      </EmptyState>
    )
  }
  return (
    <ul className="activity-list">
      {rates.map((rate) => (
        <li key={`${rate.from_currency}-${rate.to_currency}`}>
          <span className="icon-tile tone-lavender">
            <Clock size={16} aria-hidden="true" />
          </span>
          <span className="activity-main">
            <strong>
              {rate.from_currency}/{rate.to_currency}
            </strong>
            <span>Rate for {formatDate(rate.rate_date)}</span>
          </span>
          <span className="activity-amount">
            <strong>{formatRate(rate.exchange_rate)}</strong>
            <span>Retrieved {formatDateTime(rate.fetched_at)}</span>
          </span>
        </li>
      ))}
    </ul>
  )
}

export default function Dashboard() {
  const majors = useApi((config) => api.getMajorPairs(config), [])
  const stats = useApi((config) => api.getDashboard(config), [])
  const currencies = useCurrencies()
  const [pair, setPair] = useState({ from: 'EUR', to: 'USD' })
  const selectedPair = `${pair.from}/${pair.to}`
  const selectPair = (selected) => setPair({ from: selected.base, to: selected.quote })
  const data = stats.data
  const hasActivity = data?.weekday_activity.some((day) => day.count > 0)

  // When the server itself is unreachable, every panel fails the same way:
  // say so once at the top, with one button that reloads everything.
  const serverError = [stats.error, majors.error, currencies.error].find(isServerDown) ?? null
  const [trendKey, setTrendKey] = useState(0)
  const { reload: reloadMajors } = majors
  const { reload: reloadStats } = stats
  const { reload: reloadCurrencies } = currencies
  const reloadAll = useCallback(() => {
    reloadMajors()
    reloadStats()
    reloadCurrencies()
    setTrendKey((key) => key + 1)
  }, [reloadMajors, reloadStats, reloadCurrencies])

  return (
    <>
      <Header
        title={greeting()}
        description="Today's rates for the major pairs, and your conversion activity."
      />

      <ErrorMessage error={serverError} onRetry={reloadAll} />

      {/* Headline cards: the three most traded pairs */}
      <div className="kpi-row">
        {majors.data?.slice(0, 3).map((item, index) => (
          <PairKpi key={item.pair} pair={item} tone={KPI_TONES[index]}
            selected={item.pair === selectedPair} onSelect={selectPair} />
        ))}
        {!majors.data && majors.loading &&
          KPI_TONES.map((tone) => (
            <div key={tone} className="kpi-card">
              <Loading inline label="Loading rates…" />
            </div>
          ))}
        {!majors.data && majors.error && !serverError && (
          <div className="kpi-card kpi-wide">
            <ErrorMessage error={majors.error} onRetry={majors.reload} compact />
          </div>
        )}
      </div>

      <div className="dashboard-grid">
        <RateTrend from={pair.from} to={pair.to} onPairChange={setPair} currencies={currencies.data ?? []}
          reloadKey={trendKey} serverDown={Boolean(serverError)} />

        <section className="panel tilt-right" aria-labelledby="majors-title">
          <CardHead title="Major pairs" id="majors-title">
            <span className="muted small">Last 14 days</span>
          </CardHead>
          {majors.data && <MajorPairsList pairs={majors.data} selectedPair={selectedPair} onSelect={selectPair} />}
          {!majors.data && majors.loading && <Loading inline label="Loading market rates…" />}
          {!majors.data && majors.error && <p className="muted">Market data is unavailable right now.</p>}
        </section>
      </div>

      {!serverError && <ErrorMessage error={stats.error} onRetry={stats.reload} />}

      <div className="dashboard-grid">
        <section className="panel" aria-labelledby="activity-title">
          <CardHead title="Conversion activity" id="activity-title">
            {data && (
              <span className="muted small">
                {formatCount(data.total_conversions)} in total, {formatCount(data.conversions_today)} today (UTC)
              </span>
            )}
          </CardHead>
          {!data && stats.loading && <Loading />}
          {!data && stats.error && <Unavailable />}
          {hasActivity && <WeekdayBars days={data.weekday_activity} weeks={data.activity_weeks} />}
          {data && !hasActivity && (
            <EmptyState icon={ChartColumn} title="No recent conversions">
              Conversions from the last {data.activity_weeks} weeks are counted here by day of the week.
            </EmptyState>
          )}
        </section>

        <section className="panel tilt-left" aria-labelledby="mix-title">
          <CardHead title="Currency mix" id="mix-title">
            <Link to="/history" className="text-link small">See history</Link>
          </CardHead>
          {!data && stats.loading && <Loading />}
          {!data && stats.error && <Unavailable />}
          {data && data.total_conversions > 0 && (
            <CurrencyMix topCurrencies={data.top_currencies} totalConversions={data.total_conversions} />
          )}
          {data && data.total_conversions === 0 && (
            <EmptyState icon={PieChart} title="Nothing to show yet">
              The share of each currency in your conversions appears here.
            </EmptyState>
          )}
        </section>
      </div>

      <div className="dashboard-grid dashboard-grid-even">
        <section className="panel tilt-left" aria-labelledby="recent-title">
          <CardHead title="Recent conversions" id="recent-title">
            <Link to="/history" className="text-link small">See all</Link>
          </CardHead>
          {!data && stats.loading && <Loading inline />}
          {!data && stats.error && <Unavailable />}
          {data && <RecentConversions rows={data.recent_conversions.slice(0, 5)} />}
        </section>

        <section className="panel tilt-right" aria-labelledby="latest-title">
          <CardHead title="Latest retrieved rates" id="latest-title">
            <Link to="/currencies" className="text-link small">Look up a rate</Link>
          </CardHead>
          {!data && stats.loading && <Loading inline />}
          {!data && stats.error && <Unavailable />}
          {data && <LatestRates rates={data.latest_rates.slice(0, 5)} />}
        </section>
      </div>
    </>
  )
}
