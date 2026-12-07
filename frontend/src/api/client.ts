import { ApiError, type HeatmapResponse, type Place, type SuggestResponse, type TripPlan } from './types'

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  try {
    const response = await fetch(url, { ...init, headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) } })
    const body = await response.json().catch(() => ({}))
    if (!response.ok) {
      const error = body?.error
      throw new ApiError(error?.code || `http_${response.status}`, error?.message || 'The request could not be completed.', error?.retry_after_s ?? null, error?.details || {})
    }
    return body as T
  } catch (error) {
    if (error instanceof ApiError) throw error
    throw new ApiError('network_error', 'Could not reach the server. Please check your connection and try again.')
  }
}

export function planTrip(input: { origin: Place; destination: Place; depart_at: string; load_lb: number; interval_mi: number }, signal?: AbortSignal) {
  return request<TripPlan>('/api/plan', { method: 'POST', body: JSON.stringify(input), signal })
}
export function fetchSuggestions(query: string, signal?: AbortSignal) { return request<SuggestResponse>(`/api/geocode/suggest?q=${encodeURIComponent(query)}`, { signal }) }
export function fetchHeatmap(input: { start: string; hours: number; load_lb: number; points: [number, number][] }, signal?: AbortSignal) { return request<HeatmapResponse>('/api/heatmap', { method: 'POST', body: JSON.stringify(input), signal }) }
export function health(signal?: AbortSignal) { return request<{status:string;time:string}>('/api/health', { signal }) }
