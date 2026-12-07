export type RiskLevel = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel'
export interface Place { label: string; lat: number; lon: number }
export interface TripRequest { origin: Place; destination: Place; depart_at: string; load_lb: number; interval_mi: number }
export interface Weather { wind_mph: number; gust_mph: number; effective_wind_mph: number; rain_in_hr: number; snow_in_hr: number }
export interface Risk { level: RiskLevel; score: number; wind_level: RiskLevel; rain_level: RiskLevel; snow_level: RiskLevel; load_rule: string | null }
export interface Checkpoint { index: number; mile: number; lat: number; lon: number; eta: string; weather: Weather; risk: Risk }
export interface Segment { level: RiskLevel; from_mi: number; to_mi: number; coordinates: [number, number][] }
export interface RouteSummary { miles_by_level: Record<RiskLevel, number>; average_risk: number; worst_level: RiskLevel; max_wind_mph: number; max_gust_mph: number; max_rain_in_hr: number; max_snow_in_hr: number }
export interface RoutePlan { id: string; rank: number; recommended: boolean; distance_mi: number; duration_s: number; arrive_at: string; traffic_delay_s: number; bbox: [number, number, number, number]; summary: RouteSummary; segments: Segment[]; checkpoints: Checkpoint[] }
export interface Sampling { requested_interval_mi: number; interval_mi: number; adjusted: boolean; reason: string | null }
export interface HeatmapGrid { start: string; hours: number; cell_size_m: number; points: [number, number][] }
export interface TripPlan { trip: TripRequest & { gross_weight_lb: number }; sampling: Sampling; routes: RoutePlan[]; recommendation: { route_id: string; status: 'ok'|'caution'|'no_travel'; decided_by: string; headline: string; reasons: string[] }; heatmap: HeatmapGrid; warnings: string[] }
export interface HeatmapResponse { start: string; hours: number; times: string[]; severity: number[][] }
export interface Suggestion { label: string; lat: number; lon: number }
export interface SuggestResponse { query: string; source: string; results: Suggestion[] }
export interface ApiErrorShape { error: { code: string; message: string; details?: Record<string,string>; retry_after_s?: number|null } }
export class ApiError extends Error { code: string; retryAfterS: number | null; details: Record<string,string>; constructor(code: string, message: string, retryAfterS: number|null = null, details: Record<string,string> = {}) { super(message); this.name = 'ApiError'; this.code = code; this.retryAfterS = retryAfterS; this.details = details } }
