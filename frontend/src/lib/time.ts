export function localDateTimeToIso(value: string) { const date = new Date(value); return date.toISOString() }
export function nowLocalDateTime() { const d = new Date(Date.now() + 3600000); const pad=(n:number)=>String(n).padStart(2,'0'); return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}` }
