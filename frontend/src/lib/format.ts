/** 43,500 seconds becomes "12 h 05 min". */
export function formatDuration(seconds: number): string {
  const total = Math.max(0, Math.round(seconds))
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  return `${hours} h ${String(minutes).padStart(2, '0')} min`
}

/** Miles with at most one decimal and no unit, for places where the unit is already shown. */
export function formatMileNumber(miles: number): string {
  return miles.toLocaleString('en-US', { maximumFractionDigits: 1 })
}

export function formatMiles(miles: number): string {
  return `${formatMileNumber(miles)} mi`
}

const DATE_AND_TIME: Intl.DateTimeFormatOptions = {
  month: 'short',
  day: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
}

/** Date and time in the browser's time zone, such as "Dec 9, 3:45 PM". */
export function formatEta(iso: string): string {
  return new Date(iso).toLocaleString([], DATE_AND_TIME)
}

/** Like formatEta, with the weekday and the time-zone abbreviation. */
export function formatEtaWithZone(iso: string): string {
  return new Date(iso).toLocaleString([], {
    ...DATE_AND_TIME,
    weekday: 'short',
    timeZoneName: 'short',
  })
}

/** Time of day only, such as "3:45 PM". Used for the labels beside checkpoints. */
export function formatClock(iso: string): string {
  return new Date(iso).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
}

/**
 * Label for the forecast slider, such as "+12 h · Wed, Dec 9, 8:00 AM".
 * `startIso` is hour 0 of the heatmap: the departure time floored to the hour.
 */
export function formatSliderLabel(startIso: string, hour: number): string {
  const when = new Date(new Date(startIso).getTime() + hour * 3_600_000)
  return `+${hour} h · ${when.toLocaleString([], { ...DATE_AND_TIME, weekday: 'short' })}`
}

/** The browser's time-zone abbreviation at a given time, such as "CST". */
export function timeZoneName(iso: string): string {
  const parts = new Intl.DateTimeFormat([], { timeZoneName: 'short' }).formatToParts(new Date(iso))
  return parts.find((part) => part.type === 'timeZoneName')?.value ?? ''
}
