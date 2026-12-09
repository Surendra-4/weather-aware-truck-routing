import { fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import plan from '../../e2e/fixtures/plan.json'
import { ApiError, type Recommendation, type TripPlan } from '../api/types'
import { CheckpointTable } from './CheckpointTable'
import { CONTINUOUS_DRIVING_NOTICE, Notices } from './Notices'
import { PlanError } from './PlanError'
import { RecommendationBanner } from './RecommendationBanner'
import { RouteList } from './RouteList'

const fixture = plan as unknown as TripPlan
const routeB = fixture.routes.find((route) => route.id === 'B')!

describe('RecommendationBanner', () => {
  const base: Recommendation = {
    route_id: 'A',
    status: 'ok',
    decided_by: 'severe_miles',
    headline: 'Route A is recommended',
    reasons: ['Severe miles: A 0, B 25'],
  }

  it.each([
    ['ok', 'Route A is recommended'],
    ['caution', 'Route A is recommended, with High or Severe conditions on 25 miles'],
    ['no_travel', 'Travel is not advised at this departure time. Route A is the least exposed.'],
  ] as const)('shows the %s headline in its own style', (status, headline) => {
    render(<RecommendationBanner recommendation={{ ...base, status, headline }} />)

    expect(screen.getByRole('heading', { name: headline })).toBeInTheDocument()
    expect(screen.getByLabelText('Recommendation')).toHaveClass(status)
    expect(screen.getByText('Severe miles: A 0, B 25')).toBeInTheDocument()
  })
})

describe('Notices', () => {
  it('always says that ETAs assume continuous driving', () => {
    render(<Notices plan={fixture} />)

    expect(screen.getByText(CONTINUOUS_DRIVING_NOTICE)).toBeInTheDocument()
    expect(screen.getAllByRole('listitem')).toHaveLength(1)
  })

  it('shows why the sampling interval was stepped up, and every warning', () => {
    const reason =
      "This trip's route options total 8,817 miles, so weather is sampled every 25 miles."
    const warning = 'Only 2 distinct route(s) were found for this trip.'
    render(
      <Notices
        plan={{
          ...fixture,
          sampling: { ...fixture.sampling, adjusted: true, reason },
          warnings: [warning],
        }}
      />,
    )

    const items = screen.getAllByRole('listitem').map((item) => item.textContent)
    expect(items).toEqual([reason, warning, CONTINUOUS_DRIVING_NOTICE])
  })
})

describe('RouteList', () => {
  it('tags the recommended route and writes out the miles at each level', () => {
    const onSelect = vi.fn()
    render(<RouteList routes={fixture.routes} selectedId="C" onSelect={onSelect} />)

    const cards = screen.getAllByRole('button')
    expect(cards).toHaveLength(3)
    const recommended = cards.filter((card) => within(card).queryByText('Recommended'))
    expect(recommended).toHaveLength(1)
    expect(recommended[0]).toHaveTextContent('Route C')
    expect(recommended[0]).toHaveAttribute('aria-pressed', 'true')

    const cardB = cards[1]
    expect(cardB).toHaveTextContent('2 h 12 min')
    expect(cardB).toHaveTextContent('110 mi')
    expect(cardB).toHaveTextContent('Low 85 mi')
    expect(cardB).toHaveTextContent('Severe 25 mi')
    expect(cardB).toHaveTextContent('Avg risk 0.68 (0–4)')
    expect(cardB).toHaveTextContent('Arrives')

    fireEvent.click(cardB)
    expect(onSelect).toHaveBeenCalledWith('B')
  })
})

describe('CheckpointTable', () => {
  it('lists every checkpoint with wind and gust, and opens one on click or Enter', () => {
    const onSelect = vi.fn()
    render(<CheckpointTable routeId="B" checkpoints={routeB.checkpoints} onSelect={onSelect} />)

    const rows = screen.getAllByRole('row').slice(1)
    expect(rows).toHaveLength(routeB.checkpoints.length)
    const severe = rows.find((row) => within(row).queryByText('Severe'))!
    expect(severe).toHaveTextContent('40 / 42')
    // 42 mph is Severe here only because of the load rule, and the table says so.
    expect(within(severe).getByText('L3')).toHaveAttribute(
      'title',
      'Raised by load rule L3 for this load weight',
    )

    fireEvent.click(rows[0])
    fireEvent.keyDown(severe, { key: 'Enter' })
    expect(onSelect.mock.calls.map(([checkpoint]) => checkpoint.index)).toEqual([0, 2])
  })
})

describe('PlanError', () => {
  const busy = new ApiError('weather_rate_limited', 'The weather service is busy.', 29)

  it('counts down while the page is going to try again by itself', () => {
    render(<PlanError error={busy} retryIn={12} onRetry={vi.fn()} />)

    expect(screen.getByRole('alert')).toHaveTextContent('The weather service is busy.')
    expect(screen.getByRole('alert')).toHaveTextContent('Trying again in 12 s')
    expect(screen.queryByRole('button', { name: 'Retry' })).not.toBeInTheDocument()
  })

  it('offers Retry once there is no automatic retry', () => {
    const onRetry = vi.fn()
    render(<PlanError error={busy} retryIn={null} onRetry={onRetry} />)

    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(onRetry).toHaveBeenCalled()
  })

  it('offers no Retry for a problem that has to be fixed in the form', () => {
    const invalid = new ApiError('invalid_request', 'Please check the highlighted fields.')
    render(<PlanError error={invalid} retryIn={null} onRetry={vi.fn()} />)

    expect(screen.queryByRole('button', { name: 'Retry' })).not.toBeInTheDocument()
  })
})
