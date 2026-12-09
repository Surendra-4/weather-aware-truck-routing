import { describe, expect, it } from 'vitest'
import {
  formatDuration,
  formatMileNumber,
  formatMiles,
  formatSliderLabel,
  timeZoneName,
} from './format'
import {
  localDateTimeToIso,
  nextQuarterHour,
  parseLocalInputValue,
  toLocalInputValue,
} from './time'

describe('formatting', () => {
  it('writes durations as hours and two-digit minutes', () => {
    expect(formatDuration(43_500)).toBe('12 h 05 min')
    expect(formatDuration(0)).toBe('0 h 00 min')
    expect(formatDuration(3_599)).toBe('0 h 59 min')
  })

  it('writes miles with a thousands separator and at most one decimal', () => {
    expect(formatMiles(1003.4)).toBe('1,003.4 mi')
    expect(formatMiles(25)).toBe('25 mi')
    expect(formatMileNumber(837.5)).toBe('837.5')
  })

  it('labels the slider with the hours after departure and the time it stands for', () => {
    const label = formatSliderLabel('2026-12-08T20:00:00Z', 12)
    expect(label.startsWith('+12 h · ')).toBe(true)
    // Twelve hours after 20:00 UTC, in whatever zone the test runs.
    const expected = new Date('2026-12-09T08:00:00Z').toLocaleString([], {
      weekday: 'short',
      month: 'short',
      day: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
    })
    expect(label).toBe(`+12 h · ${expected}`)
  })

  it('names the time zone of a time', () => {
    expect(timeZoneName('2026-12-08T20:00:00Z')).not.toBe('')
  })
})

describe('local date and time', () => {
  it('round-trips a datetime-local value', () => {
    const date = parseLocalInputValue('2026-12-08T14:15')
    expect(date).not.toBeNull()
    expect(toLocalInputValue(date!)).toBe('2026-12-08T14:15')
    expect(parseLocalInputValue('tomorrow')).toBeNull()
  })

  it('adds the UTC offset of that date, so the instant is the local time entered', () => {
    const iso = localDateTimeToIso('2026-12-08T14:15')
    expect(iso).toMatch(/^2026-12-08T14:15:00[+-]\d{2}:\d{2}$/)
    expect(new Date(iso).getTime()).toBe(new Date(2026, 11, 8, 14, 15).getTime())
  })

  it('takes the offset from the date itself, across a daylight-saving change', () => {
    for (const value of ['2026-01-15T09:00', '2026-07-15T09:00']) {
      const [year, month, day] = value.slice(0, 10).split('-').map(Number)
      expect(new Date(localDateTimeToIso(value)).getTime()).toBe(
        new Date(year, month - 1, day, 9, 0).getTime(),
      )
    }
  })

  it('finds the next quarter hour', () => {
    expect(toLocalInputValue(nextQuarterHour(new Date(2026, 11, 8, 14, 1)))).toBe(
      '2026-12-08T14:15',
    )
    expect(toLocalInputValue(nextQuarterHour(new Date(2026, 11, 8, 14, 15)))).toBe(
      '2026-12-08T14:30',
    )
    expect(toLocalInputValue(nextQuarterHour(new Date(2026, 11, 8, 23, 50)))).toBe(
      '2026-12-09T00:00',
    )
  })
})
