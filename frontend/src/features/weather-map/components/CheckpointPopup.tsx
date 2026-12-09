import { Badge } from '../../../components/ui/Badge'
import type { Checkpoint, RouteOption } from '../../../types/analysis'
import { formatEta, formatInchesPerHour, formatMiles, formatWind } from '../../../utils/format'
import { RISK_LABELS } from '../riskColors'

type CheckpointPopupProps = {
  route: RouteOption
  checkpoint: Checkpoint
}

export function CheckpointPopupContent({ route, checkpoint }: CheckpointPopupProps) {
  const { weather } = checkpoint

  return (
    <div className="pr-3 text-ink">
      <p className="text-xs leading-snug text-muted">{route.label}</p>
      <div className="mt-1">
        <Badge tone={checkpoint.riskLevel}>{RISK_LABELS[checkpoint.riskLevel]}</Badge>
      </div>
      <p className="mt-2 text-xs leading-relaxed text-muted">
        {formatMiles(checkpoint.distanceAlongRouteMiles)} along the route
        <br />
        ETA {formatEta(checkpoint.eta)}
      </p>
      <dl className="mt-2 grid grid-cols-[3.25rem_1fr] gap-y-0.5 text-xs">
        <dt className="text-muted">Wind</dt>
        <dd>{formatWind(weather.windMph)}</dd>
        <dt className="text-muted">Rain</dt>
        <dd>{formatInchesPerHour(weather.rainInPerHour)}</dd>
        <dt className="text-muted">Snow</dt>
        <dd>{formatInchesPerHour(weather.snowInPerHour)}</dd>
      </dl>
      {checkpoint.forecastClamped ? (
        <p className="mt-2 text-xs text-muted">Forecast is limited to 48 hours.</p>
      ) : null}
    </div>
  )
}
