import { riskColors, riskLabels, riskLevels } from '../lib/risk'

/** Shown while there are no routes on screen: how a route strip is read, with the five level names. */
export function StripGuide() {
  return (
    <section className="strip-guide" aria-label="How to read a route">
      <p>
        Each route is drawn as a strip on one mile scale. The colour of a stretch is the weather
        risk the truck will meet there, at the hour it arrives.
      </p>
      <ol>
        {riskLevels.map((level) => (
          <li key={level}>
            <i style={{ background: riskColors[level] }} />
            {riskLabels[level]}
          </li>
        ))}
      </ol>
    </section>
  )
}
