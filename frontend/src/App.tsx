import { useCallback, useEffect, useState } from 'react'
import './App.css'
import { health } from './api/client'
import type { Checkpoint, TripPlan } from './api/types'
import { CheckpointTable } from './components/CheckpointTable'
import { ForecastSlider } from './components/ForecastSlider'
import { Legend } from './components/Legend'
import { RecommendationBanner } from './components/RecommendationBanner'
import { RouteCard } from './components/RouteCard'
import { TripForm } from './components/TripForm'
import { useHeatmap } from './hooks/useHeatmap'
import { useTripPlan } from './hooks/useTripPlan'
import type { MapController } from './map/MapController'
import { MapView } from './map/MapView'

function App() {
  const { plan, error, loading, submit } = useTripPlan()
  const { data: heatmap, error: heatmapError, retry: retryHeatmap } = useHeatmap(plan)
  const [apiStatus, setApiStatus] = useState('checking')
  const [controller, setController] = useState<MapController | null>(null)
  // The route the user picked, remembered with the plan it belongs to. A new
  // plan starts on its recommended route without an effect having to reset this.
  const [choice, setChoice] = useState<{ plan: TripPlan; routeId: string } | null>(null)

  const selected = plan
    ? choice?.plan === plan
      ? choice.routeId
      : plan.recommendation.route_id
    : null
  const route = plan?.routes.find((item) => item.id === selected) ?? plan?.routes[0]

  // One request on page load wakes the API before the first plan is asked for.
  useEffect(() => {
    health()
      .then((result) => setApiStatus(result.status))
      .catch(() => setApiStatus('unavailable'))
  }, [])

  // The map is drawn by its controller. These effects only hand it new data.
  useEffect(() => {
    if (controller && plan) controller.showPlan(plan)
  }, [controller, plan])

  useEffect(() => {
    if (!controller || !plan || !heatmap) return
    // A response for an earlier plan must not be drawn over this one.
    if (heatmap.start !== plan.heatmap.start) return
    controller.setHeatmap(plan.heatmap, heatmap.severity)
  }, [controller, plan, heatmap])

  /** The user picked a route on the map. The controller has already highlighted it. */
  const routePickedOnMap = useCallback(
    (routeId: string) => {
      if (plan) setChoice({ plan, routeId })
    },
    [plan],
  )

  const selectRoute = (routeId: string) => {
    if (plan) setChoice({ plan, routeId })
    controller?.selectRoute(routeId)
  }

  const openCheckpoint = (checkpoint: Checkpoint) => {
    if (route) controller?.openCheckpoint(route.id, checkpoint.index)
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <header className="brand">
          <span className="brand-mark">TR</span>
          <span>TrailReady</span>
          <span className="api-status" aria-live="polite">
            API {apiStatus}
          </span>
        </header>
        {!plan ? (
          <TripForm onSubmit={submit} loading={loading} />
        ) : (
          <div className="results-panel">
            <div className="results-header">
              <p className="eyebrow">YOUR TRIP</p>
              <h1>
                {plan.trip.origin.label} <span>→</span> {plan.trip.destination.label}
              </h1>
              <p className="fine-print">{plan.warnings.join(' ')}</p>
            </div>
            <RecommendationBanner recommendation={plan.recommendation} />
            <div className="route-list">
              {plan.routes.map((item) => (
                <RouteCard
                  key={item.id}
                  route={item}
                  selected={item.id === selected}
                  onClick={() => selectRoute(item.id)}
                />
              ))}
            </div>
            {route && <CheckpointTable checkpoints={route.checkpoints} onSelect={openCheckpoint} />}
            <ForecastSlider
              key={plan.heatmap.start}
              start={plan.heatmap.start}
              disabled={!heatmap}
              error={heatmapError?.message ?? null}
              onRetry={retryHeatmap}
              onHour={(hour) => controller?.setHour(hour)}
              onHeatmapVisible={(visible) => controller?.setHeatmapVisible(visible)}
            />
            <button className="secondary-button" onClick={() => location.reload()}>
              Plan another trip
            </button>
          </div>
        )}
        {error && (
          <div className="api-error" role="alert">
            <strong>{error.message}</strong>
            <button onClick={() => location.reload()}>Retry</button>
          </div>
        )}
      </aside>
      <main className="map-panel">
        <MapView onController={setController} onRouteSelect={routePickedOnMap} />
        <Legend />
      </main>
    </div>
  )
}

export default App
