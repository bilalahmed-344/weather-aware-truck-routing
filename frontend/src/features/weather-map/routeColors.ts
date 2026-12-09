const ROUTE_COLORS: Record<string, string> = {
  i94: '#1d4e89',
  'fort-wayne': '#b8431f',
  toledo: '#0f766e',
  'route-1': '#1d4e89',
  'route-2': '#b8431f',
  'route-3': '#0f766e',
}

export function routeColor(routeId: string): string {
  return ROUTE_COLORS[routeId] ?? '#1d4e89'
}
