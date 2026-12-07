import { useEffect, useRef } from 'react'
import type { TripPlan } from '../api/types'
import { MapController } from './MapController'

export function MapView({plan,onReady}:{plan?:TripPlan|null;onReady?:(controller:MapController)=>void}){
  const ref=useRef<HTMLDivElement>(null)
  const ctrl=useRef<MapController|null>(null)
  useEffect(()=>{
    if(ref.current&&!ctrl.current){
      ctrl.current=new MapController(ref.current)
      onReady?.(ctrl.current)
      ;(window as any).__truckMap=ctrl.current
      if(import.meta.env.VITE_E2E !== '1') void import('maplibre-gl').catch(()=>undefined)
    }
  },[onReady])
  useEffect(()=>{if(plan&&ctrl.current)ctrl.current.showPlan(plan)},[plan])
  return <div ref={ref} className="map-view" data-map-ready="false" data-route-count="0" data-selected-route="" data-heatmap-points="0" data-heatmap-hour="0" aria-label="Route map"/>
}
