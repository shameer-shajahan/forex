import { ArrowLeftRight, Coins, History, Info, LayoutGrid, Settings } from 'lucide-react'
import { NavLink } from 'react-router-dom'

const LINKS = [
  { to: '/', label: 'Dashboard', icon: LayoutGrid, end: true },
  { to: '/convert', label: 'Converter', icon: ArrowLeftRight },
  { to: '/history', label: 'History', icon: History },
  { to: '/currencies', label: 'Currencies', icon: Coins },
  { to: '/settings', label: 'Settings', icon: Settings },
]

export function BrandMark() {
  return (
    <svg className="brand-mark" viewBox="0 0 32 32" aria-hidden="true">
      <circle cx="16" cy="16" r="16" />
      <path d="M9 13h13l-3.5-3.5M23 19H10l3.5 3.5" />
    </svg>
  )
}

/**
 * Icon rail. Each link's label is real text: screen readers always read it,
 * and it appears as a tooltip on hover/focus. On phones the rail becomes a
 * bottom tab bar with the labels shown.
 */
export default function Sidebar() {
  return (
    <aside className="rail">
      <NavLink to="/" className="rail-logo" aria-label="FXConvert dashboard">
        <BrandMark />
      </NavLink>

      <nav className="rail-nav" aria-label="Main">
        {LINKS.map(({ to, label, icon: Icon, end }) => (
          <NavLink key={to} to={to} end={end} className="rail-link">
            <Icon size={18} aria-hidden="true" />
            <span className="rail-label">{label}</span>
          </NavLink>
        ))}
      </nav>

      <a className="rail-link rail-about" href="https://twelvedata.com/" target="_blank" rel="noreferrer">
        <Info size={18} aria-hidden="true" />
        <span className="rail-label">About the rates (opens twelvedata.com)</span>
      </a>
    </aside>
  )
}
