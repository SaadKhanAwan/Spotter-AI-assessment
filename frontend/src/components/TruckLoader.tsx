interface Props {
  label?: string
}

/** Animated 2D truck sprite: bobbing body, spinning wheels, moving road
 *  dashes and floating clouds. Pure SVG + CSS (no dependencies). */
export default function TruckLoader({ label }: Props) {
  return (
    <div>
      <svg
        className="truck-loader"
        viewBox="0 0 200 100"
        role="img"
        aria-label="Truck driving"
      >
        {/* sky clouds */}
        <g className="cloud" fill="#cbd5e1">
          <ellipse cx="46" cy="22" rx="16" ry="7" />
          <ellipse cx="60" cy="18" rx="12" ry="6" />
        </g>
        <g className="cloud" fill="#e2e8f0" style={{ animationDelay: '-2s' }}>
          <ellipse cx="150" cy="16" rx="14" ry="6" />
          <ellipse cx="162" cy="13" rx="10" ry="5" />
        </g>

        {/* road */}
        <line
          x1="0"
          y1="82"
          x2="200"
          y2="82"
          stroke="#94a3b8"
          strokeWidth="3"
          strokeLinecap="round"
        />
        <line
          className="road-dash"
          x1="0"
          y1="82"
          x2="200"
          y2="82"
          stroke="#fff"
          strokeWidth="2"
          strokeLinecap="round"
        />

        {/* truck group */}
        <g className="truck-body">
          {/* trailer */}
          <rect x="58" y="44" width="96" height="38" rx="4" fill="#2563eb" />
          <rect x="58" y="44" width="96" height="14" rx="4" fill="#3b82f6" />
          <text x="106" y="70" fontSize="14" fontWeight="700" fill="#fff" textAnchor="middle">
            SPOTTER
          </text>

          {/* cab */}
          <path d="M22 56 h30 a6 6 0 0 1 6 6 v20 h-36 z" fill="#1d4ed8" />
          <rect x="27" y="60" width="13" height="11" rx="2" fill="#bfdbfe" />

          {/* wheels */}
          <g className="wheel">
            <circle cx="42" cy="82" r="11" fill="#0f172a" />
            <circle cx="42" cy="82" r="5" fill="#e2e8f0" />
            <line x1="42" y1="77" x2="42" y2="87" stroke="#94a3b8" strokeWidth="2" />
            <line x1="37" y1="82" x2="47" y2="82" stroke="#94a3b8" strokeWidth="2" />
          </g>
          <g className="wheel">
            <circle cx="84" cy="82" r="11" fill="#0f172a" />
            <circle cx="84" cy="82" r="5" fill="#e2e8f0" />
            <line x1="84" y1="77" x2="84" y2="87" stroke="#94a3b8" strokeWidth="2" />
            <line x1="79" y1="82" x2="89" y2="82" stroke="#94a3b8" strokeWidth="2" />
          </g>
          <g className="wheel">
            <circle cx="132" cy="82" r="11" fill="#0f172a" />
            <circle cx="132" cy="82" r="5" fill="#e2e8f0" />
            <line x1="132" y1="77" x2="132" y2="87" stroke="#94a3b8" strokeWidth="2" />
            <line x1="127" y1="82" x2="137" y2="82" stroke="#94a3b8" strokeWidth="2" />
          </g>
        </g>
      </svg>
      {label && <div className="loader-text">{label}</div>}
    </div>
  )
}
