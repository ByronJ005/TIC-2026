import { computed } from 'vue'
import { getEcuadorTodayIso } from '@/lib/turnos-validators'
import { useRutasStore } from '@/stores/rutas.store'
import { useTarifasStore } from '@/stores/tarifas.store'

function isEffectivelySuspended(route: {
  is_suspended?: boolean
  suspension_estimated_end?: string | null
}): boolean {
  if (!route.is_suspended) return false
  if (
    route.suspension_estimated_end &&
    getEcuadorTodayIso() >= route.suspension_estimated_end
  ) {
    return false
  }
  return true
}

export function useTurnosCatalogs() {
  const rutas = useRutasStore()
  const tarifas = useTarifasStore()
  const routes = computed(() => [
    ...rutas.specificRoutes,
    ...rutas.adoptedRoutes.map(({ route, is_active }) => ({
      ...route,
      is_active: route.is_active && is_active,
    })),
  ])
  const eligibleRoutes = computed(() =>
    routes.value.filter(
      (route) =>
        route.is_active &&
        !isEffectivelySuspended(route) &&
        route.current_price != null &&
        route.estimated_time_minutes > 0,
    ),
  )
  const surcharges = computed(() =>
    tarifas.fares.filter((fare) => fare.adjustment_type === 'RECARGO' && fare.is_active),
  )

  function load(includeFares = true) {
    return Promise.all([
      rutas.fetchCoopSpecificRoutes(),
      rutas.fetchCoopAdoptedRoutes(),
      ...(includeFares ? [tarifas.fetchFares()] : []),
    ])
  }

  return { routes, eligibleRoutes, surcharges, load }
}
