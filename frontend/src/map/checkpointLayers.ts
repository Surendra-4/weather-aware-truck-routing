import type { RoutePlan } from '../api/types'
export function checkpointFeatures(routes: RoutePlan[]) { return routes.flatMap(route => route.checkpoints.map(checkpoint => ({ type: 'Feature', properties: { routeId: route.id, index: checkpoint.index, level: checkpoint.risk.level, mile: checkpoint.mile }, geometry: { type: 'Point', coordinates: [checkpoint.lon, checkpoint.lat] } }))) }
export const checkpointLayerIds = ['checkpoints-unselected','checkpoints-selected'] as const
