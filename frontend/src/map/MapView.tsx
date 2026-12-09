import { useEffect, useRef, useState } from 'react'
import { MapController, type MapLibre } from './MapController'
import { isE2E } from './mapStyle'

declare global {
  interface Window {
    /** The map controller, exposed only to the browser tests (VITE_E2E=1). */
    __truckMap?: MapController
  }
}

interface MapViewProps {
  /** Receives the controller once the map code has loaded, and null when the map goes away. */
  onController: (controller: MapController | null) => void
  /** Called when the user picks a route on the map. */
  onRouteSelect: (routeId: string) => void
}

/** MapLibre and its stylesheet load on demand, so the form is usable before the map code arrives. */
async function loadMapLibre(): Promise<MapLibre> {
  const [module] = await Promise.all([
    import('maplibre-gl'),
    import('maplibre-gl/dist/maplibre-gl.css'),
  ])
  // The package is a UMD bundle: depending on the bundler it arrives as the default export.
  return (module as { default?: MapLibre }).default ?? module
}

/**
 * The map container. It creates one MapController and hands it to the page.
 * Everything drawn on the map goes through that controller, never through props.
 */
export function MapView({ onController, onRouteSelect }: MapViewProps) {
  const container = useRef<HTMLDivElement>(null)
  const callbacks = useRef({ onController, onRouteSelect })
  // True when the map could not start at all: no WebGL, or its code did not arrive.
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    callbacks.current = { onController, onRouteSelect }
  })

  useEffect(() => {
    let cancelled = false
    let controller: MapController | null = null
    void loadMapLibre()
      .then((lib) => {
        if (cancelled || !container.current) return
        controller = new MapController(container.current, lib, {
          onRouteSelect: (routeId) => callbacks.current.onRouteSelect(routeId),
        })
        if (isE2E) window.__truckMap = controller
        callbacks.current.onController(controller)
      })
      .catch((error: unknown) => {
        console.error('The map could not start:', error)
        if (!cancelled) setFailed(true)
      })
    return () => {
      cancelled = true
      if (!controller) return
      callbacks.current.onController(null)
      if (window.__truckMap === controller) delete window.__truckMap
      controller.destroy()
    }
  }, [])

  return (
    <>
      <div
        ref={container}
        className="map-view"
        role="application"
        aria-label="Route map"
        data-map-ready="false"
        data-route-count="0"
        data-selected-route=""
        data-heatmap-points="0"
        data-heatmap-hour="0"
      />
      {failed && (
        <p className="map-error" role="alert">
          The map could not be shown in this browser. The routes, their risk and every checkpoint
          are still listed in the panel.
        </p>
      )}
    </>
  )
}
