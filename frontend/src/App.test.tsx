import { render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import App from './App'

vi.mock('./api/client', async (original) => ({
  ...(await original<typeof import('./api/client')>()),
  health: vi.fn(() => Promise.resolve({ status: 'ok', time: '2026-12-08T20:00:00Z' })),
}))
// MapLibre needs WebGL, which jsdom does not have. The map is covered by the browser tests.
vi.mock('./map/MapView', () => ({ MapView: () => <div data-testid="map" /> }))

it('shows the trip form beside the map before any plan', () => {
  render(<App />)

  expect(screen.getByRole('heading', { name: 'Weather-Aware Truck Routing' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Plan trip' })).toBeEnabled()
  expect(screen.getByTestId('map')).toBeInTheDocument()
  expect(screen.getByLabelText('Map legend')).toHaveTextContent('No Travel')
  expect(screen.getByText(/Weather data by/)).toBeInTheDocument()
  // Until there is a plan, the panel says how a route strip is read.
  expect(screen.getByLabelText('How to read a route')).toHaveTextContent('No Travel')
  // The forecast slider belongs to a plan.
  expect(screen.queryByLabelText('Forecast hour')).not.toBeInTheDocument()
})
