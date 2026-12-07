import { useEffect, useState } from 'react'
import { formatSliderHour } from '../lib/format'

type ForecastSliderProps = {
  hour: number
  onChange: (n: number) => void
  disabled?: boolean
  error?: string | null
  onRetry?: () => void
}

export function ForecastSlider({hour,onChange,disabled=false,error=null,onRetry}:ForecastSliderProps){
  const [playing,setPlaying]=useState(false)
  useEffect(()=>{ if(disabled || error) setPlaying(false) },[disabled,error])
  useEffect(()=>{
    if(!playing) return
    const timer=window.setInterval(()=>{
      if(hour>=48){setPlaying(false);return}
      onChange(Math.min(48,Math.round((hour+0.25)*100)/100))
    },120)
    return ()=>window.clearInterval(timer)
  },[playing,hour,onChange])
  const change=(value:number)=>{setPlaying(false);onChange(value)}
  return <div className="forecast">
    <div className="forecast-head"><span>Forecast</span><strong>{formatSliderHour(hour)}</strong></div>
    {error ? <div className="form-errors" role="alert"><span>{error}</span>{onRetry&&<button type="button" className="secondary-button" onClick={onRetry}>Retry</button>}</div> : <>
      <input aria-label="Forecast hour" type="range" min="0" max="48" step="0.25" value={hour} disabled={disabled} onChange={e=>change(Number(e.target.value))}/>
      <div className="slider-scale"><span>Departure</span><span>+48 hours</span></div>
      <button type="button" className="secondary-button" disabled={disabled} onClick={()=>setPlaying(value=>!value)}>{playing?'Pause':'Play forecast'}</button>
    </>}
  </div>
}
