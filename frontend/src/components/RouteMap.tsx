import { useEffect, useRef } from 'react'
import {
  CircleMarker,
  MapContainer,
  Polyline,
  TileLayer,
  Tooltip,
  useMap,
} from 'react-leaflet'
import L from 'leaflet'
import type { RouteData } from '../types'
import { RISK_COLORS, segmentColor, formatEta } from '../risk'

function toLatLng(coords: [number, number][]): [number, number][] {
  return coords.map(([lon, lat]) => [lat, lon])
}

function boundsFor(routes: RouteData[]): L.LatLngBounds {
  return L.latLngBounds(routes.flatMap((r) => toLatLng(r.geometry)))
}

function FitBounds({ routes }: { routes: RouteData[] }) {
  const map = useMap()
  useEffect(() => {
    if (routes.length) {
      map.fitBounds(boundsFor(routes), { padding: [40, 40] })
    }
  }, [routes, map])
  return null
}

// Exposes the Leaflet map instance to the parent so the "Fit routes" button
// (rendered outside the map) can call fitBounds.
function MapBridge({ onReady }: { onReady: (map: L.Map) => void }) {
  const map = useMap()
  useEffect(() => {
    onReady(map)
  }, [map, onReady])
  return null
}

interface Props {
  routes: RouteData[] | null
  previewHour: number | null
}

export default function RouteMap({ routes, previewHour }: Props) {
  const mapRef = useRef<L.Map | null>(null)

  const fitAll = () => {
    if (mapRef.current && routes && routes.length) {
      mapRef.current.fitBounds(boundsFor(routes), { padding: [40, 40] })
    }
  }

  return (
    <div className="map-wrap">
      <MapContainer
        center={[39.5, -98.35]}
        zoom={4}
        className="map-container"
        scrollWheelZoom={false}
      >
        <TileLayer
          attribution='&copy; OpenStreetMap contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {routes && <FitBounds routes={routes} />}
        <MapBridge onReady={(m) => (mapRef.current = m)} />
        {routes?.map((route) => (
          <RouteLayer key={route.id} route={route} previewHour={previewHour} />
        ))}
      </MapContainer>

      <button type="button" className="fit-button" onClick={fitAll}>
        ⤢ Fit routes
      </button>
    </div>
  )
}

function RouteLayer({
  route,
  previewHour,
}: {
  route: RouteData
  previewHour: number | null
}) {
  const weight = route.recommended ? 6 : 4
  const opacity = route.recommended ? 1 : 0.65
  const dashArray = route.recommended ? undefined : '6 6'

  return (
    <>
      {route.segments.map((seg, i) => (
        <Polyline
          key={i}
          positions={toLatLng(seg.geometry)}
          pathOptions={{
            color: segmentColor(route, seg, previewHour),
            weight,
            opacity,
            dashArray,
          }}
        />
      ))}

      {route.checkpoints.map((cp) => {
        const color =
          previewHour === null
            ? RISK_COLORS[cp.risk]
            : RISK_COLORS[
                route.heatmap.grid[
                  Math.min(previewHour, route.heatmap.grid.length - 1)
                ]?.[cp.index] ?? cp.risk
              ]
        return (
          <CircleMarker
            key={cp.index}
            center={[cp.latitude, cp.longitude]}
            radius={6}
            pathOptions={{
              color,
              weight: 2,
              fillColor: color,
              fillOpacity: 0.9,
            }}
          >
            <Tooltip>
              <div className="tooltip">
                <strong>Checkpoint {cp.index}</strong> · {cp.risk}
                <br />
                ETA: {formatEta(cp.eta)}
                <br />
                Wind {cp.wind_mph} mph · Rain {cp.rain_in} in/hr · Snow{' '}
                {cp.snow_in} in/hr
              </div>
            </Tooltip>
          </CircleMarker>
        )
      })}
    </>
  )
}
