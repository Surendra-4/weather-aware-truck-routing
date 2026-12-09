import { useEffect, useRef, useState, type CSSProperties } from 'react'
import { formatSliderLabel } from '../lib/format'
import { MAX_HOUR } from '../map/heatmapFrames'

/** Labels under the slider, spaced evenly from hour 0 to hour 48. */
const SCALE_LABELS = ['Departure', '+12 h', '+24 h', '+36 h', '+48 h']
/** Playback advances 0.1 hour every 50 ms, so 48 hours take 24 seconds. */
const PLAY_STEP_HOURS = 0.1
const PLAY_TICK_MS = 50

interface ForecastSliderProps {
  /** Hour 0 of the forecast: the departure time floored to the hour (ISO-8601). */
  start: string
  /** Called with the hour to show, which is fractional during playback. Goes straight to the map. */
  onHour: (hour: number) => void
  onHeatmapVisible: (visible: boolean) => void
  /** True until the heatmap has loaded. */
  disabled?: boolean
  error?: string | null
  onRetry?: () => void
}

/**
 * The 0–48 hour forecast slider with play and pause.
 *
 * The map is told the hour directly through `onHour`. React state here holds
 * only the whole hour for the thumb and the label, so playback re-renders this
 * small component about twice a second and nothing else.
 */
export function ForecastSlider({
  start,
  onHour,
  onHeatmapVisible,
  disabled = false,
  error = null,
  onRetry,
}: ForecastSliderProps) {
  const [hour, setHour] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [visible, setVisible] = useState(true)
  const exactHour = useRef(0)
  const onHourRef = useRef(onHour)

  useEffect(() => {
    onHourRef.current = onHour
  })

  const blocked = disabled || Boolean(error)
  const isPlaying = playing && !blocked

  useEffect(() => {
    if (!isPlaying) return
    const timer = window.setInterval(() => {
      const next = Math.min(MAX_HOUR, exactHour.current + PLAY_STEP_HOURS)
      exactHour.current = next
      onHourRef.current(next)
      setHour(Math.floor(next + 1e-9))
      if (next >= MAX_HOUR) setPlaying(false)
    }, PLAY_TICK_MS)
    return () => window.clearInterval(timer)
  }, [isPlaying])

  const moveTo = (value: number) => {
    setPlaying(false)
    exactHour.current = value
    setHour(value)
    onHour(value)
  }

  const togglePlay = () => {
    if (!playing && exactHour.current >= MAX_HOUR) moveTo(0)
    setPlaying((value) => !value)
  }

  const toggleVisible = (next: boolean) => {
    setVisible(next)
    onHeatmapVisible(next)
  }

  return (
    <section className="forecast" aria-label="Forecast heatmap">
      <div className="forecast-head">
        <span>Forecast</span>
        <strong aria-live="off">{formatSliderLabel(start, hour)}</strong>
      </div>
      {error ? (
        <div className="form-errors" role="alert">
          <span>Heatmap unavailable. {error}</span>
          {onRetry && (
            <button type="button" className="secondary-button" onClick={onRetry}>
              Retry
            </button>
          )}
        </div>
      ) : (
        <>
          <input
            aria-label="Forecast hour"
            aria-valuetext={formatSliderLabel(start, hour)}
            type="range"
            min={0}
            max={MAX_HOUR}
            step={1}
            value={hour}
            disabled={disabled}
            // How far along the track the thicker "played" run is drawn.
            style={{ '--played': hour / MAX_HOUR } as CSSProperties}
            onChange={(event) => moveTo(Number(event.target.value))}
          />
          <div className="slider-scale" aria-hidden="true">
            {SCALE_LABELS.map((label) => (
              <span key={label}>{label}</span>
            ))}
          </div>
          <div className="forecast-actions">
            <button
              type="button"
              className="secondary-button"
              disabled={disabled}
              onClick={togglePlay}
            >
              {isPlaying ? 'Pause' : 'Play forecast'}
            </button>
            <label className="forecast-toggle">
              <input
                type="checkbox"
                checked={visible}
                disabled={disabled}
                onChange={(event) => toggleVisible(event.target.checked)}
              />
              Show heatmap
            </label>
          </div>
        </>
      )}
    </section>
  )
}
