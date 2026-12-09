/** The last hour of the forecast: the heatmap runs from hour 0, the departure, to this. */
export const MAX_HOUR = 48

/**
 * Severity of every grid cell at a fractional hour.
 *
 * `severity[i][k]` is cell `i` at whole hour `k`. A fractional hour blends the
 * two neighbouring hours linearly, and hours outside the data clamp to its ends.
 * Pass `out` to reuse an array between animation frames.
 */
export function interpolateFrame(severity: number[][], hour: number, out: number[] = []): number[] {
  out.length = severity.length
  if (severity.length === 0) return out
  const last = severity[0].length - 1
  const clamped = Math.max(0, Math.min(last, hour))
  const lower = Math.floor(clamped)
  const upper = Math.min(last, lower + 1)
  const share = clamped - lower
  for (let i = 0; i < severity.length; i += 1) {
    const row = severity[i]
    out[i] = row[lower] + (row[upper] - row[lower]) * share
  }
  return out
}
