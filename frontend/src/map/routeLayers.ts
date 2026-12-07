import type { RoutePlan } from '../api/types'
export function routeFeatures(routes: RoutePlan[]) { return routes.flatMap(route => route.segments.map((segment, index) => ({ type: 'Feature', properties: { routeId: route.id, level: segment.level, index }, geometry: { type: 'LineString', coordinates: segment.coordinates } }))) }
export const routeLayerIds = ['routes-hit','routes-unselected','routes-selected-casing','routes-selected'] as const
