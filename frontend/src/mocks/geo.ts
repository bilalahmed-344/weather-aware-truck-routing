import type { LngLat } from '../types/analysis'

const EARTH_MILES = 3958.7613

export type MeasuredPoint = LngLat & {
  miles: number
}

export function distanceMiles(start: LngLat, end: LngLat): number {
  const toRadians = (degrees: number) => (degrees * Math.PI) / 180
  const latitudeDelta = toRadians(end.latitude - start.latitude)
  const longitudeDelta = toRadians(end.longitude - start.longitude)
  const startLat = toRadians(start.latitude)
  const endLat = toRadians(end.latitude)
  const haversine =
    Math.sin(latitudeDelta / 2) ** 2 +
    Math.cos(startLat) * Math.cos(endLat) * Math.sin(longitudeDelta / 2) ** 2

  return 2 * EARTH_MILES * Math.asin(Math.min(1, Math.sqrt(haversine)))
}

export function measurePath(waypoints: LngLat[]): MeasuredPoint[] {
  const points: MeasuredPoint[] = [{ ...waypoints[0], miles: 0 }]
  let miles = 0

  for (let index = 1; index < waypoints.length; index += 1) {
    miles += distanceMiles(waypoints[index - 1], waypoints[index])
    points.push({ ...waypoints[index], miles })
  }

  return points
}

export function pointAtMiles(path: MeasuredPoint[], miles: number): LngLat {
  const total = path[path.length - 1]?.miles ?? 0
  const target = Math.min(Math.max(miles, 0), total)

  for (let index = 1; index < path.length; index += 1) {
    const end = path[index]
    if (end.miles < target) continue

    const start = path[index - 1]
    const span = end.miles - start.miles
    const ratio = span === 0 ? 0 : (target - start.miles) / span
    return {
      longitude: start.longitude + (end.longitude - start.longitude) * ratio,
      latitude: start.latitude + (end.latitude - start.latitude) * ratio,
    }
  }

  const last = path[path.length - 1]
  return { longitude: last.longitude, latitude: last.latitude }
}

export function sampleMiles(totalMiles: number, intervalMiles: number): number[] {
  const miles = [0]
  for (let marker = intervalMiles; marker < totalMiles - 0.5; marker += intervalMiles) {
    miles.push(marker)
  }
  if (totalMiles > 0) miles.push(totalMiles)
  return miles
}
