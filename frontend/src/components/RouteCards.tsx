import type { RouteData } from '../types'
import { RISK_COLORS, RISK_ORDER, formatArrival, formatHours } from '../risk'

interface Props {
  routes: RouteData[]
  departureUtc: string
}

export default function RouteCards({ routes, departureUtc }: Props) {
  return (
    <div className="cards">
      {routes.map((route) => (
        <div
          key={route.id}
          className={`card${route.recommended ? ' recommended' : ''}`}
          style={{ animationDelay: `${route.id * 90}ms` }}
        >
          <div className="card-header">
            <h3>Route {route.id + 1}</h3>
            {route.recommended && <span className="badge">✓ Recommended</span>}
          </div>

          <div className="card-meta">
            <div>
              <span className="meta-label">Arrives</span>
              <span className="meta-value">
                {formatArrival(departureUtc, route.duration_seconds)}
              </span>
            </div>
            <div>
              <span className="meta-label">Distance</span>
              <span className="meta-value">{route.distance_miles} mi</span>
            </div>
            <div>
              <span className="meta-label">Time</span>
              <span className="meta-value">
                {formatHours(route.duration_seconds)}
              </span>
            </div>
            <div>
              <span className="meta-label">Avg risk (0–4)</span>
              <span className="meta-value">{route.avg_risk.toFixed(2)}</span>
            </div>
          </div>

          <div className="risk-bar">
            {RISK_ORDER.map((level) => {
              const miles = route.risk_summary[level] ?? 0
              const total = route.risk_summary.total || 1
              const pct = (miles / total) * 100
              if (pct <= 0) return null
              return (
                <span
                  key={level}
                  style={{
                    width: `${pct}%`,
                    background: RISK_COLORS[level],
                  }}
                  title={`${level}: ${Math.round(miles)} mi`}
                />
              )
            })}
          </div>

          <div className="risk-legend">
            {RISK_ORDER.map((level) => (
              <span key={level}>
                <i style={{ background: RISK_COLORS[level] }} />
                {level}: {Math.round(route.risk_summary[level] ?? 0)} mi
              </span>
            ))}
          </div>

          <div className="wx-chips">
            <span className="wx-chip">💨 {maxWind(route)} mph</span>
            <span className="wx-chip">🌧 {maxRain(route)} in/hr</span>
            <span className="wx-chip">🌨 {maxSnow(route)} in/hr</span>
          </div>

          {route.recommended && route.recommendation_reason && (
            <p className="reason">{route.recommendation_reason}</p>
          )}
        </div>
      ))}
    </div>
  )
}

function maxWind(route: RouteData): number {
  return Math.round(
    Math.max(...route.checkpoints.map((c) => c.wind_mph), 0),
  )
}

function maxRain(route: RouteData): number {
  return Number(Math.max(...route.checkpoints.map((c) => c.rain_in), 0).toFixed(2))
}

function maxSnow(route: RouteData): number {
  return Number(Math.max(...route.checkpoints.map((c) => c.snow_in), 0).toFixed(2))
}
