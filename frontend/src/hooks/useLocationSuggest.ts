import { useEffect, useState } from 'react'
import { fetchSuggestions } from '../api/client'
import type { Suggestion } from '../api/types'
import { useDebouncedValue } from './useDebouncedValue'
export function useLocationSuggest(query: string) { const debounced=useDebouncedValue(query.trim()); const [results,setResults]=useState<Suggestion[]>([]); const [loading,setLoading]=useState(false); useEffect(()=>{ if(debounced.length<3){setResults([]);return} const controller=new AbortController(); setLoading(true); fetchSuggestions(debounced,controller.signal).then(r=>setResults(r.results)).catch(()=>setResults([])).finally(()=>setLoading(false)); return()=>controller.abort() },[debounced]); return {results,loading} }
