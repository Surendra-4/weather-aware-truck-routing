import { useEffect, useRef, useState } from 'react'
import './App.css'
import { health } from './api/client'
import type { Checkpoint } from './api/types'
import { TripForm } from './components/TripForm'
import { RouteCard } from './components/RouteCard'
import { CheckpointTable } from './components/CheckpointTable'
import { RecommendationBanner } from './components/RecommendationBanner'
import { ForecastSlider } from './components/ForecastSlider'
import { MapView } from './map/MapView'
import type { MapController } from './map/MapController'
import { useTripPlan } from './hooks/useTripPlan'
import { useHeatmap } from './hooks/useHeatmap'

function App() {
  const { plan, error, loading, submit } = useTripPlan()
  const [apiStatus, setApiStatus] = useState('checking')
  const [selected, setSelected] = useState<string | null>(null)
  const [selectedCheckpoint, setSelectedCheckpoint] = useState<Checkpoint | null>(null)
  const [hour, setHour] = useState(0)
  const controller = useRef<MapController | null>(null)
  const { data: heatmap, error: heatmapError, retry: retryHeatmap } = useHeatmap(plan)
  useEffect(() => { health().then((result) => setApiStatus(result.status)).catch(() => setApiStatus('unavailable')) }, [])
  useEffect(() => { if (plan) setSelected(plan.recommendation.route_id) }, [plan])
  useEffect(() => { if (heatmap) controller.current?.setHeatmap(heatmap) }, [heatmap])
  const route = plan?.routes.find((item) => item.id === selected) || plan?.routes[0]
  const selectRoute = (id: string) => { setSelected(id); controller.current?.selectRoute(id) }
  const selectCheckpoint = (checkpoint: Checkpoint) => { setSelectedCheckpoint(checkpoint); controller.current?.openCheckpoint(selected || '', checkpoint.index) }
  return <div className="app-shell">
    <aside className="sidebar">
      <header className="brand"><span className="brand-mark">TR</span><span>TrailReady</span><span className="api-status" aria-live="polite">API {apiStatus}</span></header>
      {!plan ? <TripForm onSubmit={submit} loading={loading} /> : <div className="results-panel">
        <div className="results-header"><p className="eyebrow">YOUR TRIP</p><h1>{plan.trip.origin.label} <span>→</span> {plan.trip.destination.label}</h1><p className="fine-print">{plan.warnings.join(' ')}</p></div>
        <RecommendationBanner recommendation={plan.recommendation} />
        <div className="route-list">{plan.routes.map((item) => <RouteCard key={item.id} route={item} selected={item.id === selected} onClick={() => selectRoute(item.id)} />)}</div>
        {route && <CheckpointTable checkpoints={route.checkpoints} onSelect={selectCheckpoint} />}
        <ForecastSlider hour={hour} disabled={!heatmap && !heatmapError} error={heatmapError?.message || null} onRetry={retryHeatmap} onChange={(value) => { setHour(value); controller.current?.setHour(value) }} />
        <button className="secondary-button" onClick={() => location.reload()}>Plan another trip</button>
      </div>}
      {error && <div className="api-error" role="alert"><strong>{error.message}</strong><button onClick={() => location.reload()}>Retry</button></div>}
    </aside>
    <main className="map-panel"><MapView plan={plan} onReady={(mapController) => { controller.current = mapController }} /><div className="map-legend"><span><i className="legend-dot low" />Low</span><span><i className="legend-dot moderate" />Moderate</span><span><i className="legend-dot high" />High</span><span><i className="legend-dot severe" />Severe</span></div>{selectedCheckpoint && <div className="checkpoint-popover"><button onClick={() => setSelectedCheckpoint(null)} aria-label="Close">×</button><strong>Mile {selectedCheckpoint.mile.toFixed(1)}</strong><span>{selectedCheckpoint.weather.effective_wind_mph.toFixed(1)} mph · {selectedCheckpoint.risk.level.replace('_', ' ')}</span></div>}</main>
  </div>
}
export default App
