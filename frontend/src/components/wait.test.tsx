import { act, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import routes from '../../e2e/fixtures/routes.json'
import type { RoutesFound } from '../api/types'
import { PlanProgress } from './PlanProgress'
import { PendingRoutes } from './RouteList'

const found = routes as unknown as RoutesFound
const START = Date.parse('2026-12-08T20:00:00Z')

describe('PlanProgress', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.setSystemTime(START)
  })
  afterEach(() => vi.useRealTimers())

  it('names the first step and counts the seconds that have passed', async () => {
    render(<PlanProgress startedAt={START} found={null} />)

    expect(screen.getByRole('status')).toHaveTextContent('Finding truck routes')
    expect(screen.getByText('Step 1 of 2. This usually takes 4 to 8 seconds.')).toBeInTheDocument()
    expect(screen.getByText('0 s')).toBeInTheDocument()

    await act(() => vi.advanceTimersByTimeAsync(3_000))
    expect(screen.getByText('3 s')).toBeInTheDocument()
  })

  it('keeps the seconds out of what a screen reader is told', () => {
    render(<PlanProgress startedAt={START} found={null} />)

    expect(screen.getByRole('status')).not.toHaveTextContent('0 s')
    expect(screen.getByText('0 s')).toHaveAttribute('aria-hidden', 'true')
  })

  it('says so when the routing service is slower than usual', async () => {
    render(<PlanProgress startedAt={START} found={null} />)

    await act(() => vi.advanceTimersByTimeAsync(12_000))

    expect(
      screen.getByText(/Slower than usual: the routing service has not answered yet/),
    ).toBeInTheDocument()
    expect(screen.queryByText(/usually takes/)).not.toBeInTheDocument()
  })

  it('moves to the second step when the routes are found, with what was found', () => {
    const { container, rerender } = render(<PlanProgress startedAt={START} found={null} />)
    const steps = () =>
      [...container.querySelectorAll('.plan-steps i')].map((step) => step.className)
    expect(steps()).toEqual(['active', ''])

    rerender(<PlanProgress startedAt={START} found={found} />)

    expect(steps()).toEqual(['done', 'active'])
    expect(screen.getByRole('status')).toHaveTextContent('Reading the forecast at 17 checkpoints')
    expect(screen.getByText('Step 2 of 2. 3 routes found, 100 to 120 mi.')).toBeInTheDocument()
  })

  it.each([
    [[found.routes[0]], '1 route found, 120 mi.'],
    [[found.routes[0], { ...found.routes[1], distance_mi: 120.3 }], '2 routes found, 120 mi.'],
    [
      [
        { ...found.routes[0], distance_mi: 1006.4 },
        { ...found.routes[1], distance_mi: 1338.3 },
      ],
      '2 routes found, 1,006 to 1,338 mi.',
    ],
  ])('writes out how many routes were found and how long they are', (some, text) => {
    render(<PlanProgress startedAt={START} found={{ ...found, routes: some }} />)

    expect(screen.getByText(`Step 2 of 2. ${text}`)).toBeInTheDocument()
  })
})

describe('PendingRoutes', () => {
  it('draws each route found at its real length on one scale, its strip still empty', () => {
    const { container } = render(<PendingRoutes routes={found.routes} />)

    const list = screen.getByRole('group', { name: 'Routes found' })
    const rows = [...container.querySelectorAll('.route-card.pending')] as HTMLElement[]
    expect(rows).toHaveLength(3)
    expect(rows[0]).toHaveTextContent('Route A')
    expect(rows[0]).toHaveTextContent('2 h 24 min · 120 mi')
    expect(rows[2]).toHaveTextContent('2 h 00 min · 100 mi')
    const strips = rows.map((row) => row.querySelector('.route-strip') as HTMLElement)
    // The longest route spans the scale; the others are their share of it.
    expect(strips.map((strip) => Math.round(parseFloat(strip.style.width)))).toEqual([100, 92, 83])
    expect(strips.every((strip) => strip.children.length === 0)).toBe(true)
    // Nothing to select yet, and no route is recommended before the weather is read.
    expect(within(list).queryByRole('button')).not.toBeInTheDocument()
    expect(list).not.toHaveTextContent('Recommended')
    expect(container.querySelector('.strip-ruler')).toHaveTextContent('0 mi')
  })
})
