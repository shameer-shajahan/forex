/**
 * Display formatting.
 *
 * The API sends money and rates as strings ("367.25"). We pass those strings
 * straight to Intl.NumberFormat, which formats them without turning them into
 * floating-point numbers first (in current browsers). The frontend never does
 * money arithmetic: every calculation happens in Django with Decimal.
 */

const amountFormat = new Intl.NumberFormat(undefined, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

const rateFormat = new Intl.NumberFormat(undefined, {
  maximumSignificantDigits: 8,
})

const countFormat = new Intl.NumberFormat()

const marginFormat = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 })

const dateFormat = new Intl.DateTimeFormat(undefined, {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
})

const shortDateFormat = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' })

const dateTimeFormat = new Intl.DateTimeFormat(undefined, {
  dateStyle: 'medium',
  timeStyle: 'short',
})

// Shown instead of "NaN" when the server did not send a value (for
// example, a moment during a deploy when the website is newer than the API).
const MISSING = '—'
const isMissing = (value) => value === null || value === undefined || value === ''

/** "1234.5" -> "1,234.50" */
export function formatAmount(value) {
  return isMissing(value) ? MISSING : amountFormat.format(value)
}

/** "0.2722940776038121" -> "0.27229408" ; "6344001" -> "6,344,001" */
export function formatRate(value) {
  return isMissing(value) ? MISSING : rateFormat.format(value)
}

export function formatCount(value) {
  return countFormat.format(value)
}

/** "-0.04" -> "-0.04%", "0.07" -> "+0.07%" */
export function formatPercent(value) {
  const text = String(value)
  return `${Number(text) > 0 ? '+' : ''}${text}%`
}

/** Office margin: "1.50" -> "1.5%", "0.00" -> "0%" */
export function formatMargin(value) {
  return isMissing(value) ? MISSING : `${marginFormat.format(value)}%`
}

/** -1, 0 or 1 for a decimal string such as "-0.04" */
export function direction(value) {
  return Math.sign(Number(value))
}

/**
 * Date-only strings ("2026-12-06") are parsed as *local* dates.
 * `new Date("2026-12-06")` would mean midnight UTC, which shows as
 * 5 December for anyone west of London.
 */
export function parseDate(isoDate) {
  const [year, month, day] = isoDate.split('-').map(Number)
  return new Date(year, month - 1, day)
}

/** Today in the user's time zone as "YYYY-MM-DD" (what <input type="date"> uses). */
export function todayISO() {
  const now = new Date()
  const pad = (n) => String(n).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}

/** "2026-12-06" -> "6 Dec 2026" */
export function formatDate(isoDate) {
  return dateFormat.format(parseDate(isoDate))
}

/** "2026-12-06" -> "6 Dec" */
export function formatShortDate(isoDate) {
  return shortDateFormat.format(parseDate(isoDate))
}

/** "2026-12-05T13:28:13Z" -> "5 Dec 2026, 13:28" in the user's time zone */
export function formatDateTime(isoDateTime) {
  return dateTimeFormat.format(new Date(isoDateTime))
}

/**
 * Split a quote the way FX dealing screens show it: the "big figure",
 * then the two pip digits (emphasised), then any fractional pip.
 *
 *   "1.0823",  "USD" -> { bigFigure: "1.08", pips: "23", pipette: "" }
 *   "0.85139", "CHF" -> { bigFigure: "0.85", pips: "13", pipette: "9" }
 *   "160.85",  "JPY" -> { bigFigure: "160.", pips: "85", pipette: "" }
 *
 * A pip is the 4th decimal place, or the 2nd for yen-quoted pairs.
 */
export function splitQuote(rate, quoteCurrency) {
  const pipDecimals = quoteCurrency === 'JPY' ? 2 : 4
  const [integerPart, fraction = ''] = String(rate).split('.')
  const digits = fraction.padEnd(pipDecimals, '0')
  return {
    bigFigure: `${integerPart}.${digits.slice(0, pipDecimals - 2)}`,
    pips: digits.slice(pipDecimals - 2, pipDecimals),
    pipette: digits.slice(pipDecimals),
  }
}
