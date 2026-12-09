import type { AnalysisResponse } from '../../../types/analysis'
import { RecommendationBanner } from './RecommendationBanner'
import { RouteCard } from './RouteCard'

type RouteComparisonProps = {
  analysis: AnalysisResponse
  selectedRouteId: string | null
  onSelect: (routeId: string) => void
}

export function RouteComparison({ analysis, selectedRouteId, onSelect }: RouteComparisonProps) {
  return (
    <div className="flex flex-col gap-3">
      <RecommendationBanner analysis={analysis} />
      <ul className="flex flex-col gap-2">
        {analysis.routes.map((route) => (
          <RouteCard
            key={route.id}
            route={route}
            recommended={route.id === analysis.recommendation.recommendedRouteId}
            selected={route.id === selectedRouteId}
            onSelect={onSelect}
          />
        ))}
      </ul>
      <p className="text-xs leading-relaxed text-muted">
        Average risk runs from 1 (low) to 5 (no travel), weighted by miles.
      </p>
    </div>
  )
}
