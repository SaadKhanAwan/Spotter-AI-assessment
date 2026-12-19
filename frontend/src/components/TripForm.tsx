import { useState, type FormEvent } from 'react'
import type { TripRequest } from '../types'

interface Props {
  initial: TripRequest
  loading: boolean
  onSubmit: (request: TripRequest) => void
}

export default function TripForm({ initial, loading, onSubmit }: Props) {
  const [origin, setOrigin] = useState(initial.origin)
  const [destination, setDestination] = useState(initial.destination)
  const [departure, setDeparture] = useState(initial.departure)
  const [loadWeight, setLoadWeight] = useState(String(initial.load_weight_lbs))

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    // datetime-local gives local time; convert to a UTC instant for the API.
    const iso = new Date(departure).toISOString()
    onSubmit({
      origin: origin.trim(),
      destination: destination.trim(),
      departure: iso,
      load_weight_lbs: Number(loadWeight) || 0,
    })
  }

  return (
    <form className="trip-form" onSubmit={handleSubmit}>
      <label>
        <span>Origin</span>
        <input
          type="text"
          value={origin}
          onChange={(e) => setOrigin(e.target.value)}
          placeholder="e.g. Denver, CO"
          required
        />
      </label>
      <label>
        <span>Destination</span>
        <input
          type="text"
          value={destination}
          onChange={(e) => setDestination(e.target.value)}
          placeholder="e.g. Salt Lake City, UT"
          required
        />
      </label>
      <label>
        <span>Departure</span>
        <input
          type="datetime-local"
          value={departure}
          onChange={(e) => setDeparture(e.target.value)}
          required
        />
      </label>
      <label>
        <span>Load weight (lb)</span>
        <input
          type="number"
          min={0}
          value={loadWeight}
          onChange={(e) => setLoadWeight(e.target.value)}
          required
        />
      </label>
      <button type="submit" disabled={loading}>
        {loading ? 'Routing…' : 'Find routes'}
      </button>
    </form>
  )
}
