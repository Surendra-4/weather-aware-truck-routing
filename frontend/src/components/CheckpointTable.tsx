import type { Checkpoint } from '../api/types'
import { formatEta, formatMileNumber, timeZoneName } from '../lib/format'
import { riskColors, riskLabels } from '../lib/risk'

interface CheckpointTableProps {
  routeId: string
  checkpoints: Checkpoint[]
  /** Open this checkpoint on the map. */
  onSelect: (checkpoint: Checkpoint) => void
}

/**
 * Every checkpoint of the selected route with the raw values behind its level,
 * so any classification can be checked against the assignment's table by eye.
 */
export function CheckpointTable({ routeId, checkpoints, onSelect }: CheckpointTableProps) {
  const zone = checkpoints.length > 0 ? timeZoneName(checkpoints[0].eta) : ''
  return (
    <section className="checkpoint-wrap" aria-label={`Checkpoints on route ${routeId}`}>
      <h3>Weather checkpoints · Route {routeId}</h3>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Mile</th>
              <th scope="col">ETA{zone && ` (${zone})`}</th>
              <th scope="col">Wind / gust mph</th>
              <th scope="col">Rain in/hr</th>
              <th scope="col">Snow in/hr</th>
              <th scope="col">Level</th>
            </tr>
          </thead>
          <tbody>
            {checkpoints.map((checkpoint) => {
              const { weather, risk } = checkpoint
              return (
                <tr
                  key={checkpoint.index}
                  tabIndex={0}
                  title="Show on the map"
                  onClick={() => onSelect(checkpoint)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') {
                      event.preventDefault()
                      onSelect(checkpoint)
                    }
                  }}
                >
                  <td>{formatMileNumber(checkpoint.mile)}</td>
                  <td>{formatEta(checkpoint.eta)}</td>
                  <td>
                    {weather.wind_mph.toFixed(0)} / {weather.gust_mph.toFixed(0)}
                  </td>
                  <td>{weather.rain_in_hr.toFixed(2)}</td>
                  <td>{weather.snow_in_hr.toFixed(2)}</td>
                  <td>
                    <span className="level-cell">
                      <i className="risk-dot" style={{ background: riskColors[risk.level] }} />
                      {riskLabels[risk.level]}
                      {risk.load_rule && (
                        <abbr
                          className="load-rule"
                          title={`Raised by load rule ${risk.load_rule} for this load weight`}
                        >
                          {risk.load_rule}
                        </abbr>
                      )}
                    </span>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}
