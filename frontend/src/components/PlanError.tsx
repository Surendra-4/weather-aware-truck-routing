import type { ApiError } from '../api/types'

interface PlanErrorProps {
  error: ApiError
  /** Seconds until the page tries again by itself, or null. */
  retryIn: number | null
  onRetry: () => void
}

/** Why a plan could not be made, in the server's words, and how to try again. */
export function PlanError({ error, retryIn, onRetry }: PlanErrorProps) {
  return (
    <div className="api-error" role="alert">
      <strong>{error.message}</strong>
      {retryIn !== null ? (
        <span className="api-error-countdown">Trying again in {retryIn} s…</span>
      ) : (
        // A field problem is fixed in the form, so there is nothing to retry as it is.
        error.code !== 'invalid_request' &&
        error.code !== 'same_location' && (
          <button type="button" className="secondary-button" onClick={onRetry}>
            Retry
          </button>
        )
      )}
    </div>
  )
}
