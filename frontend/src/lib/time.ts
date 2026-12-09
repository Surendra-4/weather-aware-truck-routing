const pad = (value: number) => String(value).padStart(2, '0')

/** Format a date for an `<input type="datetime-local">`: "2026-12-08T14:15" in local time. */
export function toLocalInputValue(date: Date): string {
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`
  )
}

/** The next quarter hour after `now`, used as the default departure. */
export function nextQuarterHour(now: Date): Date {
  const quarter = 15 * 60_000
  return new Date(Math.floor(now.getTime() / quarter) * quarter + quarter)
}

/** Read a `datetime-local` value as a local time. Returns null if it is not one. */
export function parseLocalInputValue(value: string): Date | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(value)
  if (!match) return null
  const [year, month, day, hour, minute] = match.slice(1).map(Number)
  return new Date(year, month - 1, day, hour, minute)
}

/**
 * Turn a `datetime-local` value into ISO-8601 with the browser's UTC offset
 * for that date, for example "2026-12-08T14:15:00-06:00". The offset is taken
 * from the date itself, so it is right on either side of a daylight-saving change.
 */
export function localDateTimeToIso(value: string): string {
  const local = parseLocalInputValue(value)
  if (!local) throw new Error(`Not a local date and time: ${value}`)
  const offsetMinutes = -local.getTimezoneOffset()
  const sign = offsetMinutes >= 0 ? '+' : '-'
  const absolute = Math.abs(offsetMinutes)
  return `${toLocalInputValue(local)}:00${sign}${pad(Math.floor(absolute / 60))}:${pad(absolute % 60)}`
}
