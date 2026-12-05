import { CircleAlert, RotateCw } from 'lucide-react'

/** An error from the API, with an optional "Try again" button. */
export function ErrorMessage({ error, onRetry, compact = false }) {
  if (!error) return null
  return (
    <div className={compact ? 'error-message is-compact' : 'error-message'} role="alert">
      <CircleAlert size={18} aria-hidden="true" />
      <p>{error.message || 'Something went wrong.'}</p>
      {onRetry && (
        <button type="button" className="button button-quiet" onClick={onRetry}>
          <RotateCw size={14} aria-hidden="true" />
          Try again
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
