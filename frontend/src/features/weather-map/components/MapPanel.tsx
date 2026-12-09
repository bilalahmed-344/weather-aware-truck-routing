import { useState } from 'react'
import type { AnalysisResponse } from '../../../types/analysis'
import { ForecastSlider } from './ForecastSlider'
import { RiskLegend } from './RiskLegend'
import { RouteMap } from './RouteMap'

type MapPanelProps = {
  analysis: AnalysisResponse
  selectedRouteId: string | null
  onSelect: (routeId: string) => void
}

export function MapPanel({ analysis, selectedRouteId, onSelect }: MapPanelProps) {
  const [selection, setSelection] = useState<{ generatedAt: string; hour: number } | null>(null)
  const forecastHour = selection?.generatedAt === analysis.generatedAt ? selection.hour : 0

  return (
    <div className="flex flex-col gap-3">
      <RouteMap
        routes={analysis.routes}
        corridor={analysis.corridor}
        forecastHour={forecastHour}
        selectedRouteId={selectedRouteId}
        onSelect={onSelect}
      />
      <div className="flex flex-col gap-3 rounded-xl border border-line bg-paper px-3 py-3">
        <RiskLegend />
        <ForecastSlider
          hour={forecastHour}
          departureAt={analysis.request.departureAt}
          onChange={(hour) => setSelection({ generatedAt: analysis.generatedAt, hour })}
        />
        <p className="text-xs leading-relaxed text-muted">
          Corridor shading is the forecast risk for this hour. Checkpoint colors stay on the risk at arrival.
        </p>
      </div>
    </div>
  )
}
