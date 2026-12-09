export function formatMiles(miles: number): string {
  return `${Math.round(miles).toLocaleString('en-US')} mi`
}

export function formatDuration(seconds: number): string {
  const minutes = Math.max(0, Math.round(seconds / 60))
  const hours = Math.floor(minutes / 60)
  const remainder = minutes % 60
  if (hours === 0) return `${remainder} min`
  if (remainder === 0) return `${hours} h`
  return `${hours} h ${remainder} min`
}

export function formatAverageRisk(score: number): string {
  return score.toFixed(1)
}

export function formatEta(iso: string): string {
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }).format(new Date(iso))
}

export function formatForecastHour(departureAt: string, hour: number): string {
  const start = new Date(departureAt)
  if (Number.isNaN(start.getTime())) return `${hour} h`
  const at = new Date(start.getTime() + hour * 60 * 60 * 1000)
  const clock = formatEta(at.toISOString())
  return hour === 0 ? `Departure · ${clock}` : `${hour} h · ${clock}`
}

export function formatWind(mph: number): string {
  return `${Math.round(mph)} mph`
}

export function formatInchesPerHour(value: number): string {
  return `${value.toFixed(2)} in/hr`
}
