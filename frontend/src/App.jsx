import { Compass } from 'lucide-react'
import { Link, Route, Routes } from 'react-router-dom'
import { EmptyState } from './components/Feedback.jsx'
import Sidebar, { BrandMark } from './components/Sidebar.jsx'
import Converter from './pages/Converter.jsx'
import Currencies from './pages/Currencies.jsx'
import Dashboard from './pages/Dashboard.jsx'
import History from './pages/History.jsx'
import Settings from './pages/Settings.jsx'

function NotFound() {
  return (
    <EmptyState
      icon={Compass}
      title="Page not found"
      action={<Link className="button button-primary" to="/">Go to the dashboard</Link>}
    >
      The address may be mistyped, or the page may have moved.
    </EmptyState>
  )
}

/** App shell: navigation on the left, the current page on the right. */
export default function App() {
  return (
    <div className="app-shell">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <Sidebar />
      <main id="main" className="app-main">
        <div className="mobile-brand" aria-hidden="true">
          <BrandMark />
          FXConvert
        </div>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/convert" element={<Converter />} />
          <Route path="/history" element={<History />} />
          <Route path="/currencies" element={<Currencies />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>
    </div>
  )
}
