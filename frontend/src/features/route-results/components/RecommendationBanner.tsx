import type { AnalysisResponse } from '../../../types/analysis'

type RecommendationBannerProps = {
  analysis: AnalysisResponse
}

export function RecommendationBanner({ analysis }: RecommendationBannerProps) {
  const recommended = analysis.routes.find(
    (route) => route.id === analysis.recommendation.recommendedRouteId,
  )

  return (
    <div className="rounded-xl border border-accent/30 bg-accent/5 px-4 py-3">
      <p className="text-xs font-medium tracking-wide text-accent uppercase">
        {analysis.request.origin} to {analysis.request.destination}
      </p>
      <p className="mt-1 text-sm font-semibold">{recommended?.label ?? 'No route recommended'}</p>
      <p className="mt-1 text-sm leading-relaxed text-muted">{analysis.recommendation.reason}</p>
    </div>
  )
}
