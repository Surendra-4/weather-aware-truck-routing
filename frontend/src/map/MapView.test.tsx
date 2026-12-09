import { render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { MapView } from './MapView'

// jsdom has no WebGL, as an old browser or a locked-down one has none: the map throws when it starts.
vi.mock('maplibre-gl', () => ({
  default: {
    Map: class {
      constructor() {
        throw new Error('Failed to initialize WebGL')
      }
    },
  },
}))
vi.mock('maplibre-gl/dist/maplibre-gl.css', () => ({}))

afterEach(() => vi.restoreAllMocks())

it('says so in the map area when the map cannot start, and leaves a trace', async () => {
  const logged = vi.spyOn(console, 'error').mockImplementation(() => undefined)
  const onController = vi.fn()

  render(<MapView onController={onController} onRouteSelect={vi.fn()} />)

  expect(await screen.findByRole('alert')).toHaveTextContent(
    'The map could not be shown in this browser.',
  )
  expect(screen.getByRole('alert')).toHaveTextContent('still listed in the panel')
  expect(logged).toHaveBeenCalled()
  // The page is never handed a map that does not exist.
  expect(onController).not.toHaveBeenCalled()
})
