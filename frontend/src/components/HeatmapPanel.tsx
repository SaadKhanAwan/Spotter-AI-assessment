import { useEffect, useRef, useState } from 'react'
import type { RouteData } from '../types'
import { RISK_COLORS, RISK_ORDER } from '../risk'

const HOURS = 49 // 0–48 inclusive

const PAD_L = 46
const PAD_R = 44
const PAD_T = 8
const PAD_B = 28

interface Props {
  route: RouteData
  previewHour: number | null
  onHourChange: (hour: number | null) => void
}

interface HoverInfo {
  hour: number
  cpIndex: number
  x: number
  y: number
}

function formatHour(iso: string): string {
  const d = new Date(`${iso}Z`)
  return d.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
  })
}

export default function HeatmapPanel({
  route,
  previewHour,
  onHourChange,
}: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const [hover, setHover] = useState<HoverInfo | null>(null)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return

    const draw = () => {
      const dpr = window.devicePixelRatio || 1
      const width = canvas.clientWidth
      const height = canvas.clientHeight
      canvas.width = width * dpr
      canvas.height = height * dpr
      const ctx = canvas.getContext('2d')
      if (!ctx) return
      ctx.scale(dpr, dpr)
      ctx.clearRect(0, 0, width, height)

      const plotW = width - PAD_L - PAD_R
      const plotH = height - PAD_T - PAD_B
      const totalMiles = route.distance_miles || 1
      const xFor = (miles: number) => PAD_L + (miles / totalMiles) * plotW
      const yFor = (h: number) => PAD_T + (h / (HOURS - 1)) * plotH

      const cps = route.checkpoints
      const grid = route.heatmap.grid
      const cellH = plotH / (HOURS - 1)

      // Cells: x = distance along route, y = forecast hour.
      for (let h = 0; h < HOURS; h++) {
        const y = yFor(h)
        for (let i = 0; i < cps.length; i++) {
          const x0 = xFor(cps[i].distance_miles)
          const x1 =
            i === cps.length - 1
              ? PAD_L + plotW
              : xFor(cps[i + 1].distance_miles)
          const risk = grid[h]?.[i] ?? 'Low'
          ctx.fillStyle = RISK_COLORS[risk]
          ctx.fillRect(x0, y, Math.max(x1 - x0, 0.5), cellH + 0.5)
        }
      }

      // Hour axis + gridlines.
      ctx.fillStyle = '#64748b'
      ctx.font = '10px system-ui, sans-serif'
      ctx.textAlign = 'right'
      ctx.textBaseline = 'middle'
      for (const h of [0, 12, 24, 36, 48]) {
        const y = yFor(h)
        ctx.fillText(`${h}h`, PAD_L - 6, y)
        ctx.strokeStyle = '#e2e8f0'
        ctx.beginPath()
        ctx.moveTo(PAD_L, y)
        ctx.lineTo(PAD_L + plotW, y)
        ctx.stroke()
      }

      // Distance axis — clamp the last label inside the canvas.
      ctx.textBaseline = 'top'
      for (const f of [0, 0.25, 0.5, 0.75, 1]) {
        const x = xFor(f * totalMiles)
        const label = `${Math.round(f * totalMiles)} mi`
        ctx.textAlign = f === 1 ? 'right' : f === 0 ? 'left' : 'center'
        ctx.fillText(label, x, PAD_T + plotH + 4)
      }

      // Highlight the selected forecast hour.
      if (previewHour !== null) {
        const y = yFor(previewHour)
        ctx.strokeStyle = '#0f172a'
        ctx.lineWidth = 2
        ctx.beginPath()
        ctx.moveTo(PAD_L, y)
        ctx.lineTo(PAD_L + plotW, y)
        ctx.stroke()
      }
    }

    draw()
    window.addEventListener('resize', draw)
    return () => window.removeEventListener('resize', draw)
  }, [route, previewHour])

  const handleMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current
    if (!canvas) return
    const rect = canvas.getBoundingClientRect()
    const x = e.clientX - rect.left
    const y = e.clientY - rect.top
    const plotW = rect.width - PAD_L - PAD_R
    const plotH = rect.height - PAD_T - PAD_B
    if (x < PAD_L || x > PAD_L + plotW || y < PAD_T || y > PAD_T + plotH) {
      setHover(null)
      return
    }
    const totalMiles = route.distance_miles || 1
    const miles = ((x - PAD_L) / plotW) * totalMiles
    const hour = Math.round(((y - PAD_T) / plotH) * (HOURS - 1))

    let cpIndex = 0
    for (let i = 0; i < route.checkpoints.length; i++) {
      if (route.checkpoints[i].distance_miles <= miles) cpIndex = i
    }

    setHover({ hour, cpIndex, x: e.clientX - rect.left, y: e.clientY - rect.top })
  }

  const hoverRisk =
    hover !== null
      ? (route.heatmap.grid[hover.hour]?.[hover.cpIndex] ?? 'Low')
      : null

  return (
    <div className="heatmap">
      <div className="heatmap-caption">
        <span>Forecast hour (0–48h) ↓</span>
        <span>Distance along route →</span>
      </div>

      <div className="heatmap-canvas-wrap">
        <canvas
          ref={canvasRef}
          className="heatmap-canvas"
          onMouseMove={handleMove}
          onMouseLeave={() => setHover(null)}
        />
        {hover && hoverRisk && (
          <div
            className="heatmap-tooltip"
            style={{ left: hover.x + 12, top: hover.y - 10 }}
          >
            <strong style={{ color: RISK_COLORS[hoverRisk] }}>
              {hoverRisk}
            </strong>
            <br />
            {formatHour(route.heatmap.hours[hover.hour] ?? '')} · ~
            {Math.round(route.checkpoints[hover.cpIndex]?.distance_miles ?? 0)} mi
          </div>
        )}
      </div>

      <div className="heatmap-legend">
        {RISK_ORDER.map((level) => (
          <span key={level}>
            <i style={{ background: RISK_COLORS[level] }} />
            {level}
          </span>
        ))}
      </div>

      <div className="slider-row">
        <span>Forecast hour</span>
        <input
          type="range"
          min={0}
          max={48}
          value={previewHour ?? 0}
          onChange={(e) => onHourChange(Number(e.target.value))}
        />
        <span className="hour-value">{previewHour ?? 0}h</span>
        {previewHour !== null && (
          <button className="reset" onClick={() => onHourChange(null)}>
            Reset to trip ETA
          </button>
        )}
      </div>
    </div>
  )
}
