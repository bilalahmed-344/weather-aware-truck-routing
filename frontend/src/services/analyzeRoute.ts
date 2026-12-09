import type { AxiosInstance } from 'axios'
import { analyzeRouteMock } from '../mocks/analyzeRoute'
import type { AnalysisRequest, AnalysisResponse } from '../types/analysis'
import { analysisErrorMessage } from './analysisError'
import { http } from './http'

const ANALYZE_PATH = '/route-analyses/'

function usesMockService(): boolean {
  return import.meta.env?.VITE_USE_MOCK !== 'false'
}

function isAnalysisResponse(value: unknown): value is AnalysisResponse {
  if (!value || typeof value !== 'object') return false
  const body = value as Record<string, unknown>
  const recommendation = body.recommendation
  const recommendedRouteId =
    recommendation && typeof recommendation === 'object'
      ? (recommendation as Record<string, unknown>).recommendedRouteId
      : undefined
  return (
    Array.isArray(body.routes) &&
    Array.isArray(body.corridor) &&
    typeof recommendedRouteId === 'string' &&
    typeof body.generatedAt === 'string' &&
    !!body.request &&
    typeof body.request === 'object'
  )
}

export async function requestRouteAnalysis(
  request: AnalysisRequest,
  client: AxiosInstance,
): Promise<AnalysisResponse> {
  let data: unknown
  try {
    const response = await client.post<unknown>(ANALYZE_PATH, request)
    data = response.data
  } catch (error) {
    throw new Error(analysisErrorMessage(error), { cause: error })
  }
  if (!isAnalysisResponse(data)) {
    throw new Error('The analysis service returned an unexpected response.')
  }
  return data
}

export function analyzeRoute(request: AnalysisRequest): Promise<AnalysisResponse> {
  if (usesMockService()) return analyzeRouteMock(request)
  return requestRouteAnalysis(request, http)
}
