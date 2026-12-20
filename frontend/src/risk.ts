import type { RiskLevel, RouteData, Segment } from './types'

// Ordered lowest -> highest so we can compare levels by index.
export const RISK_ORDER: RiskLevel[] = [
  'Low',
  'Moderate',
  'High',
  'Severe',
  'No Travel',
]

export const RISK_COLORS: Record<RiskLevel, string> = {
  Low: '#22c55e',
  Moderate: '#eab308',
  High: '#fb923c',
  Severe: '#ef4444',
  'No Travel': '#7f1d1d',
}

export function worst(a: RiskLevel, b: RiskLevel): RiskLevel {
  return RISK_ORDER.indexOf(a) >= RISK_ORDER.indexOf(b) ? a : b
}

/** Risk color for a segment, either at its ETA (hour === null) or at a
 *  specific forecast hour (used by the 0–48h slider preview). */
export function segmentColor(
  route: RouteData,
  segment: Segment,
  hour: number | null,
): string {
  if (hour === null) {
    return RISK_COLORS[segment.risk]
  }
  const grid = route.heatmap.grid
  const row = grid[Math.min(hour, grid.length - 1)] ?? []
  const a = row[segment.start_index] ?? 'Low'
  const b = row[segment.end_index] ?? 'Low'
  return RISK_COLORS[worst(a, b)]
}

export function formatHours(seconds: number): string {
  const h = Math.floor(seconds / 3600)
  const m = Math.round((seconds % 3600) / 60)
  return `${h}h ${m}m`
}

export function timeZoneLabel(): string {
  const parts = new Date()
    .toLocaleTimeString('en-us', { timeZoneName: 'short' })
    .split(' ')
  return parts[parts.length - 1] ?? 'local'
}

export function formatEta(iso: string): string {
  const d = new Date(iso)
  return d.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    timeZoneName: 'short',
  })
}

export function formatArrival(
  departureUtc: string,
  durationSeconds: number,
): string {
  const d = new Date(new Date(departureUtc).getTime() + durationSeconds * 1000)
  return d.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
}
