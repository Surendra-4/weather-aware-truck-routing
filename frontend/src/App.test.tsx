import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import plan from '../e2e/fixtures/plan.json'
import routes from '../e2e/fixtures/routes.json'
import App from './App'
import { fetchHeatmap, fetchSuggestions, planTrip, prepareRoutes } from './api/client'
import { ApiError, type RoutesFound, type TripPlan } from './api/types'

vi.mock('./api/client', async (original) => ({
  ...(await original<typeof import('./api/client')>()),
  health: vi.fn(() => Promise.resolve({ status: 'ok', time: '2026-12-08T20:00:00Z' })),
  fetchSuggestions: vi.fn(),
  fetchHeatmap: vi.fn(),
  planTrip: vi.fn(),
  prepareRoutes: vi.fn(),
}))
// MapLibre needs WebGL, which jsdom does not have. The map is covered by the browser tests.
vi.mock('./map/MapView', () => ({ MapView: () => <div data-testid="map" /> }))

const fixture = plan as unknown as TripPlan
const found = routes as unknown as RoutesFound

beforeEach(() => {
  vi.mocked(fetchSuggestions).mockImplementation(async (query) => ({
    query,
    source: 'photon',
    results: [query.startsWith('fixture o') ? fixture.trip.origin : fixture.trip.destination],
  }))
  // The heatmap is not this file's subject: it stays on its way.
  vi.mocked(fetchHeatmap).mockReturnValue(new Promise(() => undefined))
  vi.mocked(prepareRoutes).mockResolvedValue(null)
  vi.mocked(planTrip).mockReset()
})

/** Type both places and press "Plan trip". Returns how the test answers the plan request. */
async function askForPlan() {
  let handOver!: (found: RoutesFound) => void
  let finish!: (plan: TripPlan) => void
  let fail!: (error: Error) => void
  vi.mocked(planTrip).mockImplementation((_request, _signal, onRoutes) => {
    handOver = onRoutes!
    return new Promise((resolve, reject) => {
      finish = resolve
      fail = reject
    })
  })
  render(<App />)
  const type = (name: string, value: string) =>
    fireEvent.change(screen.getByRole('combobox', { name }), { target: { value } })
  type('Origin', 'fixture origin')
  type('Destination', 'fixture destination')
  fireEvent.click(screen.getByRole('button', { name: 'Plan trip' }))
  await waitFor(() => expect(planTrip).toHaveBeenCalled())
  return {
    routesFound: () => act(() => handOver(found)),
    planReady: () => act(async () => finish(fixture)),
    planFailed: (error: Error) => act(async () => fail(error)),
  }
}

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
  // The place where the wait is announced is there already, with nothing to say.
  expect(screen.getByRole('status')).toBeEmptyDOMElement()
})

it('shows the wait as its first step, with the guide still there to read', async () => {
  await askForPlan()

  expect(screen.getByRole('status')).toHaveTextContent('Finding truck routes')
  expect(screen.getByRole('button', { name: 'Planning…' })).toBeDisabled()
  expect(screen.getByLabelText('How to read a route')).toBeInTheDocument()
  expect(screen.queryByLabelText('Forecast hour')).not.toBeInTheDocument()
})

it('shows the routes as soon as they are found, and the forecast slider waiting for its heatmap', async () => {
  const wait = await askForPlan()

  wait.routesFound()

  expect(screen.getByRole('status')).toHaveTextContent('Reading the forecast at 17 checkpoints')
  expect(screen.getByRole('group', { name: 'Routes found' })).toHaveTextContent('Route A')
  // The real strips take the guide's place, and nothing is recommended yet.
  expect(screen.queryByLabelText('How to read a route')).not.toBeInTheDocument()
  expect(screen.queryByLabelText('Recommendation')).not.toBeInTheDocument()
  expect(screen.getByLabelText('Forecast hour')).toBeDisabled()
  expect(screen.getByLabelText('Map legend')).toHaveTextContent('Forecast heatmap')
})

it('puts the results where the wait was', async () => {
  const wait = await askForPlan()
  wait.routesFound()

  await wait.planReady()

  expect(screen.getByRole('status')).toBeEmptyDOMElement()
  expect(screen.queryByRole('group', { name: 'Routes found' })).not.toBeInTheDocument()
  expect(screen.getByLabelText('Recommendation')).toBeInTheDocument()
  expect(screen.getByRole('group', { name: 'Route options' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Plan trip' })).toBeEnabled()
})

it('takes the found routes away again when the plan fails after them', async () => {
  const wait = await askForPlan()
  wait.routesFound()

  await wait.planFailed(new ApiError('weather_unavailable', 'The weather service is unavailable.'))

  expect(screen.getByRole('alert')).toHaveTextContent('The weather service is unavailable.')
  expect(screen.queryByRole('group', { name: 'Routes found' })).not.toBeInTheDocument()
  expect(screen.queryByLabelText('Forecast hour')).not.toBeInTheDocument()
  expect(screen.getByLabelText('How to read a route')).toBeInTheDocument()
})
