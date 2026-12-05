import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import ConverterForm from '../components/ConverterForm.jsx'
import { ErrorMessage } from '../components/Feedback.jsx'
import Header from '../components/Header.jsx'
import ResultCard from '../components/ResultCard.jsx'
import { useCurrencies } from '../hooks/useCurrencies.js'
import { api } from '../services/api.js'
import { normalizeAmount, validateAmount, validatePair } from '../utils/validation.js'

/** {"amount": ["msg"]} -> {"amount": "msg"} */
function firstMessages(details = {}) {
  return Object.fromEntries(
    Object.entries(details).map(([field, messages]) => [field, [].concat(messages)[0]]),
  )
}

function initialValues(params) {
  const fromCurrency = (params.get('from') || 'USD').toUpperCase()
  const fallbackTo = fromCurrency === 'EUR' ? 'USD' : 'EUR'
  const toCurrency = (params.get('to') || fallbackTo).toUpperCase()
  return { amount: '1000', fromCurrency, toCurrency }
}

export default function Converter() {
  const [params] = useSearchParams()
  const currencies = useCurrencies()
  const [values, setValues] = useState(() => initialValues(params))
  const [fieldErrors, setFieldErrors] = useState({})
  const [requestError, setRequestError] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult] = useState(null)

  async function handleSubmit() {
    const errors = {}
    const amountError = validateAmount(values.amount)
    const pairError = validatePair(values.fromCurrency, values.toCurrency)
    if (amountError) errors.amount = amountError
    if (pairError) errors.to_currency = pairError
    setFieldErrors(errors)
    setRequestError(null)
    if (Object.keys(errors).length > 0) return

    setSubmitting(true)
    try {
      setResult(await api.convert({ ...values, amount: normalizeAmount(values.amount) }))
    } catch (error) {
      if (error.code === 'validation_error') {
        setFieldErrors(firstMessages(error.details))
      } else {
        setRequestError(error)
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <>
      <Header
        title="Converter"
        description="Convert an amount at the latest market rate. Every conversion is saved to your history."
      />

      <ErrorMessage error={currencies.error} onRetry={currencies.reload} />

      <div className="converter-layout">
        <section className="panel" aria-labelledby="convert-title">
          <div className="panel-head">
            <h2 id="convert-title">Convert currency</h2>
          </div>
          <ConverterForm
            values={values}
            onChange={(next) => {
              setValues(next)
              setFieldErrors({})
            }}
            onSubmit={handleSubmit}
            currencies={currencies.data ?? []}
            submitting={submitting}
            errors={fieldErrors}
          />
          <ErrorMessage error={requestError} compact />
        </section>

        <section className="panel panel-result" aria-labelledby="result-title">
          <div className="panel-head">
            <h2 id="result-title">Result</h2>
          </div>
          <ResultCard result={result} />
        </section>
      </div>
    </>
  )
}
