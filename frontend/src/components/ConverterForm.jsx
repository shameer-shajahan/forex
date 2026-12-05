import { ArrowUpDown, LoaderCircle } from 'lucide-react'
import CurrencySelector from './CurrencySelector.jsx'

/**
 * Amount + from/to currencies + swap + convert.
 * Controlled by the parent page, which owns the values and the API call.
 */
export default function ConverterForm({ values, onChange, onSubmit, currencies, submitting, errors = {} }) {
  const set = (field) => (value) => onChange({ ...values, [field]: value })

  function swap() {
    onChange({ ...values, fromCurrency: values.toCurrency, toCurrency: values.fromCurrency })
  }

  function handleSubmit(event) {
    event.preventDefault()
    onSubmit()
  }

  return (
    <form className="converter-form" onSubmit={handleSubmit} noValidate>
      <div className="field">
        <label htmlFor="amount">Amount</label>
        <div className="amount-input">
          <input
            id="amount"
            name="amount"
            type="text"
            inputMode="decimal"
            autoComplete="off"
            placeholder="0.00"
            value={values.amount}
            aria-invalid={Boolean(errors.amount)}
            aria-describedby={errors.amount ? 'amount-error' : undefined}
            onChange={(event) => set('amount')(event.target.value)}
          />
          <span className="amount-currency" aria-hidden="true">
            {values.fromCurrency}
          </span>
        </div>
        {errors.amount && (
          <p className="field-error" id="amount-error">
            {errors.amount}
          </p>
        )}
      </div>

      <div className="pair-fields">
        <CurrencySelector
          id="from-currency"
          label="From"
          value={values.fromCurrency}
          onChange={set('fromCurrency')}
          currencies={currencies}
          error={errors.from_currency}
        />
        <button type="button" className="swap-button" onClick={swap} aria-label="Swap currencies" title="Swap currencies">
          <ArrowUpDown size={18} aria-hidden="true" />
        </button>
        <CurrencySelector
          id="to-currency"
          label="To"
          value={values.toCurrency}
          onChange={set('toCurrency')}
          currencies={currencies}
          error={errors.to_currency}
        />
      </div>

      <button type="submit" className="button button-primary button-wide" disabled={submitting}>
        {submitting && <LoaderCircle className="spinner" size={16} aria-hidden="true" />}
        {submitting ? 'Converting…' : 'Convert'}
      </button>
    </form>
  )
}
