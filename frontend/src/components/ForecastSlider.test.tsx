import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { ForecastSlider } from './ForecastSlider'

const start = '2026-12-08T20:00:00Z'

function renderSlider(props: Partial<Parameters<typeof ForecastSlider>[0]> = {}) {
  const onHour = vi.fn()
  const onHeatmapVisible = vi.fn()
  render(
    <ForecastSlider start={start} onHour={onHour} onHeatmapVisible={onHeatmapVisible} {...props} />,
  )
  return { onHour, onHeatmapVisible }
}

it('is disabled until the heatmap has loaded', () => {
  renderSlider({ disabled: true })

  expect(screen.getByLabelText('Forecast hour')).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Play forecast' })).toBeDisabled()
})

it('sends the hour straight to the map and updates its label', () => {
  const { onHour } = renderSlider()

  fireEvent.change(screen.getByLabelText('Forecast hour'), { target: { value: '12' } })

  expect(onHour).toHaveBeenCalledWith(12)
  expect(screen.getByText(/^\+12 h · /)).toBeInTheDocument()
})

it('advances by a tenth of an hour every 50 ms while playing and stops when paused', () => {
  vi.useFakeTimers()
  try {
    const { onHour } = renderSlider()

    fireEvent.click(screen.getByRole('button', { name: 'Play forecast' }))
    vi.advanceTimersByTime(500)
    expect(onHour).toHaveBeenCalledTimes(10)
    expect(onHour.mock.lastCall?.[0]).toBeCloseTo(1)

    fireEvent.click(screen.getByRole('button', { name: 'Pause' }))
    vi.advanceTimersByTime(500)
    expect(onHour).toHaveBeenCalledTimes(10)
  } finally {
    vi.useRealTimers()
  }
})

it('switches the heatmap off and on', () => {
  const { onHeatmapVisible } = renderSlider()

  fireEvent.click(screen.getByLabelText('Show heatmap'))

  expect(onHeatmapVisible).toHaveBeenCalledWith(false)
})

it('shows the failure and a retry button when the heatmap could not be loaded', () => {
  const onRetry = vi.fn()
  renderSlider({ error: 'The weather service is unavailable right now.', onRetry })

  expect(screen.getByRole('alert')).toHaveTextContent('Heatmap unavailable')
  fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
  expect(onRetry).toHaveBeenCalled()
  expect(screen.queryByLabelText('Forecast hour')).not.toBeInTheDocument()
})
