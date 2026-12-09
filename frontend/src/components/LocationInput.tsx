import { useState, type KeyboardEvent } from 'react'
import type { Place } from '../api/types'
import { CITY_MIN_CHARS, SUGGEST_MIN_CHARS, useLocationSuggest } from '../hooks/useLocationSuggest'

interface LocationInputProps {
  /** Used for the input's id and for the ids of its list and options. */
  id: string
  label: string
  /** What is in the box. */
  text: string
  /** True once a suggestion has been chosen for this text. */
  picked: boolean
  error?: string
  onTextChange: (text: string) => void
  onPick: (place: Place) => void
}

/** A place's label with its name set apart from where it is, so a list of them can be scanned. */
function PlaceName({ label }: { label: string }) {
  const comma = label.indexOf(', ')
  if (comma < 0) return <b>{label}</b>
  return (
    <>
      <b>{label.slice(0, comma)}</b>
      <span>{label.slice(comma)}</span>
    </>
  )
}

/**
 * A place field with suggestions, built as an ARIA combobox.
 *
 * Arrow keys move through the list, Enter chooses the highlighted place and
 * Escape closes the list. Leaving the field never chooses anything by itself:
 * text that was typed but not picked is resolved when the form is submitted.
 */
export function LocationInput({
  id,
  label,
  text,
  picked,
  error,
  onTextChange,
  onPick,
}: LocationInputProps) {
  const [open, setOpen] = useState(false)
  const [highlighted, setHighlighted] = useState(0)
  // Nothing is searched once a place has been picked for the text in the box.
  const { results, loading, error: searchError } = useLocationSuggest(picked ? '' : text)

  const listId = `${id}-list`
  const typed = text.trim().length
  // Two letters are enough for a city. With fewer than three, nothing else is
  // searched, so there is nothing to say when no city matches.
  const showList =
    open && !picked && typed >= CITY_MIN_CHARS && (typed >= SUGGEST_MIN_CHARS || results.length > 0)
  const active = Math.min(highlighted, results.length - 1)

  const choose = (place: Place) => {
    onPick(place)
    setOpen(false)
  }

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Escape') {
      setOpen(false)
      return
    }
    if (!showList || results.length === 0) {
      if (event.key === 'ArrowDown') setOpen(true)
      return
    }
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      setHighlighted((active + 1) % results.length)
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      setHighlighted((active - 1 + results.length) % results.length)
    } else if (event.key === 'Enter') {
      // Enter picks the highlighted place instead of submitting the form.
      event.preventDefault()
      choose(results[active])
    }
  }

  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        role="combobox"
        aria-expanded={showList}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={
          showList && results.length > 0 ? `${id}-option-${active}` : undefined
        }
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${id}-error` : undefined}
        value={text}
        placeholder="City or address"
        autoComplete="off"
        onChange={(event) => {
          onTextChange(event.target.value)
          setHighlighted(0)
          setOpen(true)
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={onKeyDown}
      />
      {showList && (
        <ul id={listId} className="suggestions" role="listbox" aria-label={`${label} suggestions`}>
          {results.map((place, index) => (
            <li
              key={`${place.label}:${place.lat}:${place.lon}`}
              id={`${id}-option-${index}`}
              role="option"
              aria-selected={index === active}
              className={index === active ? 'active' : undefined}
              // Keep focus in the input, so the click is not lost to the blur that closes the list.
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => choose(place)}
              onMouseEnter={() => setHighlighted(index)}
            >
              <PlaceName label={place.label} />
            </li>
          ))}
          {/* Under the places already found, so the list does not jump when more arrive. */}
          {loading && <li className="suggestions-note">Searching…</li>}
          {!loading && results.length === 0 && (
            <li className="suggestions-note">{searchError ?? 'No places found'}</li>
          )}
        </ul>
      )}
      {error && (
        <p id={`${id}-error`} className="field-error">
          {error}
        </p>
      )}
    </div>
  )
}
