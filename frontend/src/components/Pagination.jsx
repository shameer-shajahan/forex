import { ChevronLeft, ChevronRight } from 'lucide-react'
import { formatCount } from '../utils/format.js'

export default function Pagination({ page, pageSize, count, onPageChange, disabled = false }) {
  const totalPages = Math.max(1, Math.ceil(count / pageSize))
  const first = count === 0 ? 0 : (page - 1) * pageSize + 1
  const last = Math.min(page * pageSize, count)

  return (
    <nav className="pagination" aria-label="Pagination">
      <p>
        {formatCount(first)}–{formatCount(last)} of {formatCount(count)}
      </p>
      <div className="pagination-buttons">
        <button
          type="button"
          className="button button-quiet"
          disabled={disabled || page <= 1}
          onClick={() => onPageChange(page - 1)}
        >
          <ChevronLeft size={16} aria-hidden="true" />
          Previous
        </button>
        <span className="pagination-page">
          Page {page} of {totalPages}
        </span>
        <button
          type="button"
          className="button button-quiet"
          disabled={disabled || page >= totalPages}
          onClick={() => onPageChange(page + 1)}
        >
          Next
          <ChevronRight size={16} aria-hidden="true" />
        </button>
      </div>
    </nav>
  )
}
