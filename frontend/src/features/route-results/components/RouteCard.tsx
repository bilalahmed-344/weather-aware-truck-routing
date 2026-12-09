import { Badge } from '../../../components/ui/Badge'
import { routeColor } from '../../weather-map/routeColors'
import type { RouteOption } from '../../../types/analysis'
import { cn } from '../../../utils/cn'
import { formatAverageRisk, formatDuration, formatMiles } from '../../../utils/format'

type RouteCardProps = {
  route: RouteOption
  recommended: boolean
  selected: boolean
  onSelect: (routeId: string) => void
}

type MetricProps = {
  label: string
  value: string
}

function Metric({ label, value }: MetricProps) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="text-sm font-medium">{value}</dd>
    </div>
  )
}

export function RouteCard({ route, recommended, selected, onSelect }: RouteCardProps) {
  return (
    <li>
      <button
        type="button"
        aria-pressed={selected}
        onClick={() => onSelect(route.id)}
        className={cn(
          'w-full rounded-xl border px-4 py-3 text-left transition-colors',
          'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent',
          selected ? 'border-accent bg-accent/5 ring-1 ring-accent' : 'border-line hover:border-ink/20',
        )}
      >
        <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-1">
          <div className="flex min-w-0 items-center gap-2">
            <span
              aria-hidden="true"
              className="size-2.5 shrink-0 rounded-full"
              style={{ backgroundColor: routeColor(route.id) }}
            />
            <p className="text-sm leading-snug font-semibold">{route.label}</p>
          </div>
          <div className="flex shrink-0 flex-wrap justify-end gap-1">
            {recommended ? <Badge>Recommended</Badge> : null}
            {selected ? <span className="text-xs font-medium text-accent">Selected</span> : null}
            {route.eligible ? null : <Badge tone="no-travel">No travel</Badge>}
          </div>
        </div>
        <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 sm:grid-cols-3">
          <Metric label="Distance" value={formatMiles(route.distanceMiles)} />
          <Metric label="Duration" value={formatDuration(route.durationSeconds)} />
          <Metric label="No-travel miles" value={formatMiles(route.noTravelMiles)} />
          <Metric label="Severe miles" value={formatMiles(route.severeMiles)} />
          <Metric label="High miles" value={formatMiles(route.highMiles)} />
          <Metric label="Average risk" value={formatAverageRisk(route.averageRisk)} />
        </dl>
      </button>
    </li>
  )
}
