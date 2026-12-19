import { useEffect, useRef } from 'react'
import type { RouteData } from '../types'
import { RISK_COLORS } from '../risk'

const HOURS = 49 // 0–48 inclusive

interface Props {
  route: RouteData
  previewHour: number | null
  onHourChange: (hour: number | null) => void
}

export default function HeatmapPanel({
  route,
  previewHour,
  onHourChange,
}: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null)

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

      const padL = 42
      const padR = 8
      const padT = 6
      const padB = 22
      const plotW = width - padL - padR
      const plotH = height - padT - padB
      const totalMiles = route.distance_miles || 1

      const xFor = (miles: number) => padL + (miles / totalMiles) * plotW
      const yFor = (h: number) => padT + (h / (HOURS - 1)) * plotH

      const cps = route.checkpoints
      const grid = route.heatmap.grid
      const cellH = plotH / (HOURS - 1)

      // Cells: x = distance along the route, y = forecast hour.
      for (let h = 0; h < HOURS; h++) {
        const y = yFor(h)
        for (let i = 0; i < cps.length; i++) {
          const x0 = xFor(cps[i].distance_miles)
          const x1 =
            i === cps.length - 1
              ? padL + plotW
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
        ctx.fillText(`${h}h`, padL - 6, y)
        ctx.strokeStyle = '#e2e8f0'
        ctx.beginPath()
        ctx.moveTo(padL, y)
        ctx.lineTo(padL + plotW, y)
        ctx.stroke()
      }

      // Distance axis.
      ctx.textAlign = 'center'
      ctx.textBaseline = 'top'
      for (const f of [0, 0.25, 0.5, 0.75, 1]) {
        const x = xFor(f * totalMiles)
        ctx.fillText(`${Math.round(f * totalMiles)} mi`, x, padT + plotH + 4)
      }

      // Highlight the selected forecast hour.
      if (previewHour !== null) {
        const y = yFor(previewHour)
        ctx.strokeStyle = '#0f172a'
        ctx.lineWidth = 2
        ctx.beginPath()
        ctx.moveTo(padL, y)
        ctx.lineTo(padL + plotW, y)
        ctx.stroke()
      }
    }

    draw()
    window.addEventListener('resize', draw)
    return () => window.removeEventListener('resize', draw)
  }, [route, previewHour])

  return (
    <div className="heatmap">
      <canvas ref={canvasRef} className="heatmap-canvas" />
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
