import { render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import App from './App'

vi.mock('./api/client', () => ({ health: vi.fn(() => Promise.resolve({ status: 'ok' })) }))
// MapLibre needs WebGL, which jsdom does not have. The map is covered by the browser tests.
vi.mock('./map/MapView', () => ({ MapView: () => <div data-testid="map" /> }))

it('renders the trip planner beside the map', () => {
  render(<App />)

  expect(screen.getByText('Plan a safer haul.')).toBeInTheDocument()
  expect(screen.getByTestId('map')).toBeInTheDocument()
  expect(screen.getByLabelText('Map legend')).toHaveTextContent('No Travel')
})
