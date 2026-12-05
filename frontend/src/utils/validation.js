/**
 * Client-side checks that mirror the backend rules, so users get instant
 * feedback. The backend still validates everything: these are a convenience,
 * not a security measure.
 */

const AMOUNT_PATTERN = /^\d+(\.\d{1,2})?$/
const MAX_AMOUNT = 1_000_000_000

/** Remove thousands separators and spaces: "1,000.50" -> "1000.50" */
export function normalizeAmount(text) {
  return text.replace(/[,\s]/g, '')
}

/** Returns an error message, or null when the amount is valid. */
export function validateAmount(text) {
  const amount = normalizeAmount(text)
  if (!amount) return 'Enter an amount.'
  if (!AMOUNT_PATTERN.test(amount)) return 'Enter a number with up to 2 decimal places, e.g. 1500.75.'
  // Number() is fine here: it is only used to compare against limits.
  if (Number(amount) < 0.01) return 'Amount must be at least 0.01.'
  if (Number(amount) > MAX_AMOUNT) return 'Amount cannot exceed 1,000,000,000.'
  return null
}

export function validatePair(fromCurrency, toCurrency) {
  if (!fromCurrency || !toCurrency) return 'Choose both currencies.'
  if (fromCurrency === toCurrency) return 'Choose two different currencies.'
  return null
}

const MARGIN_PATTERN = /^\d+(\.\d{1,2})?$/
const MAX_MARGIN = 50

/** "1.5 %" -> "1.5" */
export function normalizeMargin(text) {
  return text.replace(/[%\s]/g, '')
}

/** Office margin in percent: 0 to 50, up to 2 decimal places. */
export function validateMargin(text) {
  const margin = normalizeMargin(text)
  if (!margin) return 'Enter a margin, e.g. 1.5 (use 0 for none).'
  if (!MARGIN_PATTERN.test(margin)) return 'Enter a number with up to 2 decimal places, e.g. 1.5.'
  if (Number(margin) > MAX_MARGIN) return 'The margin cannot be more than 50%.'
  return null
}
