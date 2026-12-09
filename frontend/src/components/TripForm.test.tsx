import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { fetchSuggestions } from '../api/client'
import type { Place } from '../api/types'
import { forgetAnswers } from '../hooks/useLocationSuggest'
import { fold, loadCities } from '../lib/cities'
import { TripForm } from './TripForm'

vi.mock('../api/client', async (original) => ({
  ...(await original<typeof import('../api/client')>()),
  fetchSuggestions: vi.fn(),
}))
// The form is tested with the server's places. The city list has its own tests.
vi.mock('../lib/cities', async (original) => ({
  ...(await original<typeof import('../lib/cities')>()),
  loadCities: vi.fn(),
}))

const chicago: Place = { label: 'Chicago, Illinois, United States', lat: 41.87556, lon: -87.62442 }
const denver: Place = { label: 'Denver, Colorado, United States', lat: 39.73924, lon: -104.98486 }
const suggest = vi.mocked(fetchSuggestions)

/** Answer a suggestion query with the place whose name starts with it. */
function answerByName() {
  suggest.mockImplementation(async (query) => ({
    query,
    source: 'photon',
    results: [chicago, denver].filter((place) => place.label.toLowerCase().startsWith(query)),
  }))
}

const origin = () => screen.getByRole('combobox', { name: 'Origin' })
const destination = () => screen.getByRole('combobox', { name: 'Destination' })
const submit = () => fireEvent.click(screen.getByRole('button', { name: 'Plan trip' }))

beforeEach(() => {
  suggest.mockReset()
  answerByName()
  forgetAnswers()
  vi.mocked(loadCities).mockResolvedValue({ search: () => [] })
})
afterEach(() => vi.useRealTimers())

it('starts with the plan defaults: 30,000 lb, 25 miles and the next quarter hour', () => {
  render(<TripForm onSubmit={vi.fn()} busy={false} />)

  expect(screen.getByLabelText('Load weight (lb)')).toHaveValue(30000)
  expect(screen.getByRole('radio', { name: '25 miles' })).toBeChecked()
  const depart = screen.getByLabelText('Departure') as HTMLInputElement
  expect(Number(depart.value.slice(14, 16)) % 15).toBe(0)
  expect(new Date(depart.value).getTime()).toBeGreaterThan(Date.now())
  expect(depart.min).not.toBe('')
  expect(depart.max).not.toBe('')
})

it('asks for suggestions once typing has paused, and not for fewer than three characters', async () => {
  vi.useFakeTimers()
  render(<TripForm onSubmit={vi.fn()} busy={false} />)

  fireEvent.change(origin(), { target: { value: 'ch' } })
  await act(() => vi.advanceTimersByTimeAsync(400))
  expect(suggest).not.toHaveBeenCalled()

  for (const text of ['chi', 'chic', 'chica']) {
    fireEvent.change(origin(), { target: { value: text } })
    await act(() => vi.advanceTimersByTimeAsync(100))
  }
  expect(suggest).not.toHaveBeenCalled()
  await act(() => vi.advanceTimersByTimeAsync(250))

  expect(suggest).toHaveBeenCalledTimes(1)
  expect(suggest.mock.calls[0][0]).toBe('chica')
})

it('sends the picked places, an offset time, the load and the interval', async () => {
  const onSubmit = vi.fn()
  render(<TripForm onSubmit={onSubmit} busy={false} />)

  fireEvent.change(origin(), { target: { value: 'chicago' } })
  fireEvent.click(await screen.findByRole('option', { name: chicago.label }))
  fireEvent.change(destination(), { target: { value: 'denver' } })
  fireEvent.click(await screen.findByRole('option', { name: denver.label }))
  fireEvent.change(screen.getByLabelText('Load weight (lb)'), { target: { value: '42000' } })
  fireEvent.click(screen.getByRole('radio', { name: '50 miles' }))
  submit()

  await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1))
  const request = onSubmit.mock.calls[0][0]
  expect(request).toMatchObject({
    origin: chicago,
    destination: denver,
    load_lb: 42000,
    interval_mi: 50,
  })
  expect(request.depart_at).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00[+-]\d{2}:\d{2}$/)
})

it('resolves text that was typed but not picked to its first suggestion', async () => {
  const onSubmit = vi.fn()
  render(<TripForm onSubmit={onSubmit} busy={false} />)

  fireEvent.change(origin(), { target: { value: 'chicago' } })
  fireEvent.change(destination(), { target: { value: 'denver' } })
  submit()

  await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1))
  expect(onSubmit.mock.calls[0][0]).toMatchObject({ origin: chicago, destination: denver })
  expect(origin()).toHaveValue(chicago.label)
})

it('says to choose a place when typed text has no suggestion, and sends nothing', async () => {
  const onSubmit = vi.fn()
  render(<TripForm onSubmit={onSubmit} busy={false} />)

  fireEvent.change(origin(), { target: { value: 'chicago' } })
  fireEvent.change(destination(), { target: { value: 'zzzzzz' } })
  submit()

  expect(await screen.findByText('Choose a place from the list')).toBeInTheDocument()
  expect(destination()).toHaveAttribute('aria-invalid', 'true')
  expect(onSubmit).not.toHaveBeenCalled()
})

it('blocks an empty form, a load over the limit and a past departure', async () => {
  const onSubmit = vi.fn()
  render(<TripForm onSubmit={onSubmit} busy={false} />)

  fireEvent.change(screen.getByLabelText('Load weight (lb)'), { target: { value: '90000' } })
  fireEvent.change(screen.getByLabelText('Departure'), { target: { value: '2020-01-01T08:00' } })
  submit()

  expect(await screen.findByText('Enter an origin')).toBeInTheDocument()
  expect(screen.getByText('Enter a destination')).toBeInTheDocument()
  expect(screen.getByText('Enter a whole number from 0 to 80,000 lb')).toBeInTheDocument()
  expect(screen.getByText('Departure must be now or later')).toBeInTheDocument()
  expect(onSubmit).not.toHaveBeenCalled()
})

it('brings a default departure that has passed up to date instead of refusing it', async () => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(2026, 11, 8, 13, 50))
  const onSubmit = vi.fn()
  render(<TripForm onSubmit={onSubmit} busy={false} />)
  expect(screen.getByLabelText('Departure')).toHaveValue('2026-12-08T14:00')

  // The driver takes twelve minutes over the form: the default is now in the past.
  vi.setSystemTime(new Date(2026, 11, 8, 14, 2))
  fireEvent.change(origin(), { target: { value: 'chicago' } })
  fireEvent.change(destination(), { target: { value: 'denver' } })
  submit()

  await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1))
  expect(onSubmit.mock.calls[0][0].depart_at).toMatch(/^2026-12-08T14:15:00/)
  expect(screen.getByLabelText('Departure')).toHaveValue('2026-12-08T14:15')
})

it('keeps a departure the driver chose, even once it has passed', async () => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(2026, 11, 8, 13, 50))
  const onSubmit = vi.fn()
  render(<TripForm onSubmit={onSubmit} busy={false} />)

  fireEvent.change(screen.getByLabelText('Departure'), { target: { value: '2026-12-08T13:55' } })
  vi.setSystemTime(new Date(2026, 11, 8, 14, 2))
  fireEvent.change(origin(), { target: { value: 'chicago' } })
  fireEvent.change(destination(), { target: { value: 'denver' } })
  submit()

  expect(await screen.findByText('Departure must be now or later')).toBeInTheDocument()
  expect(onSubmit).not.toHaveBeenCalled()
})

it('shows the server field messages beside their fields', () => {
  render(
    <TripForm
      onSubmit={vi.fn()}
      busy={false}
      serverErrors={{
        'origin.lat': 'Latitude must be between -90 and 90.',
        depart_at: 'Departure cannot be more than 10 days ahead.',
      }}
    />,
  )

  expect(origin()).toHaveAccessibleDescription('Latitude must be between -90 and 90.')
  expect(screen.getByLabelText('Departure')).toHaveAccessibleDescription(
    'Departure cannot be more than 10 days ahead.',
  )
})

it('cannot be submitted again while a plan is on its way', () => {
  render(<TripForm onSubmit={vi.fn()} busy />)

  expect(screen.getByRole('button', { name: 'Planning…' })).toBeDisabled()
})

// ---- what the form tells the page before it is submitted ----

it('reports each place as it is picked, and takes it back when it is typed over', async () => {
  const onPlaces = vi.fn()
  render(<TripForm onSubmit={vi.fn()} busy={false} onPlaces={onPlaces} />)
  expect(onPlaces).toHaveBeenLastCalledWith(null, null)

  fireEvent.change(origin(), { target: { value: 'chicago' } })
  fireEvent.click(await screen.findByRole('option', { name: chicago.label }))
  expect(onPlaces).toHaveBeenLastCalledWith(chicago, null)

  fireEvent.change(destination(), { target: { value: 'denver' } })
  fireEvent.click(await screen.findByRole('option', { name: denver.label }))
  expect(onPlaces).toHaveBeenLastCalledWith(chicago, denver)

  fireEvent.change(origin(), { target: { value: 'chicag' } })
  expect(onPlaces).toHaveBeenLastCalledWith(null, denver)
})

it('reports a whole trip once both places are picked, and none while a field is unusable', async () => {
  const onDraft = vi.fn()
  render(<TripForm onSubmit={vi.fn()} busy={false} onDraft={onDraft} />)
  expect(onDraft).toHaveBeenLastCalledWith(null)

  fireEvent.change(origin(), { target: { value: 'chicago' } })
  fireEvent.click(await screen.findByRole('option', { name: chicago.label }))
  expect(onDraft).toHaveBeenLastCalledWith(null)

  fireEvent.change(destination(), { target: { value: 'denver' } })
  fireEvent.click(await screen.findByRole('option', { name: denver.label }))
  const draft = onDraft.mock.lastCall![0]
  expect(draft).toMatchObject({
    origin: chicago,
    destination: denver,
    load_lb: 30000,
    interval_mi: 25,
  })
  expect(draft.depart_at).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00[+-]\d{2}:\d{2}$/)

  fireEvent.change(screen.getByLabelText('Load weight (lb)'), { target: { value: '42000' } })
  expect(onDraft.mock.lastCall![0]).toMatchObject({ load_lb: 42000 })

  fireEvent.change(screen.getByLabelText('Load weight (lb)'), { target: { value: '90000' } })
  expect(onDraft).toHaveBeenLastCalledWith(null)
})

// ---- cities from the list the page holds ----

/** A city list of two, found from the start of their names. */
function withCityList() {
  vi.mocked(loadCities).mockResolvedValue({
    search: (text) => [chicago, denver].filter((city) => fold(city.label).startsWith(fold(text))),
  })
}

it('offers cities from the second letter, at once, with the name set apart from where it is', async () => {
  withCityList()
  render(<TripForm onSubmit={vi.fn()} busy={false} />)
  await act(async () => undefined)

  fireEvent.change(origin(), { target: { value: 'ch' } })

  const option = screen.getByRole('option', { name: chicago.label })
  expect(option.querySelector('b')).toHaveTextContent('Chicago')
  expect(option.querySelector('span')).toHaveTextContent(', Illinois, United States')
  expect(suggest).not.toHaveBeenCalled()
})

it('shows no list for two letters that begin no city', async () => {
  withCityList()
  render(<TripForm onSubmit={vi.fn()} busy={false} />)
  await act(async () => undefined)

  fireEvent.change(origin(), { target: { value: 'zz' } })

  expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
})

it('keeps the cities on screen, with a note under them, while the server looks for more', async () => {
  withCityList()
  suggest.mockReturnValue(new Promise(() => undefined))
  render(<TripForm onSubmit={vi.fn()} busy={false} />)
  await act(async () => undefined)

  fireEvent.change(origin(), { target: { value: 'chicago' } })

  const rows = screen.getByRole('listbox').children
  expect(rows).toHaveLength(2)
  expect(rows[0]).toHaveTextContent(chicago.label)
  expect(rows[1]).toHaveTextContent('Searching…')
})

it('plans with the largest city that fits typed text, without asking the server', async () => {
  withCityList()
  const onSubmit = vi.fn()
  render(<TripForm onSubmit={onSubmit} busy={false} />)
  await act(async () => undefined)

  fireEvent.change(origin(), { target: { value: 'chic' } })
  fireEvent.change(destination(), { target: { value: 'den' } })
  submit()

  await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1))
  expect(onSubmit.mock.calls[0][0]).toMatchObject({ origin: chicago, destination: denver })
  expect(origin()).toHaveValue(chicago.label)
  expect(suggest).not.toHaveBeenCalled()
})
