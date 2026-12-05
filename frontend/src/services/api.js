import axios from 'axios'

/**
 * Every HTTP call to the FXConvert backend lives in this file.
 *
 * Components never use axios directly. They call the functions in `api`
 * and get back either the response data or an ApiError whose `message`
 * is safe to show to the user.
 */

const client = axios.create({
  // Development: "/api" (the Vite dev server forwards it to Django).
  // Production: the deployed backend, e.g. https://fxconvert-api.onrender.com/api
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api',
  // The backend gives the rate provider up to 8 seconds; leave room for that.
  timeout: 20000,
  headers: { Accept: 'application/json' },
})

export class ApiError extends Error {
  constructor({ status = 0, code = 'unknown_error', message, details = {} }) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details ?? {}
    // Rate limits say how long to wait (details.retry_after, in seconds).
    // retryAt is when a new attempt can succeed (a Date.now() timestamp), or null.
    const wait = Number(this.details.retry_after)
    this.retryAt = wait > 0 ? Date.now() + wait * 1000 : null
  }
}

/**
 * Errors that mean the FXConvert server itself cannot answer (not just one
 * request): it is unreachable, sent something other than our JSON errors
 * (e.g. a proxy's 502 page), or lost its database.
 */
export function isServerDown(error) {
  return ['network_error', 'http_error', 'database_error'].includes(error?.code)
}

function toApiError(error) {
  if (axios.isCancel(error)) {
    return error // a cancelled request is not a failure; callers ignore it
  }
  if (error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT') {
    return new ApiError({
      code: 'timeout',
      message: 'The server took too long to respond. Try again in a moment.',
    })
  }
  if (!error.response) {
    return new ApiError({
      code: 'network_error',
      message: 'Cannot reach the FXConvert server. Check your connection and try again.',
    })
  }

  const { status, data } = error.response
  const body = data?.error // our standard {"error": {code, message, details}} shape
  if (body?.message) {
    return new ApiError({ status, code: body.code, message: body.message, details: body.details })
  }
  return new ApiError({
    status,
    code: 'http_error',
    message:
      status >= 500
        ? 'The FXConvert server is not responding. Try again in a moment.'
        : `The request failed (HTTP ${status}).`,
  })
}

client.interceptors.response.use(
  (response) => response,
  (error) => Promise.reject(toApiError(error)),
)

const data = (request) => request.then((response) => response.data)

export const api = {
  getCurrencies: (config) => data(client.get('/currencies/', config)),

  getRate: (from, to, config) => data(client.get('/rates/', { ...config, params: { from, to } })),

  getRateHistory: (from, to, days, config) =>
    data(client.get('/rates/history/', { ...config, params: { from, to, days } })),

  getMajorPairs: (config) => data(client.get('/market/majors/', config)),

  convert: ({ fromCurrency, toCurrency, amount }) =>
    data(
      client.post('/convert/', {
        from_currency: fromCurrency,
        to_currency: toCurrency,
        amount, // sent as a string, e.g. "1000.50", so no float rounding happens
      }),
    ),

  /**
   * Dates are "YYYY-MM-DD" days in this browser's time zone (sent along as
   * `tz`), so "today" means today for the person looking at the screen.
   */
  getHistory: (
    { page = 1, pageSize = 10, fromCurrency = '', toCurrency = '', dateFrom = '', dateTo = '' },
    config,
  ) =>
    data(
      client.get('/history/', {
        ...config,
        params: {
          page,
          page_size: pageSize,
          from_currency: fromCurrency || undefined,
          to_currency: toCurrency || undefined,
          date_from: dateFrom || undefined,
          date_to: dateTo || undefined,
          tz: dateFrom || dateTo ? browserTimeZone() : undefined,
        },
      }),
    ),

  deleteHistory: (id) => client.delete(`/history/${id}/`),

  getDashboard: (config) => data(client.get('/dashboard/', config)),

  getSettings: (config) => data(client.get('/settings/', config)),

  updateSettings: ({ marginPercent }) =>
    data(client.put('/settings/', { margin_percent: marginPercent })), // a string, e.g. "1.5"
}

/** e.g. "Asia/Kolkata"; undefined if the browser cannot tell (the server then uses UTC). */
function browserTimeZone() {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || undefined
}
