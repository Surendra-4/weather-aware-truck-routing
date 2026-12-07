export function formatDuration(seconds: number) { const total = Math.max(0, Math.round(seconds)); return `${Math.floor(total / 3600)} h ${String(Math.floor((total % 3600) / 60)).padStart(2, '0')} min` }
export function formatMiles(miles: number) { return `${miles.toLocaleString('en-US', { maximumFractionDigits: 1 })} mi` }
export function formatNumber(value: number, digits = 1) { return value.toLocaleString('en-US', { maximumFractionDigits: digits }) }
export function formatEta(iso: string) { return new Date(iso).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) }
export function formatSliderHour(hour: number) { return hour === 0 ? 'Departure' : `${hour.toFixed(hour % 1 ? 1 : 0)} hours after departure` }
