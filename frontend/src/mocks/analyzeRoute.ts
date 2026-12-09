import {
  FORECAST_HOUR_COUNT,
  FORECAST_HOURS,
  type AnalysisRequest,
  type AnalysisResponse,
  type Checkpoint,
  type CheckpointWeather,
  type CorridorSample,
  type LngLat,
  type Recommendation,
  type RiskLevel,
  type RouteOption,
} from '../types/analysis'
import { formatDuration, formatMiles } from '../utils/format'
import { measurePath, pointAtMiles, sampleMiles, type MeasuredPoint } from './geo'
import { combinedRisk, rainRisk, RISK_SCORE, snowRisk, windRiskForLoad } from './risk'

const TRUCK_MPH = 55
const GEOMETRY_STEP_MILES = 5
const CORRIDOR_STEP_MILES = 20

type RawWeather = {
  windMph: number
  rainInPerHour: number
  snowInPerHour: number
}

type RouteTemplate = {
  id: string
  label: string
  waypoints: LngLat[]
  weatherAt: (fraction: number) => RawWeather
}

const CHICAGO: LngLat = { longitude: -87.6298, latitude: 41.8781 }
const DETROIT: LngLat = { longitude: -83.0458, latitude: 42.3314 }

const ROUTE_TEMPLATES: RouteTemplate[] = [
  {
    id: 'i94',
    label: 'I-94 via Kalamazoo',
    waypoints: [
      CHICAGO,
      { longitude: -87.3464, latitude: 41.5934 },
      { longitude: -86.895, latitude: 41.7075 },
      { longitude: -86.4542, latitude: 42.1167 },
      { longitude: -85.5872, latitude: 42.2917 },
      { longitude: -84.4013, latitude: 42.2459 },
      { longitude: -83.743, latitude: 42.2808 },
      DETROIT,
    ],
    weatherAt(fraction) {
      if (fraction >= 0.28 && fraction <= 0.72) {
        return { windMph: 48, rainInPerHour: 0, snowInPerHour: 0.2 }
      }
      return { windMph: 14, rainInPerHour: 0.02, snowInPerHour: 0 }
    },
  },
  {
    id: 'fort-wayne',
    label: 'I-69 via Fort Wayne',
    waypoints: [
      CHICAGO,
      { longitude: -87.0611, latitude: 41.4731 },
      { longitude: -85.1394, latitude: 41.0793 },
      { longitude: -84.1052, latitude: 40.7426 },
      { longitude: -83.5379, latitude: 41.6528 },
      DETROIT,
    ],
    weatherAt(fraction) {
      if (fraction >= 0.34 && fraction <= 0.66) {
        return { windMph: 18, rainInPerHour: 0.3, snowInPerHour: 0 }
      }
      return { windMph: 12, rainInPerHour: 0.04, snowInPerHour: 0 }
    },
  },
  {
    id: 'toledo',
    label: 'I-80 via Toledo',
    waypoints: [
      CHICAGO,
      { longitude: -86.252, latitude: 41.6764 },
      { longitude: -84.5555, latitude: 41.6528 },
      { longitude: -83.5379, latitude: 41.6528 },
      DETROIT,
    ],
    weatherAt(fraction) {
      if (fraction >= 0.4 && fraction <= 0.68) {
        return { windMph: 58, rainInPerHour: 0.05, snowInPerHour: 0 }
      }
      if (fraction >= 0.15 && fraction <= 0.35) {
        return { windMph: 36, rainInPerHour: 0.12, snowInPerHour: 0 }
      }
      return { windMph: 18, rainInPerHour: 0.05, snowInPerHour: 0 }
    },
  },
]

function roundTo(value: number, places: number): number {
  const factor = 10 ** places
  return Math.round(value * factor) / factor
}

function weatherForCheckpoint(
  raw: RawWeather,
  loadWeightLb: number,
  forecastAt: string,
): CheckpointWeather {
  return {
    ...raw,
    windRisk: windRiskForLoad(raw.windMph, loadWeightLb),
    rainRisk: rainRisk(raw.rainInPerHour),
    snowRisk: snowRisk(raw.snowInPerHour),
    forecastAt,
  }
}

function checkpointRisk(weather: CheckpointWeather): RiskLevel {
  return combinedRisk([weather.windRisk, weather.rainRisk, weather.snowRisk])
}

function buildGeometry(path: MeasuredPoint[], totalMiles: number): LngLat[] {
  const geometry: LngLat[] = []
  for (let miles = 0; miles < totalMiles; miles += GEOMETRY_STEP_MILES) {
    geometry.push(pointAtMiles(path, miles))
  }
  geometry.push(pointAtMiles(path, totalMiles))
  return geometry
}

function buildCheckpoints(
  routeId: string,
  path: MeasuredPoint[],
  totalMiles: number,
  template: RouteTemplate,
  request: AnalysisRequest,
  generatedAtMs: number,
  durationSeconds: number,
): Checkpoint[] {
  const horizonMs = generatedAtMs + FORECAST_HOURS * 60 * 60 * 1000
  const departureMs = new Date(request.departureAt).getTime()

  return sampleMiles(totalMiles, request.checkpointIntervalMiles).map((miles, index) => {
    const point = pointAtMiles(path, miles)
    const fraction = totalMiles === 0 ? 0 : miles / totalMiles
    const etaMs = departureMs + durationSeconds * 1000 * fraction
    const forecastClamped = etaMs > horizonMs
    const weather = weatherForCheckpoint(
      template.weatherAt(fraction),
      request.loadWeightLb,
      new Date(Math.min(etaMs, horizonMs)).toISOString(),
    )

    return {
      id: `${routeId}-${index}`,
      distanceAlongRouteMiles: roundTo(miles, 1),
      longitude: point.longitude,
      latitude: point.latitude,
      eta: new Date(etaMs).toISOString(),
      weather,
      riskLevel: checkpointRisk(weather),
      forecastClamped,
    }
  })
}

function segmentStats(checkpoints: Checkpoint[]) {
  const buckets: Record<RiskLevel, number> = {
    low: 0,
    moderate: 0,
    high: 0,
    severe: 0,
    'no-travel': 0,
  }
  let coveredMiles = 0

  for (let index = 1; index < checkpoints.length; index += 1) {
    const length =
      checkpoints[index].distanceAlongRouteMiles - checkpoints[index - 1].distanceAlongRouteMiles
    if (length <= 0) continue
    const level = combinedRisk([
      checkpoints[index - 1].riskLevel,
      checkpoints[index].riskLevel,
    ])
    buckets[level] += length
    coveredMiles += length
  }

  const averageRisk =
    coveredMiles === 0
      ? 1
      : (Object.keys(buckets) as RiskLevel[]).reduce(
          (total, level) => total + buckets[level] * RISK_SCORE[level],
          0,
        ) / coveredMiles

  return {
    noTravelMiles: roundTo(buckets['no-travel'], 1),
    severeMiles: roundTo(buckets.severe, 1),
    highMiles: roundTo(buckets.high, 1),
    averageRisk: roundTo(averageRisk, 2),
  }
}

function buildRoute(
  template: RouteTemplate,
  request: AnalysisRequest,
  generatedAtMs: number,
): RouteOption {
  const path = measurePath(template.waypoints)
  const totalMiles = path[path.length - 1]?.miles ?? 0
  const durationSeconds = Math.round((totalMiles / TRUCK_MPH) * 3600)
  const checkpoints = buildCheckpoints(
    template.id,
    path,
    totalMiles,
    template,
    request,
    generatedAtMs,
    durationSeconds,
  )
  const stats = segmentStats(checkpoints)

  return {
    id: template.id,
    label: template.label,
    distanceMiles: roundTo(totalMiles, 1),
    durationSeconds,
    geometry: buildGeometry(path, totalMiles),
    checkpoints,
    ...stats,
    eligible: stats.noTravelMiles === 0,
  }
}

function compareRoutes(left: RouteOption, right: RouteOption): number {
  return (
    left.noTravelMiles - right.noTravelMiles ||
    left.severeMiles - right.severeMiles ||
    left.highMiles - right.highMiles ||
    left.averageRisk - right.averageRisk ||
    left.durationSeconds - right.durationSeconds
  )
}

function recommendationFor(routes: RouteOption[]): Recommendation {
  const [best, runnerUp] = routes
  if (!best) {
    return { recommendedRouteId: '', reason: 'No routes were returned.' }
  }
  if (!runnerUp) {
    return {
      recommendedRouteId: best.id,
      reason: `${best.label} is the only option.`,
    }
  }

  if (best.noTravelMiles !== runnerUp.noTravelMiles) {
    return {
      recommendedRouteId: best.id,
      reason: `Fewest no-travel miles (${formatMiles(best.noTravelMiles)} vs ${formatMiles(runnerUp.noTravelMiles)} on ${runnerUp.label}).`,
    }
  }
  if (best.severeMiles !== runnerUp.severeMiles) {
    return {
      recommendedRouteId: best.id,
      reason: `Fewest severe miles (${formatMiles(best.severeMiles)} vs ${formatMiles(runnerUp.severeMiles)} on ${runnerUp.label}).`,
    }
  }
  if (best.highMiles !== runnerUp.highMiles) {
    return {
      recommendedRouteId: best.id,
      reason: `Fewest high-risk miles (${formatMiles(best.highMiles)} vs ${formatMiles(runnerUp.highMiles)} on ${runnerUp.label}).`,
    }
  }
  if (best.averageRisk !== runnerUp.averageRisk) {
    return {
      recommendedRouteId: best.id,
      reason: `Lowest average risk (${best.averageRisk.toFixed(1)} vs ${runnerUp.averageRisk.toFixed(1)} on ${runnerUp.label}).`,
    }
  }
  return {
    recommendedRouteId: best.id,
    reason: `Shortest travel time among routes with the same risk (${formatDuration(best.durationSeconds)} vs ${formatDuration(runnerUp.durationSeconds)} on ${runnerUp.label}).`,
  }
}

function corridorRisk(longitude: number, hour: number): number {
  const stormCenter = -87.8 + (hour / FORECAST_HOURS) * 5
  const distance = Math.abs(longitude - stormCenter)
  if (distance < 0.2) return 5
  if (distance < 0.55) return 4
  if (distance < 1.1) return 3
  if (distance < 1.8) return 2
  return 1
}

function buildCorridor(routes: RouteOption[]): CorridorSample[] {
  const samples: CorridorSample[] = []

  routes.forEach((route) => {
    const total = route.distanceMiles
    sampleMiles(total, CORRIDOR_STEP_MILES).forEach((miles, index) => {
      const fraction = total === 0 ? 0 : miles / total
      const start = route.geometry[0]
      const end = route.geometry[route.geometry.length - 1]
      const along = route.geometry[Math.min(route.geometry.length - 1, Math.round(fraction * (route.geometry.length - 1)))]
      const point = along ?? start ?? end
      const riskByHour = Array.from({ length: FORECAST_HOUR_COUNT }, (_, hour) =>
        corridorRisk(point.longitude, hour),
      )
      samples.push({
        id: `${route.id}-corridor-${index}`,
        longitude: point.longitude,
        latitude: point.latitude,
        riskByHour,
      })
    })
  })

  return samples
}

export function buildAnalysis(request: AnalysisRequest, generatedAt = new Date()): AnalysisResponse {
  const generatedAtMs = generatedAt.getTime()
  const routes = ROUTE_TEMPLATES.map((template) => buildRoute(template, request, generatedAtMs)).sort(
    compareRoutes,
  )

  return {
    request,
    routes,
    recommendation: recommendationFor(routes),
    corridor: buildCorridor(routes),
    corridorMetric: 'risk',
    generatedAt: generatedAt.toISOString(),
  }
}

const FIXTURE_DEPARTURE = '2026-06-15T15:00:00.000Z'

function assertDemoStory() {
  const generatedAt = new Date('2026-06-15T12:00:00.000Z')
  for (const checkpointIntervalMiles of [10, 25, 50] as const) {
    const analysis = buildAnalysis(
      {
        origin: 'Chicago, IL',
        destination: 'Detroit, MI',
        departureAt: FIXTURE_DEPARTURE,
        loadWeightLb: 25_000,
        checkpointIntervalMiles,
      },
      generatedAt,
    )
    const byId = Object.fromEntries(analysis.routes.map((route) => [route.id, route]))
    const fortWayne = byId['fort-wayne']
    const i94 = byId.i94
    const toledo = byId.toledo
    if (
      analysis.recommendation.recommendedRouteId !== 'fort-wayne' ||
      fortWayne.noTravelMiles !== 0 ||
      fortWayne.severeMiles !== 0 ||
      i94.severeMiles <= 0 ||
      toledo.noTravelMiles <= 0 ||
      analysis.corridor.some((sample) => sample.riskByHour.length !== FORECAST_HOUR_COUNT)
    ) {
      throw new Error(`Demo route ranking failed at a ${checkpointIntervalMiles}-mile interval.`)
    }
  }

  const heavy = buildAnalysis(
    {
      origin: 'Chicago, IL',
      destination: 'Detroit, MI',
      departureAt: FIXTURE_DEPARTURE,
      loadWeightLb: 45_000,
      checkpointIntervalMiles: 25,
    },
    generatedAt,
  )
  const heavyI94 = heavy.routes.find((route) => route.id === 'i94')
  if (heavy.recommendation.recommendedRouteId !== 'fort-wayne' || !heavyI94 || heavyI94.noTravelMiles <= 0) {
    throw new Error('A 45,000 lb load should turn the I-94 severe wind into no-travel.')
  }
}

if (import.meta.env?.DEV) {
  assertDemoStory()
}

export function analyzeRouteMock(request: AnalysisRequest): Promise<AnalysisResponse> {
  return new Promise((resolve) => {
    window.setTimeout(() => resolve(buildAnalysis(request)), 400)
  })
}
