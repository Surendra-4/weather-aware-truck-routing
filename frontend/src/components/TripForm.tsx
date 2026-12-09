import { useEffect, useState, type FormEvent } from 'react'
import { fetchSuggestions } from '../api/client'
import type { Place, PlanRequest } from '../api/types'
import { SUGGEST_MIN_CHARS } from '../hooks/useLocationSuggest'
import {
  localDateTimeToIso,
  nextQuarterHour,
  parseLocalInputValue,
  toLocalInputValue,
} from '../lib/time'
import { LocationInput } from './LocationInput'

// Input limits of the form. The server checks the same limits and is the authority.
const MAX_LOAD_LB = 80_000
const LOAD_STEP_LB = 500
const DEFAULT_LOAD_LB = 30_000
const MAX_DEPART_AHEAD_DAYS = 10
const INTERVALS_MI = [10, 25, 50]
const DEFAULT_INTERVAL_MI = 25
const DAY_MS = 24 * 60 * 60 * 1000

type Field = 'origin' | 'destination' | 'depart' | 'load' | 'interval'
type FieldErrors = Partial<Record<Field, string>>

interface PlaceField {
  text: string
  place: Place | null
}

interface TripFormProps {
  onSubmit: (request: PlanRequest) => void
  /** True while a plan is being fetched. */
  busy: boolean
  /** Field messages from the server's `invalid_request` answer, keyed as the API names them. */
  serverErrors?: Record<string, string>
  /** Told the places picked so far, each time one is picked or typed over. */
  onPlaces?: (origin: Place | null, destination: Place | null) => void
  /** Told the trip the form holds whenever it changes: a full request, or null while it has none. */
  onDraft?: (request: PlanRequest | null) => void
}

/** The load as a whole number of pounds within the limits, or null. */
function parseLoad(text: string): number | null {
  const loadLb = Number(text)
  const valid =
    text.trim() !== '' && Number.isInteger(loadLb) && loadLb >= 0 && loadLb <= MAX_LOAD_LB
  return valid ? loadLb : null
}

/** Map the server's field names (origin.lat, depart_at, ...) to this form's fields. */
function fromServer(details: Record<string, string>): FieldErrors {
  const errors: FieldErrors = {}
  for (const [key, message] of Object.entries(details)) {
    if (key.startsWith('origin')) errors.origin ??= message
    else if (key.startsWith('destination')) errors.destination ??= message
    else if (key === 'depart_at') errors.depart = message
    else if (key === 'load_lb') errors.load = message
    else if (key === 'interval_mi') errors.interval = message
  }
  return errors
}

/** The first suggestion for typed text, or null when there is none. */
async function firstSuggestion(text: string): Promise<Place | null> {
  if (text.trim().length < SUGGEST_MIN_CHARS) return null
  try {
    return (await fetchSuggestions(text.trim())).results[0] ?? null
  } catch {
    return null
  }
}

/**
 * The trip form: origin, destination, departure, load weight and sampling interval.
 * It stays on screen after a plan loads, so one value can be changed and the
 * trip planned again.
 */
export function TripForm({ onSubmit, busy, serverErrors = {}, onPlaces, onDraft }: TripFormProps) {
  const [origin, setOrigin] = useState<PlaceField>({ text: '', place: null })
  const [destination, setDestination] = useState<PlaceField>({ text: '', place: null })
  const [depart, setDepart] = useState(() => toLocalInputValue(nextQuarterHour(new Date())))
  // Until the driver changes the departure it is "the next quarter hour", and stays that.
  const [departEdited, setDepartEdited] = useState(false)
  const [load, setLoad] = useState(String(DEFAULT_LOAD_LB))
  const [interval, setIntervalMiles] = useState(DEFAULT_INTERVAL_MI)
  const [localErrors, setLocalErrors] = useState<FieldErrors>({})
  const [resolving, setResolving] = useState(false)

  const errors: FieldErrors = { ...fromServer(serverErrors), ...localErrors }
  // Captured once, so the date limits do not shift while the form is open.
  const [openedAt] = useState(() => Date.now())
  const earliest = toLocalInputValue(new Date(openedAt))
  const latest = toLocalInputValue(new Date(openedAt + MAX_DEPART_AHEAD_DAYS * DAY_MS))

  // The map marks each place as it is picked, before anything is planned.
  useEffect(
    () => onPlaces?.(origin.place, destination.place),
    [onPlaces, origin.place, destination.place],
  )

  // Once the form holds a whole trip, its routes can be looked for while the
  // driver is still deciding on the rest.
  useEffect(() => {
    const loadLb = parseLoad(load)
    const complete =
      origin.place && destination.place && parseLocalInputValue(depart) && loadLb !== null
    onDraft?.(
      complete
        ? {
            origin: origin.place!,
            destination: destination.place!,
            depart_at: localDateTimeToIso(depart),
            load_lb: loadLb,
            interval_mi: interval,
          }
        : null,
    )
  }, [onDraft, origin.place, destination.place, depart, load, interval])

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const problems: FieldErrors = {}

    // Text that was typed but not picked from the list is resolved to its first suggestion.
    setResolving(true)
    const [from, to] = await Promise.all(
      [origin, destination].map((field) => field.place ?? firstSuggestion(field.text)),
    )
    setResolving(false)
    if (from) setOrigin({ text: from.label, place: from })
    else problems.origin = origin.text.trim() ? 'Choose a place from the list' : 'Enter an origin'
    if (to) setDestination({ text: to.label, place: to })
    else {
      problems.destination = destination.text.trim()
        ? 'Choose a place from the list'
        : 'Enter a destination'
    }

    // A default that has gone stale while the form was being filled is brought
    // up to date, rather than refused or planned "from now" with a notice.
    const now = Date.now()
    let departValue = depart
    const untouched = parseLocalInputValue(depart)
    if (!departEdited && (!untouched || untouched.getTime() < now + 60_000)) {
      departValue = toLocalInputValue(nextQuarterHour(new Date(now + 60_000)))
      setDepart(departValue)
    }
    const departure = parseLocalInputValue(departValue)
    if (!departure) problems.depart = 'Choose a departure date and time'
    else if (departure.getTime() < now - 60_000) problems.depart = 'Departure must be now or later'
    else if (departure.getTime() > now + MAX_DEPART_AHEAD_DAYS * DAY_MS) {
      problems.depart = `Departure cannot be more than ${MAX_DEPART_AHEAD_DAYS} days ahead`
    }

    const loadLb = parseLoad(load)
    if (loadLb === null) {
      problems.load = `Enter a whole number from 0 to ${MAX_LOAD_LB.toLocaleString('en-US')} lb`
    }

    setLocalErrors(problems)
    if (Object.keys(problems).length > 0 || !from || !to || loadLb === null) return
    onSubmit({
      origin: from,
      destination: to,
      depart_at: localDateTimeToIso(departValue),
      load_lb: loadLb,
      interval_mi: interval,
    })
  }

  const waiting = busy || resolving
  return (
    <form className="trip-form" onSubmit={submit} noValidate aria-label="Trip">
      <LocationInput
        id="origin"
        label="Origin"
        text={origin.text}
        picked={origin.place !== null}
        error={errors.origin}
        onTextChange={(text) => setOrigin({ text, place: null })}
        onPick={(place) => setOrigin({ text: place.label, place })}
      />
      <LocationInput
        id="destination"
        label="Destination"
        text={destination.text}
        picked={destination.place !== null}
        error={errors.destination}
        onTextChange={(text) => setDestination({ text, place: null })}
        onPick={(place) => setDestination({ text: place.label, place })}
      />
      {/* One grid for the last four controls, so a phone can pair them differently. */}
      <div className="form-grid">
        <div className="field field-depart">
          <label htmlFor="depart">Departure</label>
          <input
            id="depart"
            type="datetime-local"
            value={depart}
            min={earliest}
            max={latest}
            aria-invalid={errors.depart ? true : undefined}
            aria-describedby={errors.depart ? 'depart-error' : undefined}
            onChange={(event) => {
              setDepart(event.target.value)
              setDepartEdited(true)
            }}
          />
          {errors.depart && (
            <p id="depart-error" className="field-error">
              {errors.depart}
            </p>
          )}
        </div>
        <div className="field field-load">
          <label htmlFor="load">Load weight (lb)</label>
          <input
            id="load"
            type="number"
            inputMode="numeric"
            min={0}
            max={MAX_LOAD_LB}
            step={LOAD_STEP_LB}
            value={load}
            aria-invalid={errors.load ? true : undefined}
            aria-describedby={errors.load ? 'load-error' : undefined}
            onChange={(event) => setLoad(event.target.value)}
          />
          {errors.load && (
            <p id="load-error" className="field-error">
              {errors.load}
            </p>
          )}
        </div>
        <fieldset className="field field-interval">
          <legend>Sample weather every</legend>
          <div className="segmented-options">
            {INTERVALS_MI.map((miles) => (
              <label key={miles} className={miles === interval ? 'selected' : undefined}>
                <input
                  type="radio"
                  name="interval"
                  value={miles}
                  checked={miles === interval}
                  onChange={() => setIntervalMiles(miles)}
                />
                {miles} miles
              </label>
            ))}
          </div>
          {errors.interval && <p className="field-error">{errors.interval}</p>}
        </fieldset>
        <button className="primary-button" type="submit" disabled={waiting}>
          {waiting ? 'Planning…' : 'Plan trip'}
        </button>
      </div>
    </form>
  )
}
