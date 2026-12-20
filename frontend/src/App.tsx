import { useMemo, useState } from 'react'
import { fetchTrip } from './api'
import type { RouteData, TripRequest, TripResponse } from './types'
import TripForm from './components/TripForm'
import RouteMap from './components/RouteMap'
import RouteCards from './components/RouteCards'
import HeatmapPanel from './components/HeatmapPanel'
import TruckLoader from './components/TruckLoader'
import { RISK_COLORS, RISK_ORDER, timeZoneLabel } from './risk'

function toLocalInputValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`
  )
}

export default function App() {
  const initialRequest = useMemo<TripRequest>(() => {
    const departure = new Date(Date.now() + 12 * 3600 * 1000)
    departure.setMinutes(0, 0, 0)
    return {
      origin: 'Denver, CO',
      destination: 'Salt Lake City, UT',
      departure: toLocalInputValue(departure),
      load_weight_lbs: 45000,
    }
  }, [])

  const [data, setData] = useState<TripResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [previewHour, setPreviewHour] = useState<number | null>(null)
  const [heatmapRouteId, setHeatmapRouteId] = useState(0)

  const handleSubmit = async (request: TripRequest) => {
    setLoading(true)
    setError(null)
    try {
      const result = await fetchTrip(request)
      setData(result)
      setPreviewHour(null)
      setHeatmapRouteId(result.recommended_route_index)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Something went wrong')
      setData(null) // clear stale results so they don't sit under the error
    } finally {
      setLoading(false)
    }
  }

  const heatmapRoute: RouteData | undefined =
    data?.routes.find((r) => r.id === heatmapRouteId) ?? data?.routes[0]

  return (
    <div className="app">
      <header className="header">
        <h1>
          Spotter AI <span>Weather-Aware Truck Routing</span>
        </h1>
        <p>
          Plan the safest route: weather checkpoints along each route, risk
          levels, and a clear recommendation.
        </p>
      </header>

      <section className="panel">
        <TripForm
          initial={initialRequest}
          loading={loading}
          onSubmit={handleSubmit}
        />
        <p className="tz-note">
          Times shown in your local timezone ({timeZoneLabel()}); ETA is
          departure time + driving time.
        </p>
      </section>

      {error && <div className="error">{error}</div>}

      {data?.used_sample_data && (
        <div className="sample-banner">
          ⚠️ Live routing/weather APIs were unreachable, so this result uses
          deterministic <strong>sample data</strong>.
        </div>
      )}

      {loading && (
        <div className="hero">
          <TruckLoader label="Routing & checking weather along the way…" />
        </div>
      )}

      {data && (
        <div className={loading ? 'dimmed' : ''}>
          <div className="main">
            <div className="map-panel">
              <RouteMap routes={data.routes} previewHour={previewHour} />
              <div className="legend">
                {RISK_ORDER.map((level) => (
                  <span key={level}>
                    <i style={{ background: RISK_COLORS[level] }} />
                    {level}
                  </span>
                ))}
              </div>
            </div>
            <RouteCards routes={data.routes} departureUtc={data.departure_utc} />
          </div>

          {heatmapRoute && (
            <section className="heatmap-panel">
              <div className="heatmap-head">
                <h2>Weather risk heatmap</h2>
                <div className="heatmap-tabs">
                  {data.routes.map((r) => (
                    <button
                      key={r.id}
                      className={r.id === heatmapRoute.id ? 'active' : ''}
                      onClick={() => setHeatmapRouteId(r.id)}
                    >
                      Route {r.id + 1}
                    </button>
                  ))}
                </div>
              </div>
              <HeatmapPanel
                route={heatmapRoute}
                previewHour={previewHour}
                onHourChange={setPreviewHour}
              />
            </section>
          )}
        </div>
      )}

      {!data && !loading && !error && (
        <div className="hero">
          <TruckLoader />
          <h2>Plan the safest truck route</h2>
          <p>Enter a trip above and press “Find routes”.</p>
        </div>
      )}
    </div>
  )
}
