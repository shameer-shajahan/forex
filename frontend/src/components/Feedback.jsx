import { CircleAlert, RotateCw } from 'lucide-react'
import { useEffect, useState } from 'react'

/** Whole seconds until `deadline` (a Date.now() timestamp), updated every second; 0 once passed. */
function useSecondsUntil(deadline) {
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    if (!deadline) return undefined
    const tick = () => setNow(Date.now())
    const first = setTimeout(tick, 0) // catch up at once when a new deadline arrives
    const timer = setInterval(tick, 1000)
    return () => {
      clearTimeout(first)
      clearInterval(timer)
    }
  }, [deadline])

  return deadline ? Math.max(0, Math.ceil((deadline - now) / 1000)) : 0
}

/**
 * An error from the API, with an optional "Try again" button.
 *
 * When the error says how long to wait (a rate limit, see ApiError.retryAt),
 * the button is disabled and counts down; with `onRetry`, the request is
 * then retried automatically, so the user does not have to keep clicking.
 */
export function ErrorMessage({ error, onRetry, compact = false }) {
  const retryAt = error?.retryAt ?? null
  const secondsLeft = useSecondsUntil(retryAt)
  const waiting = secondsLeft > 0

  useEffect(() => {
    if (!retryAt || !onRetry) return undefined
    const timer = setTimeout(onRetry, Math.max(0, retryAt - Date.now()))
    return () => clearTimeout(timer)
  }, [retryAt, onRetry])

  if (!error) return null
  return (
    <div className={compact ? 'error-message is-compact' : 'error-message'} role="alert">
      <CircleAlert size={18} aria-hidden="true" />
      <p>
        {error.message || 'Something went wrong.'}
        {waiting && (
          <>
            {/* The ticking number is hidden from screen readers (role="alert" would
                announce every change); they hear the fixed sentence instead. */}
            <span className="retry-note" aria-hidden="true">
              {onRetry ? ` Retrying automatically in ${secondsLeft} s.` : ` You can try again in ${secondsLeft} s.`}
            </span>
            <span className="visually-hidden">
              {onRetry ? ' It will be retried automatically in a moment.' : ' You can try again in a moment.'}
            </span>
          </>
        )}
      </p>
      {onRetry && (
        <button type="button" className="button button-quiet" onClick={onRetry} disabled={waiting}>
          <RotateCw size={14} aria-hidden="true" />
          {waiting ? `Wait ${secondsLeft} s` : 'Try again'}
        </button>
      )}
    </div>
  )
}

/** Shown when there is nothing to display yet; tells the user what to do next. */
export function EmptyState({ icon: Icon, title, children, action }) {
  return (
    <div className="empty-state">
      {Icon && <Icon size={24} aria-hidden="true" />}
      <p className="empty-title">{title}</p>
      {children && <p className="empty-text">{children}</p>}
      {action}
    </div>
  )
}
