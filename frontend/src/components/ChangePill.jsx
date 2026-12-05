import { Minus, TrendingDown, TrendingUp } from 'lucide-react'
import { direction, formatPercent } from '../utils/format.js'

const STYLES = {
  1: { icon: TrendingUp, className: 'is-up', word: 'Up' },
  0: { icon: Minus, className: 'is-flat', word: 'Unchanged' },
  '-1': { icon: TrendingDown, className: 'is-down', word: 'Down' },
}

/** "↗ +0.07%" in a soft pill. Direction is shown by the icon and the sign, not by colour alone. */
export default function ChangePill({ value }) {
  const style = STYLES[direction(value)]
  const Icon = style.icon
  return (
    <span className={`change-pill ${style.className}`} title={`${style.word} ${String(value).replace('-', '')}%`}>
      <Icon size={13} aria-hidden="true" />
      {formatPercent(value)}
    </span>
  )
}
