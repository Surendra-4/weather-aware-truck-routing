import type { TripPlan } from '../api/types'

/** Said with every plan, because every ETA and forecast hour depends on it. */
export const CONTINUOUS_DRIVING_NOTICE = 'ETAs assume continuous driving with no rest breaks.'

/** What the driver should know about how this plan was made. */
export function Notices({ plan }: { plan: TripPlan }) {
  const notices = [...plan.warnings]
  if (plan.sampling.reason) notices.unshift(plan.sampling.reason)
  return (
    <ul className="notices" aria-label="Notices">
      {notices.map((notice) => (
        <li key={notice} className="notice-warning">
          {notice}
        </li>
      ))}
      <li>{CONTINUOUS_DRIVING_NOTICE}</li>
    </ul>
  )
}
