import { computed, ref, type Ref } from 'vue'
import type { RoutePriceItem } from '@/services/precios.service'

export type RouteStatusFilter = 'all' | 'active' | 'inactive'
export type PricePresenceFilter = 'all' | 'with_price' | 'without_price'

export function useRoutePrices(routesSource: Ref<RoutePriceItem[]>) {
  const searchQuery = ref('')
  const statusFilter = ref<RouteStatusFilter>('all')
  const priceFilter = ref<PricePresenceFilter>('all')

  const filteredRoutes = computed(() => {
    let items = routesSource.value

    if (statusFilter.value === 'active') {
      items = items.filter((r) => r.is_active)
    } else if (statusFilter.value === 'inactive') {
      items = items.filter((r) => !r.is_active)
    }

    if (priceFilter.value === 'with_price') {
      items = items.filter((r) => r.current_price !== null && r.current_price !== undefined)
    } else if (priceFilter.value === 'without_price') {
      items = items.filter((r) => r.current_price === null || r.current_price === undefined)
    }

    const q = searchQuery.value.trim().toLowerCase()
    if (q) {
      items = items.filter(
        (r) =>
          r.name.toLowerCase().includes(q) ||
          Boolean(r.origin_name && r.origin_name.toLowerCase().includes(q)) ||
          Boolean(r.destination_name && r.destination_name.toLowerCase().includes(q)),
      )
    }

    return items
  })

  const eligibleForBulkCount = computed(
    () =>
      routesSource.value.filter(
        (r) => r.is_active && r.current_price !== null && r.current_price !== undefined,
      ).length,
  )

  return {
    searchQuery,
    statusFilter,
    priceFilter,
    filteredRoutes,
    eligibleForBulkCount,
  }
}
