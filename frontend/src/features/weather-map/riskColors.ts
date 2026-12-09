import type { RiskLevel } from '../../types/analysis'

export const RISK_COLORS: Record<RiskLevel, string> = {
  low: '#059669',
  moderate: '#d97706',
  high: '#ea580c',
  severe: '#dc2626',
  'no-travel': '#1a2332',
}

export const RISK_LABELS: Record<RiskLevel, string> = {
  low: 'Low',
  moderate: 'Moderate',
  high: 'High',
  severe: 'Severe',
  'no-travel': 'No travel',
}
