import { useCallback, useEffect, useRef, useState } from 'react'
import './App.css'
import { health } from './api/client'
import type { Checkpoint, TripPlan } from './api/types'
import { Attribution } from './components/Attribution'
import { CheckpointTable } from './components/CheckpointTable'
import { ForecastSlider } from './components/ForecastSlider'
import { Legend } from './components/Legend'
import { Notices } from './components/Notices'
import { PlanError } from './components/PlanError'
import { RecommendationBanner } from './components/RecommendationBanner'
import { RouteList } from './components/RouteList'
import { StripGuide } from './components/StripGuide'
import { TripForm } from './components/TripForm'
import { useHeatmap } from './hooks/useHeatmap'
import { useTripPlan } from './hooks/useTripPlan'
import type { MapController } from './map/MapController'
import { MapView } from './map/MapView'

function App() {
  const { status, plan, error, retryIn, submit, retry } = useTripPlan()
  const { data: heatmap, error: heatmapError, retry: retryHeatmap } = useHeatmap(plan)
  const [controller, setController] = useState<MapController | null>(null)
  // The route the driver picked, remembered with the plan it belongs to. A new
  // plan starts on its recommended route without an effect having to reset this.
  const [choice, setChoice] = useState<{ plan: TripPlan; routeId: string } | null>(null)
  // On a narrow screen the panel is a sheet under the map that can be folded away.
  const [sheetOpen, setSheetOpen] = useState(true)
  const results = useRef<HTMLDivElement>(null)
  const mapOverlay = useRef<HTMLDivElement>(null)

  const selected = plan
    ? choice?.plan === plan
      ? choice.routeId
      : plan.recommendation.route_id
    : null
  const route = plan?.routes.find((item) => item.id === selected) ?? plan?.routes[0]

  // One request on page load wakes the API before the first plan is asked for.
  useEffect(() => {
    const wake = new AbortController()
    health(wake.signal).catch(() => undefined)
    return () => wake.abort()
  }, [])

  // The map is drawn by its controller. These effects only hand it new data.
  useEffect(() => {
    if (!controller) return
    if (!plan) {
      controller.clear()
      return
    }
    // Keep the routes clear of what floats over the map: the legend at the top
    // and everything from the slider's top edge down to the bottom.
    const overlay = mapOverlay.current
    const panel = overlay?.parentElement
    if (overlay && panel) {
      const frame = panel.getBoundingClientRect()
      const legend = panel.querySelector('.map-legend')?.getBoundingClientRect()
      controller.setInsets({
        top: legend ? legend.bottom - frame.top : 0,
        bottom: frame.bottom - overlay.getBoundingClientRect().top,
      })
    }
    controller.showPlan(plan)
  }, [controller, plan])

  useEffect(() => {
    if (!controller || !plan || !heatmap) return
    // A response for an earlier plan must not be drawn over this one.
    if (heatmap.start !== plan.heatmap.start) return
    controller.setHeatmap(plan.heatmap, heatmap.severity)
  }, [controller, plan, heatmap])

  useEffect(() => {
    if (!plan) return
    const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    results.current?.scrollIntoView?.({ block: 'start', behavior: still ? 'auto' : 'smooth' })
  }, [plan])

  /** The driver picked a route on the map. The controller has already highlighted it. */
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
      <aside
        className={`panel${sheetOpen ? '' : ' collapsed'}${plan ? '' : ' no-plan'}`}
        aria-label="Trip planner"
      >
        <button
          type="button"
          className="sheet-handle"
          aria-expanded={sheetOpen}
          aria-controls="panel-content"
          onClick={() => setSheetOpen((open) => !open)}
        >
          <span className="sheet-grip" aria-hidden="true" />
          {sheetOpen ? 'Hide trip details' : 'Show trip details'}
        </button>
        <div className="panel-content" id="panel-content">
          <header className="brand">
            <h1>Weather-Aware Truck Routing</h1>
          </header>
          <p className="lede">
            Compare truck routes by forecast weather, load weight and travel time.
          </p>
          <TripForm
            onSubmit={submit}
            busy={status === 'loading'}
            serverErrors={error?.code === 'invalid_request' ? error.details : undefined}
          />
          {status === 'loading' && (
            <p className="plan-status" role="status">
              Finding truck routes and checking the weather along them…
            </p>
          )}
          {status === 'error' && error && (
            <PlanError error={error} retryIn={retryIn} onRetry={retry} />
          )}
          {!plan && <StripGuide />}
          {plan && (
            <div className="results" ref={results}>
              <RecommendationBanner recommendation={plan.recommendation} />
              <Notices plan={plan} />
              <RouteList
                routes={plan.routes}
                selectedId={selected}
                onSelect={selectRoute}
                onOpenCheckpoint={openCheckpoint}
              />
              {route && (
                <CheckpointTable
                  routeId={route.id}
                  checkpoints={route.checkpoints}
                  onSelect={openCheckpoint}
                />
              )}
            </div>
          )}
          <Attribution />
        </div>
      </aside>
      <main className="map-panel">
        <MapView onController={setController} onRouteSelect={routePickedOnMap} />
        <Legend heatmap={Boolean(plan)} />
        {plan && (
          <div className="map-overlay-bottom" ref={mapOverlay}>
            <ForecastSlider
              key={plan.heatmap.start}
              start={plan.heatmap.start}
              disabled={!heatmap}
              error={heatmapError?.message ?? null}
              onRetry={retryHeatmap}
              onHour={(hour) => controller?.setHour(hour)}
              onHeatmapVisible={(visible) => controller?.setHeatmapVisible(visible)}
            />
          </div>
        )}
      </main>
    </div>
  )
}

export default App
