import type { Recommendation } from '../api/types'

/** The recommended route and the criteria that decided it. The text comes from the server. */
export function RecommendationBanner({ recommendation }: { recommendation: Recommendation }) {
  return (
    <section className={`recommendation ${recommendation.status}`} aria-label="Recommendation">
      <p className="eyebrow">Route recommendation</p>
      <h2>{recommendation.headline}</h2>
      <ul>
        {recommendation.reasons.map((reason) => (
          <li key={reason}>{reason}</li>
        ))}
      </ul>
    </section>
  )
}
