import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchHeatmap } from '../api/client'
import type { HeatmapResponse,TripPlan } from '../api/types'

export function useHeatmap(plan:TripPlan|null){
  const [data,setData]=useState<HeatmapResponse|null>(null)
  const [error,setError]=useState<Error|null>(null)
  const requestId=useRef(0)
  const load=useCallback((activePlan:TripPlan, id:number)=>{
    const controller=new AbortController()
    fetchHeatmap({start:activePlan.heatmap.start,hours:48,load_lb:activePlan.trip.load_lb,points:activePlan.heatmap.points},controller.signal)
      .then(result=>{if(requestId.current===id)setData(result)})
      .catch(e=>{if(requestId.current===id&&e.name!=='AbortError')setError(e)})
    return controller
  },[])
  const retry=useCallback(()=>{if(plan){const id=++requestId.current;setError(null);return load(plan,id)}},[load,plan])
  useEffect(()=>{
    const id=++requestId.current
    if(!plan){setData(null);setError(null);return}
    setData(null);setError(null)
    const controller=load(plan,id)
    return ()=>controller.abort()
  },[load,plan])
  return {data,error,retry}
}
