import { LoaderCircle } from 'lucide-react'
import { useState } from 'react'
import { ErrorMessage } from '../components/Feedback.jsx'
import Header from '../components/Header.jsx'
import Loading from '../components/Loading.jsx'
import { useApi } from '../hooks/useApi.js'
import { api } from '../services/api.js'
import { formatMargin } from '../utils/format.js'
import { normalizeMargin, validateMargin } from '../utils/validation.js'

/** "1.50" -> "1.5" for the input box (display only, no arithmetic). */
const toInputText = (margin) => String(Number(margin))

/**
 * Exchange-office settings. The margin is set once here; the backend applies
 * it to every new conversion and stores it with each one.
 */
export default function Settings() {
  const settings = useApi((config) => api.getSettings(config), [])
  const [saved, setSaved] = useState(null) // the response of the last save
  const [draft, setDraft] = useState(null) // text being typed; null = show the stored margin
  const [fieldError, setFieldError] = useState(null)
  const [saveError, setSaveError] = useState(null)
  const [saving, setSaving] = useState(false)
  const [status, setStatus] = useState('')

  const current = saved ?? settings.data
  const value = draft ?? (current ? toInputText(current.margin_percent) : '')

  async function handleSubmit(event) {
    event.preventDefault()
    const error = validateMargin(value)
    setFieldError(error)
    setSaveError(null)
    setStatus('')
    if (error) return

    setSaving(true)
    try {
      const result = await api.updateSettings({ marginPercent: normalizeMargin(value) })
      setSaved(result)
      setDraft(null)
      setStatus(`Saved. New conversions use a ${formatMargin(result.margin_percent)} margin.`)
    } catch (error) {
      if (error.code === 'validation_error') {
        setFieldError([].concat(error.details.margin_percent ?? error.message)[0])
      } else {
        setSaveError(error)
      }
    } finally {
      setSaving(false)
    }
  }

  return (
    <>
      <Header title="Settings" description="Set your exchange office's margin once. It applies to every new conversion." />

      <section className="panel settings-panel" aria-labelledby="margin-title">
        <div className="panel-head">
          <h2 id="margin-title">Office margin</h2>
          {current && <span className="tag">Now {formatMargin(current.margin_percent)}</span>}
        </div>

        <ErrorMessage error={settings.error} onRetry={settings.reload} />
        {!current && settings.loading && <Loading label="Loading settings…" />}

        {current && (
          <div className="settings-layout">
            <form className="settings-form" onSubmit={handleSubmit} noValidate>
              <div className="field">
                <label htmlFor="margin">Margin</label>
                <div className="amount-input margin-input">
                  <input
                    id="margin"
                    name="margin"
                    type="text"
                    inputMode="decimal"
                    autoComplete="off"
                    value={value}
                    aria-invalid={Boolean(fieldError)}
                    aria-describedby={fieldError ? 'margin-error margin-hint' : 'margin-hint'}
                    onChange={(event) => {
                      setDraft(event.target.value)
                      setFieldError(null)
                      setStatus('')
                    }}
                  />
                  <span className="amount-currency" aria-hidden="true">
                    %
                  </span>
                </div>
                {fieldError && (
                  <p className="field-error" id="margin-error">
                    {fieldError}
                  </p>
                )}
                <p className="field-hint" id="margin-hint">
                  Between 0 and 50, up to 2 decimals. 0 means the customer gets the full market amount.
                </p>
              </div>

              <button type="submit" className="button button-primary" disabled={saving}>
                {saving && <LoaderCircle className="spinner" size={16} aria-hidden="true" />}
                {saving ? 'Saving…' : 'Save margin'}
              </button>
              <p className="save-status" role="status">
                {status}
              </p>
              <ErrorMessage error={saveError} compact />
            </form>

            <div className="margin-example">
              <p className="margin-example-title">Example with a 1.5% margin</p>
              <p className="margin-example-text">A customer changes 100 USD to INR at a market rate of 93.1228.</p>
              <dl>
                <div>
                  <dt>Market amount</dt>
                  <dd>9,312.28 INR</dd>
                </div>
                <div>
                  <dt>Give the customer</dt>
                  <dd className="strong">9,172.60 INR</dd>
                </div>
                <div>
                  <dt>Office profit</dt>
                  <dd>139.68 INR</dd>
                </div>
              </dl>
              <p className="margin-example-text">
                Changing the margin only affects new conversions. Each conversion in History keeps the margin it
                was made with.
              </p>
            </div>
          </div>
        )}
      </section>
    </>
  )
}
