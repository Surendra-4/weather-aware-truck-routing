export const heatmapLayerId = 'heatmap'
export function heatmapFeatures(points: [number,number][], weights: number[]) { return points.map(([lat,lon], index) => ({ type:'Feature', properties:{weight:weights[index] ?? 0}, geometry:{type:'Point',coordinates:[lon,lat]} })) }
