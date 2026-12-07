import { useEffect, useState } from 'react'
import { useLocationSuggest } from '../hooks/useLocationSuggest'
import type { Place } from '../api/types'
export function LocationInput({label,value,onChange,required=true}:{label:string;value:Place|null;onChange:(place:Place|null)=>void;required?:boolean}){
  const [text,setText]=useState(value?.label||'')
  const [open,setOpen]=useState(false)
  const {results,loading}=useLocationSuggest(text)
  useEffect(()=>{ if(value && value.label !== text) setText(value.label) },[value, text])
  const choose=(p:Place)=>{setText(p.label);onChange(p);setOpen(false)}
  const resolveFirst=()=>{ if(!value && results[0]) choose(results[0]); else setOpen(false) }
  return <div className="field location-field"><label>{label}{required?' *':''}</label><input aria-label={label} value={text} onChange={e=>{setText(e.target.value);onChange(null);setOpen(true)}} onFocus={()=>setOpen(true)} onBlur={resolveFirst} onKeyDown={e=>{if(e.key==='ArrowDown'&&results[0]){e.preventDefault();choose(results[0])}if(e.key==='Enter'){e.preventDefault();resolveFirst()}}} placeholder="City or address" autoComplete="off" />{open&&text.trim().length>=3&&(loading||results.length>0)&&<ul className="suggestions" role="listbox">{loading?<li>Searching…</li>:results.map((r)=><li key={`${r.lat}:${r.lon}`} role="option" onMouseDown={()=>choose(r)}>{r.label}</li>)}</ul>}</div>
}
