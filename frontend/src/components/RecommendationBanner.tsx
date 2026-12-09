import type { Recommendation } from '../api/types'

/**
 * The recommended route and the criteria that decided it. The words come from
 * the server; the status class sets how heavily the block is drawn.
 */
export function RecommendationBanner({ recommendation }: { recommendation: Recommendation }) {
  return (
    <section className={`recommendation ${recommendation.status}`} aria-label="Recommendation">
      {/* The headline names the route, so the large letter is for the eye only. */}
      <span className="recommendation-route" aria-hidden="true">
        {recommendation.route_id}
      </span>
      <div>
        <h2>{recommendation.headline}</h2>
        <ul>
          {recommendation.reasons.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      </div>
    </section>
  )
}
