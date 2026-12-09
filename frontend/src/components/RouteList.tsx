import type { RoutePlan } from '../api/types'
import { RouteCard } from './RouteCard'

interface RouteListProps {
  routes: RoutePlan[]
  selectedId: string | null
  onSelect: (routeId: string) => void
}

/** The route options, in the routing service's order (A, B, C). */
export function RouteList({ routes, selectedId, onSelect }: RouteListProps) {
  return (
    <div className="route-list" role="group" aria-label="Route options">
      {routes.map((route) => (
        <RouteCard
          key={route.id}
          route={route}
          selected={route.id === selectedId}
          onSelect={() => onSelect(route.id)}
        />
      ))}
    </div>
  )
}
