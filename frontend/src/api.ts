import type { TripRequest, TripResponse } from './types'

// In production the backend runs on a different host (e.g. Render), so set
// VITE_API_BASE_URL to its origin (e.g. https://spotter-api.onrender.com).
// In development this is empty and the Vite dev server proxies /api.
const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

export async function fetchTrip(request: TripRequest): Promise<TripResponse> {
  const response = await fetch(`${API_BASE}/api/trip/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
  })

  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(body?.error || `Request failed (${response.status})`)
  }

  return response.json()
}
