import type {
  GeoJSONSource,
  Map as MapLibreMap,
  MapMouseEvent,
  Marker,
  Popup,
  StyleSpecification,
} from 'maplibre-gl'
import type { HeatmapGrid, Place, RoutePreview, TripPlan } from '../api/types'
import {
  CHECKPOINTS_SOURCE,
  ETA_LABELS,
  PLACES_SOURCE,
  PLACE_LABEL_LAYER,
  checkpointCollection,
  checkpointLayerIds,
  checkpointLayers,
  checkpointPopup,
  etaLabelFilter,
  etaLabelLayers,
  placeCollection,
  placeLabelLayer,
} from './checkpointLayers'
import { EARTH_LAYER, EARTH_SOURCE, EARTH_WATER, earthLayer, veiledFills } from './earthLayer'
import { MAX_HOUR, interpolateFrame } from './heatmapFrames'
import {
  HEAT_LAYER,
  HEAT_SOURCE,
  type HeatCollection,
  heatmapCollection,
  heatmapLayer,
  heatmapRadius,
} from './heatmapLayer'
import { initialStyle, isE2E, rasterFallbackStyle } from './mapStyle'
import {
  BADGE_KEEPOUTS,
  PREVIEW_ROUTES,
  ROUTES_SOURCE,
  badgeCheckpoint,
  badgeKeepoutLayer,
  badgeKeepouts,
  placePin,
  previewCollection,
  previewLayerIds,
  previewLayers,
  routeBadge,
  routeCollection,
  routeLayerIds,
  routeLayers,
  selectedFilter,
  unselectedFilter,
} from './routeLayers'

export type MapLibre = typeof import('maplibre-gl')

/** What the browser tests read to check the map without looking at pixels. */
export interface MapDebugState {
  ready: boolean
  /** This app's layers that exist in the map, in draw order (bottom first). */
  layers: string[]
  selectedFilter: unknown
  unselectedFilter: unknown
  routeFeatures: number
  /** Routes drawn in ink while their weather is still being read. */
  previewFeatures: number
  /** Which of the form's places are pinned: "origin", "destination" or both. */
  placePins: string[]
  checkpointFeatures: number
  /** Features of the selected route that are actually drawn in the viewport. */
  renderedSelectedFeatures: number
  heatFeatures: number
  heatmapHour: number
  heatmapWeights: number[]
  heatmapVisible: boolean
  /** How many times the heatmap has been redrawn. At most once per animation frame. */
  heatmapUpdates: number
  /** Mean time in milliseconds of recent heatmap redraws. */
  meanApplyMs: number
  center: [number, number]
  zoom: number
}

interface MapControllerOptions {
  /** Called when the user picks a route on the map (a line, a checkpoint or a badge). */
  onRouteSelect: (routeId: string) => void
}

const DEFAULT_CENTER: [number, number] = [-98.5, 39.8]
const DEFAULT_ZOOM = 3.6
/** How close the map goes to a single place picked in the form. */
const PLACE_ZOOM = 5
/** Cell size assumed until the first heatmap grid arrives. */
const DEFAULT_CELL_SIZE_M = 24_000
/** Where the page shows a badge's letter without its figures (the same width as in App.css). */
const LETTER_ONLY_BADGES = '(max-width: 1023px)'
/** Pixels a route badge floats above its checkpoint. */
const BADGE_OFFSET: [number, number] = [0, -14]
/** The place label layer exists only when the basemap has fonts. */
const SELECTED_LAYERS = [
  'routes-selected-casing',
  'routes-selected',
  'checkpoints-selected',
  PLACE_LABEL_LAYER,
]
const UNSELECTED_LAYERS = [
  'routes-unselected-casing',
  'routes-unselected',
  'checkpoints-unselected',
]

/**
 * A font the basemap can draw text with, or null when it has no fonts.
 * Only fonts the style already uses are known to exist on its font server,
 * so the choice is made from those: an upright "Regular" face when there is one.
 */
function basemapFont(style: StyleSpecification): string[] | null {
  if (!style.glyphs) return null
  const fonts: string[][] = []
  for (const layer of style.layers) {
    if (layer.type !== 'symbol') continue
    const font = layer.layout?.['text-font']
    if (Array.isArray(font) && font.every((name) => typeof name === 'string')) {
      fonts.push(font as string[])
    }
  }
  return fonts.find((font) => font.some((name) => name.includes('Regular'))) ?? fonts[0] ?? null
}

/**
 * Owns the MapLibre map. React components call these methods; nothing on the
 * map is driven by React state, so moving the forecast slider never re-renders
 * the page.
 *
 * Every method is safe to call before the basemap has loaded: the controller
 * remembers the plan, the selection and the heatmap and draws them once it can.
 */
export class MapController {
  private readonly container: HTMLElement
  private readonly lib: MapLibre
  private readonly map: MapLibreMap
  private readonly onRouteSelect: (routeId: string) => void

  private ready = false
  private styleArrived = false
  private usedFallback = false

  private plan: TripPlan | null = null
  private selected: string | null = null
  // What the map shows before there is a plan: the form's places, then the
  // routes of the plan in the making.
  private places: { origin: Place | null; destination: Place | null } = {
    origin: null,
    destination: null,
  }
  private preview: RoutePreview[] = []

  private heat: HeatCollection = heatmapCollection([])
  private severity: number[][] = []
  private weights: number[] = []
  private cellSizeM = DEFAULT_CELL_SIZE_M
  private hour = 0
  private heatVisible = true
  private frame: number | null = null
  private applyTimes: number[] = []
  private applyCount = 0

  private insets = { top: 0, bottom: 0 }

  private popup: Popup | null = null
  private popupRoute: string | null = null
  private markers: Marker[] = []
  private badges = new Map<string, HTMLElement>()

  constructor(container: HTMLElement, lib: MapLibre, options: MapControllerOptions) {
    this.container = container
    this.lib = lib
    this.onRouteSelect = options.onRouteSelect
    this.writeAttributes()

    this.map = new lib.Map({
      container,
      style: initialStyle(),
      center: DEFAULT_CENTER,
      zoom: DEFAULT_ZOOM,
      dragRotate: false,
      pitchWithRotate: false,
    })
    this.map.touchZoomRotate.disableRotation()
    this.map.addControl(new lib.NavigationControl({ showCompass: false }), 'top-left')

    this.map.on('styledata', () => {
      this.styleArrived = true
    })
    this.map.on('error', (event) => this.handleMapError(event.error))
    this.map.on('style.load', () => this.handleStyleLoad())
    this.map.on('click', (event) => this.handleClick(event))
    for (const layer of ['routes-hit', ...checkpointLayerIds]) {
      this.map.on('mouseenter', layer, () => {
        this.map.getCanvas().style.cursor = 'pointer'
      })
      this.map.on('mouseleave', layer, () => {
        this.map.getCanvas().style.cursor = ''
      })
    }
  }

  /** Draw a plan's routes and checkpoints, select the recommended route and fit the camera. */
  showPlan(plan: TripPlan): void {
    this.replacePlan(plan)
  }

  /**
   * Pin the places picked in the trip form and bring them into view. The pins
   * show while there is no plan on the map; a plan has pins of its own.
   */
  showPlaces(origin: Place | null, destination: Place | null): void {
    this.places = { origin, destination }
    if (this.plan || !this.ready) return
    this.drawMarkers()
    if (!this.preview.length) this.fitToPlaces()
  }

  /**
   * Draw the routes of a plan in the making, in ink, and fit the camera to
   * them. The plan that follows covers the same ground, so the camera stays put.
   */
  showPreview(routes: RoutePreview[]): void {
    if (this.plan) this.replacePlan(null, routes)
    else {
      this.preview = routes
      if (this.ready) this.drawPreview(true)
    }
  }

  /**
   * Say how many pixels at the top and bottom of the map are covered by
   * controls that float over it. The camera keeps the routes out of them.
   */
  setInsets(insets: { top: number; bottom: number }): void {
    this.insets = insets
  }

  /** Highlight one route. Only layer filters change; no geometry is sent again. */
  selectRoute(routeId: string): void {
    if (!this.plan?.routes.some((route) => route.id === routeId)) return
    this.selected = routeId
    if (this.popupRoute !== null && this.popupRoute !== routeId) this.closePopup()
    this.applySelection()
  }

  /** Open the popup for one checkpoint, moving the map if it is out of view. */
  openCheckpoint(routeId: string, index: number): void {
    const checkpoint = this.plan?.routes.find((route) => route.id === routeId)?.checkpoints[index]
    if (!checkpoint || !this.ready) return
    if (routeId !== this.selected) this.pick(routeId)
    this.closePopup()

    const position: [number, number] = [checkpoint.lon, checkpoint.lat]
    const popup = new this.lib.Popup({ offset: 12, maxWidth: '280px' })
      .setLngLat(position)
      .setDOMContent(checkpointPopup(routeId, checkpoint))
      .addTo(this.map)
    popup.on('close', () => {
      if (this.popup !== popup) return
      this.popup = null
      this.popupRoute = null
      delete this.container.dataset.popupCheckpoint
    })
    this.popup = popup
    this.popupRoute = routeId
    this.container.dataset.popupCheckpoint = `${routeId}:${index}`

    if (!this.map.getBounds().contains(position)) {
      this.map.easeTo({ center: position, duration: this.animationMs(500) })
    }
  }

  /**
   * Give the map a heatmap: the plan's grid and the severity of every cell for
   * hours 0 to 48. Ignored if the two do not describe the same cells.
   */
  setHeatmap(grid: HeatmapGrid, severity: number[][]): void {
    if (severity.length !== grid.points.length) return
    this.severity = severity
    this.cellSizeM = grid.cell_size_m
    this.heat = heatmapCollection(grid.points)
    this.weights = []
    this.container.dataset.heatmapPoints = String(grid.points.length)
    if (this.ready) {
      this.map.setPaintProperty(HEAT_LAYER, 'heatmap-radius', heatmapRadius(this.cellSizeM))
      this.applyHour()
    }
  }

  /**
   * Show the forecast for an hour from 0 to 48, which may be fractional.
   * However often this is called, the map is updated at most once per frame.
   */
  setHour(hour: number): void {
    this.hour = Math.max(0, Math.min(MAX_HOUR, hour))
    this.container.dataset.heatmapHour = String(Math.floor(this.hour))
    if (this.frame !== null) return
    this.frame = requestAnimationFrame(() => {
      this.frame = null
      this.applyHour()
    })
  }

  setHeatmapVisible(visible: boolean): void {
    this.heatVisible = visible
    if (this.ready) {
      this.map.setLayoutProperty(HEAT_LAYER, 'visibility', visible ? 'visible' : 'none')
    }
  }

  /** Remove the plan, the preview and the heatmap from the map. The form's places stay pinned. */
  clear(): void {
    if (this.plan || this.preview.length) this.replacePlan(null)
  }

  /** Free the WebGL context and every listener. */
  destroy(): void {
    if (this.frame !== null) cancelAnimationFrame(this.frame)
    this.frame = null
    this.closePopup()
    this.removeMarkers()
    this.ready = false
    this.container.dataset.mapReady = 'false'
    this.map.remove()
  }

  debugState(): MapDebugState {
    const ours = new Set<string>([
      HEAT_LAYER,
      ...previewLayerIds,
      ...routeLayerIds,
      ...checkpointLayerIds,
      ...ETA_LABELS.map((labels) => labels.id),
    ])
    const layers = this.ready
      ? this.map
          .getStyle()
          .layers.map((layer) => layer.id)
          .filter((id) => ours.has(id))
      : []
    const center = this.map.getCenter()
    const mean = this.applyTimes.length
      ? this.applyTimes.reduce((sum, ms) => sum + ms, 0) / this.applyTimes.length
      : 0
    return {
      ready: this.ready,
      layers,
      selectedFilter: this.ready ? this.map.getFilter('routes-selected') : null,
      unselectedFilter: this.ready ? this.map.getFilter('routes-unselected') : null,
      routeFeatures: this.sourceFeatureCount(ROUTES_SOURCE),
      previewFeatures: this.sourceFeatureCount(PREVIEW_ROUTES),
      placePins: this.plan
        ? []
        : (['origin', 'destination'] as const).filter((kind) => this.places[kind]),
      checkpointFeatures: this.sourceFeatureCount(CHECKPOINTS_SOURCE),
      renderedSelectedFeatures: this.ready
        ? this.map.queryRenderedFeatures({ layers: ['routes-selected'] }).length
        : 0,
      heatFeatures: this.sourceFeatureCount(HEAT_SOURCE),
      heatmapHour: this.hour,
      heatmapWeights: this.heat.features.map((feature) => feature.properties.w),
      heatmapVisible: this.ready
        ? this.map.getLayoutProperty(HEAT_LAYER, 'visibility') !== 'none'
        : this.heatVisible,
      heatmapUpdates: this.applyCount,
      meanApplyMs: mean,
      center: [center.lng, center.lat],
      zoom: this.map.getZoom(),
    }
  }

  /**
   * Where a coordinate is on screen, in pixels from the map container's top-left
   * corner. The browser tests use it to click a real route or checkpoint.
   */
  debugProject(lon: number, lat: number): [number, number] {
    const point = this.map.project([lon, lat])
    return [point.x, point.y]
  }

  // ---- internals ----

  /** Swap the plan on the map for another one, or for none (with the routes of the next, if known). */
  private replacePlan(plan: TripPlan | null, preview: RoutePreview[] = []): void {
    this.plan = plan
    this.preview = preview
    this.selected =
      plan?.routes.find((route) => route.recommended)?.id ?? plan?.routes[0]?.id ?? null
    this.closePopup()
    // The heatmap on screen belongs to the previous plan. Clear it until the new
    // one arrives. The forecast slider starts again with every plan, at hour 0
    // with the heatmap shown, and so does the map.
    this.severity = []
    this.heat = heatmapCollection([])
    this.hour = 0
    this.heatVisible = true
    this.writeAttributes()
    if (this.ready) {
      this.map.setLayoutProperty(HEAT_LAYER, 'visibility', 'visible')
      this.source(HEAT_SOURCE)?.setData(this.heat)
      this.drawPlan(plan !== null)
      this.drawPreview(preview.length > 0)
      // With nothing else to show, the camera goes back to the form's places.
      if (!plan && !preview.length) this.fitToPlaces()
    }
  }

  private source(id: string): GeoJSONSource | undefined {
    return this.map.getSource(id) as GeoJSONSource | undefined
  }

  /** Number of features currently held by one of this app's GeoJSON sources. */
  private sourceFeatureCount(id: string): number {
    if (!this.ready) return 0
    const data = this.source(id)?.serialize().data
    if (data && typeof data === 'object' && 'features' in data) return data.features.length
    return 0
  }

  private animationMs(ms: number): number {
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    return isE2E || reduced ? 0 : ms
  }

  private writeAttributes(): void {
    const data = this.container.dataset
    data.mapReady = String(this.ready)
    data.routeCount = String(this.plan?.routes.length ?? 0)
    data.selectedRoute = this.selected ?? ''
    data.heatmapPoints = String(this.heat.features.length)
    data.heatmapHour = String(Math.floor(this.hour))
  }

  /**
   * The map failed at something. If it is the vector basemap, before any style
   * arrived, fall back to raster tiles once.
   */
  private handleMapError(error: Error): void {
    // Listening for errors takes MapLibre's own console report away, so it is made here.
    console.error('The map reported an error:', error?.message ?? error)
    if (this.styleArrived || this.usedFallback || isE2E) return
    this.usedFallback = true
    this.map.setStyle(rasterFallbackStyle)
  }

  /** A style finished loading (the first one, or the fallback): add our layers and redraw. */
  private handleStyleLoad(): void {
    this.foldAttributionOnSmallMap()
    this.installLayers()
    this.ready = true
    this.container.dataset.mapReady = 'true'
    this.drawPlan(true)
    this.drawPreview(true)
    if (!this.plan && !this.preview.length) this.fitToPlaces()
    if (this.severity.length) this.applyHour()
  }

  /**
   * On a small map the basemap credit starts folded behind its "i" button, as
   * MapLibre folds it after the first touch anyway, so it does not sit under
   * the forecast slider. It stays one tap away.
   */
  private foldAttributionOnSmallMap(): void {
    if (this.container.clientWidth >= 640) return
    const credit = this.container.querySelector('.maplibregl-ctrl-attrib')
    credit?.classList.remove('maplibregl-compact-show')
    credit?.removeAttribute('open')
  }

  /**
   * Add this app's sources and layers to the basemap. Bottom to top: the land
   * (under everything the basemap draws), the heatmap (under the basemap's place
   * names), routes found but not yet coloured, route lines, checkpoints, and
   * the text: ETAs, the two place labels and the badges' keep-outs.
   */
  private installLayers(): void {
    const map = this.map
    if (map.getSource(ROUTES_SOURCE)) return
    const style = map.getStyle()
    const firstSymbolLayer = style.layers.find((layer) => layer.type === 'symbol')?.id
    const font = basemapFont(style)
    this.showEarth(style)

    map.addSource(HEAT_SOURCE, { type: 'geojson', data: this.heat })
    map.addSource(ROUTES_SOURCE, { type: 'geojson', data: routeCollection([]) })
    map.addSource(PREVIEW_ROUTES, { type: 'geojson', data: previewCollection([]) })
    map.addSource(CHECKPOINTS_SOURCE, { type: 'geojson', data: checkpointCollection([]) })
    map.addSource(PLACES_SOURCE, { type: 'geojson', data: placeCollection(null) })
    map.addSource(BADGE_KEEPOUTS, { type: 'geojson', data: badgeKeepouts([], false) })

    for (const layer of previewLayers) map.addLayer(layer)
    for (const layer of routeLayers(this.selected)) map.addLayer(layer)
    for (const layer of checkpointLayers(this.selected)) map.addLayer(layer)
    if (font) {
      for (const layer of etaLabelLayers(this.selected, font)) map.addLayer(layer)
      map.addLayer(placeLabelLayer(this.selected, font))
      map.addLayer(badgeKeepoutLayer(font))
    }
    map.addLayer(heatmapLayer(this.cellSizeM), firstSymbolLayer ?? previewLayerIds[0])
    map.setLayoutProperty(HEAT_LAYER, 'visibility', this.heatVisible ? 'visible' : 'none')
  }

  /**
   * Draw the land in its natural colours under the base map, softly. Only the
   * vector base map brings that picture; the fallback and the test style do not.
   */
  private showEarth(style: StyleSpecification): void {
    const map = this.map
    if (!map.getSource(EARTH_SOURCE) || map.getLayer(EARTH_LAYER)) return
    const aboveBackground = style.layers.find((layer) => layer.type !== 'background')?.id
    map.addLayer(earthLayer, aboveBackground)
    if (map.getLayer('water')) map.setPaintProperty('water', 'fill-color', EARTH_WATER)
    for (const [layer, kept] of Object.entries(veiledFills)) {
      if (map.getLayer(layer)) map.setPaintProperty(layer, 'fill-opacity', kept)
    }
    this.container.dataset.earth = 'true'
  }

  private drawPlan(fit: boolean): void {
    const routes = this.plan?.routes ?? []
    this.source(ROUTES_SOURCE)?.setData(routeCollection(routes))
    this.source(CHECKPOINTS_SOURCE)?.setData(checkpointCollection(routes))
    this.source(PLACES_SOURCE)?.setData(placeCollection(this.plan))
    const letterOnly = window.matchMedia?.(LETTER_ONLY_BADGES).matches ?? false
    this.source(BADGE_KEEPOUTS)?.setData(badgeKeepouts(routes, letterOnly))
    this.drawMarkers()
    this.applySelection()
    if (fit && routes.length) this.fitTo(routes.map((route) => route.bbox))
  }

  private drawPreview(fit: boolean): void {
    this.source(PREVIEW_ROUTES)?.setData(previewCollection(this.preview))
    if (fit && this.preview.length) this.fitTo(this.preview.map((route) => route.bbox))
  }

  private applySelection(): void {
    this.container.dataset.selectedRoute = this.selected ?? ''
    for (const [routeId, badge] of this.badges) {
      badge.classList.toggle('selected', routeId === this.selected)
    }
    if (!this.ready) return
    for (const id of SELECTED_LAYERS) {
      if (this.map.getLayer(id)) this.map.setFilter(id, selectedFilter(this.selected))
    }
    for (const { id, upright } of ETA_LABELS) {
      if (this.map.getLayer(id)) this.map.setFilter(id, etaLabelFilter(this.selected, upright))
    }
    for (const id of UNSELECTED_LAYERS) this.map.setFilter(id, unselectedFilter(this.selected))
  }

  /** The user chose a route on the map: select it and tell the page. */
  private pick(routeId: string): void {
    this.selectRoute(routeId)
    this.onRouteSelect(routeId)
  }

  private removeMarkers(): void {
    for (const marker of this.markers) marker.remove()
    this.markers = []
    this.badges.clear()
  }

  /**
   * Origin and destination pins, and one badge per route. Without a plan, the
   * pins stand on the places picked in the form.
   */
  private drawMarkers(): void {
    this.removeMarkers()
    const plan = this.plan
    const routes = plan?.routes ?? []

    const place = (
      element: HTMLElement,
      lon: number,
      lat: number,
      anchor: 'center' | 'bottom',
      offset: [number, number] = [0, 0],
    ) => {
      const marker = new this.lib.Marker({ element, anchor, offset })
        .setLngLat([lon, lat])
        .addTo(this.map)
      this.markers.push(marker)
    }
    if (!plan || !routes.length) {
      for (const kind of ['origin', 'destination'] as const) {
        const at = this.places[kind]
        if (at) place(placePin(kind, at.label), at.lon, at.lat, 'center')
      }
      return
    }
    // Pins sit where the first route actually starts and ends, which is on the road.
    const first = routes[0].checkpoints[0]
    const last = routes[0].checkpoints[routes[0].checkpoints.length - 1]
    place(placePin('origin', plan.trip.origin.label), first.lon, first.lat, 'center')
    place(placePin('destination', plan.trip.destination.label), last.lon, last.lat, 'center')

    for (const route of routes) {
      const at = badgeCheckpoint(route)
      const badge = routeBadge(route, (routeId) => this.pick(routeId))
      this.badges.set(route.id, badge)
      // Lifted clear of the checkpoint it points at, so that checkpoint can still be clicked.
      place(badge, at.lon, at.lat, 'bottom', BADGE_OFFSET)
    }
  }

  /** Bring the form's places into view: both of them, or the one picked so far. */
  private fitToPlaces(): void {
    const { origin, destination } = this.places
    if (origin && destination) {
      const lons = [origin.lon, destination.lon]
      const lats = [origin.lat, destination.lat]
      this.fitTo([[Math.min(...lons), Math.min(...lats), Math.max(...lons), Math.max(...lats)]])
      return
    }
    const only = origin ?? destination
    if (!only) return
    this.map.resize()
    this.map.easeTo({
      center: [only.lon, only.lat],
      zoom: PLACE_ZOOM,
      duration: this.animationMs(700),
    })
  }

  /** Fit the camera to boxes given as [west, south, east, north]. */
  private fitTo(boxes: [number, number, number, number][]): void {
    const bounds = new this.lib.LngLatBounds()
    for (const [west, south, east, north] of boxes) {
      bounds.extend([west, south])
      bounds.extend([east, north])
    }
    // On a phone the sheet under the map changes height when routes arrive.
    // The map learns its new size here, before the routes are fitted to it.
    this.map.resize()
    const { clientWidth, clientHeight } = this.container
    // Less padding on a small map, so the routes are not squeezed into its middle.
    const edge = Math.max(16, Math.min(64, Math.floor(Math.min(clientWidth, clientHeight) / 10)))
    // Covered strips are only kept clear when the map is tall enough to spare them.
    const roomy = clientHeight - this.insets.top - this.insets.bottom > 3 * edge
    const padding = {
      top: edge + (roomy ? this.insets.top : 0),
      bottom: edge + (roomy ? this.insets.bottom : 0),
      left: edge,
      right: edge,
    }
    this.map.fitBounds(bounds, { padding, maxZoom: 12, duration: this.animationMs(700) })
  }

  /** Write the current hour's severity into the heat features and hand them to the map. */
  private applyHour(): void {
    if (!this.ready) return
    const started = performance.now()
    interpolateFrame(this.severity, this.hour, this.weights)
    const features = this.heat.features
    for (let i = 0; i < features.length; i += 1) {
      features[i].properties.w = this.weights[i] ?? 0
    }
    this.source(HEAT_SOURCE)?.setData(this.heat)
    this.applyCount += 1
    this.applyTimes.push(performance.now() - started)
    if (this.applyTimes.length > 400) this.applyTimes.shift()
  }

  private closePopup(): void {
    const popup = this.popup
    this.popup = null
    this.popupRoute = null
    delete this.container.dataset.popupCheckpoint
    popup?.remove()
  }

  private handleClick(event: MapMouseEvent): void {
    if (!this.ready || !this.plan) return
    const target = event.originalEvent.target
    if (target instanceof Element && target.closest('.maplibregl-marker, .maplibregl-popup')) return

    // A checkpoint under the pointer wins over the line it sits on.
    const { x, y } = event.point
    const reach = 6
    const checkpoints = this.map.queryRenderedFeatures(
      [
        [x - reach, y - reach],
        [x + reach, y + reach],
      ],
      { layers: [...checkpointLayerIds] },
    )
    if (checkpoints.length) {
      const hit =
        checkpoints.find((feature) => feature.properties.route_id === this.selected) ??
        checkpoints[0]
      this.openCheckpoint(String(hit.properties.route_id), Number(hit.properties.index))
      return
    }

    const lines = this.map.queryRenderedFeatures(event.point, { layers: ['routes-hit'] })
    const routeIds = [...new Set(lines.map((feature) => String(feature.properties.route_id)))]
    // Where routes overlap, a click moves to one that is not selected yet.
    const next = routeIds.find((routeId) => routeId !== this.selected)
    if (next) this.pick(next)
  }
}
