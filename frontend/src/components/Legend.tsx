import { riskColors, riskLabels, riskLevels } from '../lib/risk'
import { heatRampCss } from '../map/colors'

/** Key for the map: the five level colours, each with its name, and the heatmap ramp. */
export function Legend() {
  return (
    <aside className="map-legend" aria-label="Map legend">
      <ul className="legend-levels">
        {riskLevels.map((level) => (
          <li key={level}>
            <i className="legend-dot" style={{ background: riskColors[level] }} />
            {riskLabels[level]}
          </li>
        ))}
      </ul>
      <div className="legend-heat">
        <span>Forecast heatmap</span>
        <i className="legend-ramp" style={{ background: heatRampCss }} />
        <span className="legend-ramp-ends">
          <span>Calm</span>
          <span>No Travel</span>
        </span>
      </div>
    </aside>
  )
}
