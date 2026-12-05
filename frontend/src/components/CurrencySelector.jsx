/**
 * Currency dropdown. A native <select> works with the keyboard, screen
 * readers and mobile pickers out of the box. Typing "GBP" jumps to it,
 * because every option starts with its code.
 */
export default function CurrencySelector({
  id,
  label,
  value,
  onChange,
  currencies = [],
  disabled = false,
  emptyOption = null, // e.g. "Any currency" for filters
  error = null,
}) {
  const errorId = error ? `${id}-error` : undefined

  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <select
        id={id}
        value={value}
        disabled={disabled}
        aria-invalid={Boolean(error)}
        aria-describedby={errorId}
        onChange={(event) => onChange(event.target.value)}
      >
        {emptyOption && <option value="">{emptyOption}</option>}
        {/* Keep the current value selectable even before the list has loaded. */}
        {value && !currencies.some((c) => c.currency_code === value) && (
          <option value={value}>{value}</option>
        )}
        {currencies.map((currency) => (
          <option key={currency.currency_code} value={currency.currency_code}>
            {currency.currency_code} ({currency.currency_name})
          </option>
        ))}
      </select>
      {error && (
        <p className="field-error" id={errorId}>
          {error}
        </p>
      )}
    </div>
  )
}
