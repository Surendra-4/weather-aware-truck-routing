// Types that mirror the API contract in PLAN.md section 8. JSON is snake_case,
// timestamps are UTC ISO-8601 ending in "Z", and units are miles, mph, lb and
// inches per hour.

export type RiskLevel = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel'

export interface Place {
  label: string
  lat: number
  lon: number
}

/** The body of POST /api/plan. */
export interface PlanRequest {
  origin: Place
  destination: Place
  /** ISO-8601 with a UTC offset. */
  depart_at: string
  load_lb: number
  interval_mi: number
}

export interface Weather {
  wind_mph: number
  gust_mph: number
  /** The higher of wind and gust: the value the wind level is based on. */
  effective_wind_mph: number
  rain_in_hr: number
  snow_in_hr: number
}

export interface Risk {
  level: RiskLevel
  score: number
  wind_level: RiskLevel
  rain_level: RiskLevel
  snow_level: RiskLevel
  /** "L2" or "L3" when a load rule raised the wind level, otherwise null. */
  load_rule: string | null
}

export interface Checkpoint {
  index: number
  mile: number
  lat: number
  lon: number
  eta: string
  weather: Weather
  risk: Risk
}

export interface Segment {
  level: RiskLevel
  from_mi: number
  to_mi: number
  /** [longitude, latitude] pairs. */
  coordinates: [number, number][]
}

export interface RouteSummary {
  miles_by_level: Record<RiskLevel, number>
  /** Mile-weighted level score, 0 (all Low) to 4 (all No Travel). */
  average_risk: number
  worst_level: RiskLevel
  max_wind_mph: number
  max_gust_mph: number
  max_rain_in_hr: number
  max_snow_in_hr: number
}

export interface RoutePlan {
  id: string
  rank: number
  recommended: boolean
  distance_mi: number
  duration_s: number
  arrive_at: string
  traffic_delay_s: number
  /** [west, south, east, north] */
  bbox: [number, number, number, number]
  summary: RouteSummary
  segments: Segment[]
  checkpoints: Checkpoint[]
}

export interface Sampling {
  requested_interval_mi: number
  interval_mi: number
  adjusted: boolean
  /** Why the requested interval was not used, or null. */
  reason: string | null
}

export interface Recommendation {
  route_id: string
  status: 'ok' | 'caution' | 'no_travel'
  decided_by: string
  headline: string
  reasons: string[]
}

export interface HeatmapGrid {
  /** Hour 0 of the forecast: the departure time floored to the hour. */
  start: string
  hours: number
  cell_size_m: number
  /** [latitude, longitude] of each cell centre. */
  points: [number, number][]
}

export interface TripPlan {
  trip: PlanRequest & { gross_weight_lb: number }
  sampling: Sampling
  routes: RoutePlan[]
  recommendation: Recommendation
  heatmap: HeatmapGrid
  warnings: string[]
}

/** A route as the routing service found it, before its weather is known. */
export interface RoutePreview {
  id: string
  distance_mi: number
  duration_s: number
  /** [west, south, east, north] */
  bbox: [number, number, number, number]
  /** [longitude, latitude] pairs. */
  coordinates: [number, number][]
}

/** The first line of a streamed plan: news of the wait, not a result. */
export interface RoutesFound {
  routes: RoutePreview[]
  /** How many checkpoints the forecast is being read at. */
  checkpoints: number
  /** Hour 0 of the forecast, the same as the plan's `heatmap.start`. */
  forecast_start: string
}

export interface HeatmapResponse {
  start: string
  hours: number
  times: string[]
  /** severity[cell][hour], each from 0 to 1. */
  severity: number[][]
}

export interface SuggestResponse {
  query: string
  source: string
  results: Place[]
}

/** The error envelope every failed API call answers with. */
export interface ApiErrorBody {
  error: {
    code: string
    message: string
    details?: Record<string, string>
    retry_after_s?: number | null
  }
}

/** A failed API call. `message` is written by the server and shown as it is. */
export class ApiError extends Error {
  code: string
  retryAfterS: number | null
  details: Record<string, string>

  constructor(
    code: string,
    message: string,
    retryAfterS: number | null = null,
    details: Record<string, string> = {},
  ) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.retryAfterS = retryAfterS
    this.details = details
  }
}
