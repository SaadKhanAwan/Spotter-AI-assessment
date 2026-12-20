export type RiskLevel =
  | 'Low'
  | 'Moderate'
  | 'High'
  | 'Severe'
  | 'No Travel'

export interface TripRequest {
  origin: string
  destination: string
  departure: string // ISO-8601 (UTC)
  load_weight_lbs: number
}

export interface Place {
  name: string
  latitude: number
  longitude: number
}

export interface Checkpoint {
  index: number
  latitude: number
  longitude: number
  distance_miles: number
  eta: string
  wind_mph: number
  rain_in: number
  snow_in: number
  risk: RiskLevel
}

export interface Segment {
  start_index: number
  end_index: number
  miles: number
  risk: RiskLevel
  geometry: [number, number][] // [lon, lat]
}

export interface Heatmap {
  hours: string[]
  grid: RiskLevel[][] // [hour][checkpoint]
}

export interface RouteData {
  id: number
  distance_miles: number
  duration_seconds: number
  geometry: [number, number][] // [lon, lat]
  checkpoints: Checkpoint[]
  segments: Segment[]
  heatmap: Heatmap
  risk_summary: Record<RiskLevel | 'total', number>
  severe_miles: number
  high_miles: number
  avg_risk: number
  rank?: number
  recommended?: boolean
  recommendation_reason?: string
}

export interface TripResponse {
  origin: Place
  destination: Place
  departure_utc: string
  load_weight_lbs: number
  recommended_route_index: number
  recommendation_reason: string
  used_sample_data?: boolean
  routes: RouteData[]
}
