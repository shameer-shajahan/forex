import { Search } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

/** Pill-shaped search: jumps to the currency list filtered by the query. */
function SearchPill() {
  const navigate = useNavigate()
  const [query, setQuery] = useState('')

  function handleSubmit(event) {
    event.preventDefault()
    const text = query.trim()
    navigate(text ? `/currencies?q=${encodeURIComponent(text)}` : '/currencies')
  }

  return (
    <form className="search-pill" role="search" onSubmit={handleSubmit}>
      <label htmlFor="global-search" className="visually-hidden">
        Search currencies
      </label>
      <input
        id="global-search"
        type="search"
        placeholder="Search currencies…"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
      />
      <button type="submit" aria-label="Search currencies">
        <Search size={16} aria-hidden="true" />
      </button>
    </form>
  )
}

/** Page title (large), one-line description, and the currency search on the right. */
export default function Header({ title, description, search = true }) {
  return (
    <header className="page-header">
      <div>
        <h1>{title}</h1>
        {description && <p className="page-description">{description}</p>}
      </div>
      {search && <SearchPill />}
    </header>
  )
}
