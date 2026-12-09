export const CHECKPOINT_INTERVALS = [10, 25, 50] as const
export type CheckpointIntervalMiles = (typeof CHECKPOINT_INTERVALS)[number]

export const FORECAST_HOURS = 48
export const FORECAST_HOUR_COUNT = FORECAST_HOURS + 1

export const RISK_LEVELS = ['low', 'moderate', 'high', 'severe', 'no-travel'] as const
export type RiskLevel = (typeof RISK_LEVELS)[number]

export type LngLat = {
  longitude: number
  latitude: number
}

export type AnalysisRequest = {
  origin: string
  destination: string
  departureAt: string
  loadWeightLb: number
  checkpointIntervalMiles: CheckpointIntervalMiles
}

export type CheckpointWeather = {
  windMph: number
  rainInPerHour: number
  snowInPerHour: number
  windRisk: RiskLevel
  rainRisk: RiskLevel
  snowRisk: RiskLevel
  forecastAt: string
}

export type Checkpoint = {
  id: string
  distanceAlongRouteMiles: number
  longitude: number
  latitude: number
  eta: string
  weather: CheckpointWeather
  riskLevel: RiskLevel
  forecastClamped: boolean
}

export type RouteOption = {
  id: string
  label: string
  distanceMiles: number
  durationSeconds: number
  geometry: LngLat[]
  checkpoints: Checkpoint[]
  noTravelMiles: number
  severeMiles: number
  highMiles: number
  averageRisk: number
  eligible: boolean
}

export type Recommendation = {
  recommendedRouteId: string
  reason: string
}

export type CorridorSample = {
  id: string
  longitude: number
  latitude: number
  riskByHour: number[]
}

export type AnalysisResponse = {
  request: AnalysisRequest
  routes: RouteOption[]
  recommendation: Recommendation
  corridor: CorridorSample[]
  corridorMetric: 'risk'
  generatedAt: string
}
