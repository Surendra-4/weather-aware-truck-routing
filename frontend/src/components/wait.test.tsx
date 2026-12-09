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

  const waitingFor = (found: RoutesFound | null = null, foundAt = 0) => (
    <PlanProgress waiting startedAt={START} found={found} foundAt={foundAt} />
  )

  it('names the first step and counts the seconds that have passed', async () => {
    render(waitingFor())

    expect(screen.getByRole('status')).toHaveTextContent('Finding truck routes')
    expect(screen.getByRole('status')).toHaveTextContent(
      'Step 1 of 2. Routes usually take 3 to 6 seconds.',
    )
    expect(screen.getByText('0 s')).toBeInTheDocument()

    await act(() => vi.advanceTimersByTimeAsync(3_000))
    expect(screen.getByText('3 s')).toBeInTheDocument()
  })

  it('keeps the seconds out of what a screen reader is told', () => {
    render(waitingFor())

    expect(screen.getByRole('status')).not.toHaveTextContent('0 s')
    expect(screen.getByText('0 s')).toHaveAttribute('aria-hidden', 'true')
  })

  it('is on the page with nothing to say before a plan is asked for', () => {
    const { container, rerender } = render(
      <PlanProgress waiting={false} startedAt={0} found={null} foundAt={0} />,
    )
    // A screen reader announces what is put into a status region that was
    // already there, so the region must not arrive together with its text.
    const region = screen.getByRole('status')
    expect(region).toBeEmptyDOMElement()
    expect(container.querySelector('.plan-steps')).not.toBeInTheDocument()

    rerender(waitingFor())

    expect(screen.getByRole('status')).toBe(region)
    expect(region).toHaveTextContent('Finding truck routes')
  })

  it('says so, to a screen reader too, when the routing service is slower than usual', async () => {
    render(waitingFor())

    await act(() => vi.advanceTimersByTimeAsync(12_000))

    expect(screen.getByRole('status')).toHaveTextContent(
      'Step 1 of 2. Slower than usual: the routing service has not answered yet.',
    )
    expect(screen.queryByText(/usually take/)).not.toBeInTheDocument()
  })

  it('moves to the second step when the routes are found, with what was found', () => {
    const { container, rerender } = render(waitingFor())
    const steps = () =>
      [...container.querySelectorAll('.plan-steps i')].map((step) => step.className)
    expect(steps()).toEqual(['active', ''])

    rerender(waitingFor(found, START))

    expect(steps()).toEqual(['done', 'active'])
    expect(screen.getByRole('status')).toHaveTextContent('Reading the forecast at 17 checkpoints')
    expect(screen.getByRole('status')).toHaveTextContent(
      'Step 2 of 2. 3 routes found, 100 to 120 mi.',
    )
  })

  it('says so when the weather service is slower than usual, counted from when the routes were found', async () => {
    const { rerender } = render(waitingFor())
    await act(() => vi.advanceTimersByTimeAsync(10_000))
    rerender(waitingFor(found, START + 10_000))
    // Ten seconds went on the routes; the forecast has only just been asked for.
    expect(screen.getByRole('status')).toHaveTextContent('3 routes found')

    await act(() => vi.advanceTimersByTimeAsync(8_000))

    expect(screen.getByRole('status')).toHaveTextContent(
      'Step 2 of 2. Slower than usual: the weather service has not answered yet.',
    )
    expect(screen.getByText('18 s')).toBeInTheDocument()
  })

  it('starts the count again for a new request', async () => {
    const { rerender } = render(waitingFor())
    await act(() => vi.advanceTimersByTimeAsync(5_000))
    expect(screen.getByText('5 s')).toBeInTheDocument()

    rerender(<PlanProgress waiting startedAt={START + 5_000} found={null} foundAt={0} />)
    expect(screen.getByText('0 s')).toBeInTheDocument()
    await act(() => vi.advanceTimersByTimeAsync(2_000))

    expect(screen.getByText('2 s')).toBeInTheDocument()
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
    render(waitingFor({ ...found, routes: some }, START))

    expect(screen.getByRole('status')).toHaveTextContent(`Step 2 of 2. ${text}`)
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
