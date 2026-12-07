import { useRef, useState } from 'react'
import { planTrip } from '../api/client'
import type { ApiError, TripPlan } from '../api/types'
export function useTripPlan() { const [plan,setPlan]=useState<TripPlan|null>(null); const [error,setError]=useState<ApiError|null>(null); const [loading,setLoading]=useState(false); const controller=useRef<AbortController|null>(null); const submit=async(input: Parameters<typeof planTrip>[0])=>{controller.current?.abort(); const c=new AbortController(); controller.current=c; setLoading(true);setError(null); try{const result=await planTrip(input,c.signal);setPlan(result);return result}catch(e){if((e as Error).name!=='AbortError')setError(e as ApiError); throw e}finally{if(!c.signal.aborted)setLoading(false)}}; return {plan,error,loading,submit} }
