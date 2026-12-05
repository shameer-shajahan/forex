import { LoaderCircle } from 'lucide-react'

/** Spinner with a text label; announced politely to screen readers. */
export default function Loading({ label = 'Loading…', inline = false }) {
  return (
    <div className={inline ? 'loading loading-inline' : 'loading'} role="status">
      <LoaderCircle className="spinner" size={inline ? 16 : 20} aria-hidden="true" />
      <span>{label}</span>
    </div>
  )
}
