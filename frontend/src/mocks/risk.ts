import type { RiskLevel } from '../types/analysis'

export const RISK_SCORE: Record<RiskLevel, number> = {
  low: 1,
  moderate: 2,
  high: 3,
  severe: 4,
  'no-travel': 5,
}

export function worseRisk(left: RiskLevel, right: RiskLevel): RiskLevel {
  return RISK_SCORE[left] >= RISK_SCORE[right] ? left : right
}

export function windRiskForLoad(windMph: number, loadWeightLb: number): RiskLevel {
  if (windMph >= 55) return 'no-travel'
  if (windMph >= 45 && loadWeightLb > 30_000) return 'no-travel'
  if (windMph >= 45) return 'severe'
  if (windMph >= 35 && loadWeightLb > 40_000) return 'severe'
  if (windMph >= 35) return 'high'
  if (windMph >= 25) return 'moderate'
  return 'low'
}

export function rainRisk(inchesPerHour: number): RiskLevel {
  if (inchesPerHour > 1) return 'no-travel'
  if (inchesPerHour >= 0.5) return 'severe'
  if (inchesPerHour >= 0.25) return 'high'
  if (inchesPerHour >= 0.1) return 'moderate'
  return 'low'
}

export function snowRisk(inchesPerHour: number): RiskLevel {
  if (inchesPerHour > 3) return 'no-travel'
  if (inchesPerHour >= 2) return 'severe'
  if (inchesPerHour >= 1) return 'high'
  if (inchesPerHour >= 0.5) return 'moderate'
  return 'low'
}

export function combinedRisk(levels: RiskLevel[]): RiskLevel {
  return levels.reduce((worst, level) => worseRisk(worst, level), 'low')
}
