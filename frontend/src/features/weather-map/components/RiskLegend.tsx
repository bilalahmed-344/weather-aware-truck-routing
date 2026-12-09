import { RISK_LEVELS } from '../../../types/analysis'
import { RISK_COLORS, RISK_LABELS } from '../riskColors'

export function RiskLegend() {
  return (
    <ul aria-label="Risk levels" className="flex flex-wrap gap-x-3 gap-y-1.5">
      {RISK_LEVELS.map((level) => (
        <li key={level} className="flex items-center gap-1.5 text-xs text-ink">
          <span
            className="size-2.5 shrink-0 rounded-full ring-1 ring-black/15 ring-inset"
            style={{ backgroundColor: RISK_COLORS[level] }}
            aria-hidden
          />
          {RISK_LABELS[level]}
        </li>
      ))}
    </ul>
  )
}
