import { useCallback, useRef, useState } from 'react'
import { analyzeRoute } from '../../../services/analyzeRoute'
import type { AnalysisRequest, AnalysisResponse } from '../../../types/analysis'

type AnalysisStatus = 'idle' | 'loading' | 'ready' | 'error'

export function useRouteAnalysis() {
  const [status, setStatus] = useState<AnalysisStatus>('idle')
  const [result, setResult] = useState<AnalysisResponse | null>(null)
  const [selectedRouteId, setSelectedRouteId] = useState<string | null>(null)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const lastRequest = useRef<AnalysisRequest | null>(null)

  const submit = useCallback(async (request: AnalysisRequest) => {
    lastRequest.current = request
    setStatus('loading')
    setErrorMessage(null)
    try {
      const response = await analyzeRoute(request)
      const recommendedId = response.recommendation.recommendedRouteId
      const hasRecommended = response.routes.some((route) => route.id === recommendedId)
      setResult(response)
      setSelectedRouteId(hasRecommended ? recommendedId : (response.routes[0]?.id ?? null))
      setStatus('ready')
    } catch (error) {
      setResult(null)
      setSelectedRouteId(null)
      setStatus('error')
      setErrorMessage(
        error instanceof Error ? error.message : 'The route analysis could not be completed.',
      )
    }
  }, [])

  const selectRoute = useCallback((routeId: string) => {
    setSelectedRouteId(routeId)
  }, [])

  const retry = useCallback(() => {
    if (lastRequest.current) void submit(lastRequest.current)
  }, [submit])

  return { status, result, selectedRouteId, errorMessage, submit, selectRoute, retry }
}
