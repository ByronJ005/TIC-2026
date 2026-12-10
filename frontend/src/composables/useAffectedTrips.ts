import { computed, ref, type Ref } from 'vue'
import type { AffectedCause } from '@/lib/turnos-validators'
import type { AffectedTripFilters, TripItem } from '@/services/turnos.service'

export function useAffectedTrips(affectedSource: Ref<TripItem[]>) {
  const causeFilter = ref<AffectedCause | ''>('')
  const routeFilter = ref<number | ''>('')
  const dateFrom = ref('')
  const dateTo = ref('')
  const selectedAffectedIds = ref<number[]>([])

  const filteredAffectedTrips = computed(() =>
    affectedSource.value.filter((item) => {
      if (causeFilter.value && item.affected_cause !== causeFilter.value) {
        return false
      }
      if (routeFilter.value !== '' && item.route_id !== Number(routeFilter.value)) {
        return false
      }
      if (dateFrom.value && item.local_date < dateFrom.value) {
        return false
      }
      if (dateTo.value && item.local_date > dateTo.value) {
        return false
      }
      return true
    }),
  )

  const summaryByCause = computed(() => {
    let total = 0
    let bajaBus = 0
    let suspensionRuta = 0
    for (const item of affectedSource.value) {
      total += 1
      if (item.affected_cause === 'BAJA_BUS') bajaBus += 1
      else if (item.affected_cause === 'SUSPENSION_RUTA') suspensionRuta += 1
    }
    return { total, bajaBus, suspensionRuta }
  })

  function buildApiFilters(): AffectedTripFilters {
    return {
      affected_cause: causeFilter.value || undefined,
      route_id: routeFilter.value !== '' ? Number(routeFilter.value) : undefined,
      date_from: dateFrom.value || undefined,
      date_to: dateTo.value || undefined,
    }
  }

  function toggleAffectedSelection(tripId: number) {
    if (selectedAffectedIds.value.includes(tripId)) {
      selectedAffectedIds.value = selectedAffectedIds.value.filter((id) => id !== tripId)
    } else {
      selectedAffectedIds.value = [...selectedAffectedIds.value, tripId]
    }
  }

  function toggleSelectAllVisible() {
    const visibleIds = filteredAffectedTrips.value.map((t) => t.id)
    const allSelected =
      visibleIds.length > 0 && visibleIds.every((id) => selectedAffectedIds.value.includes(id))
    if (allSelected) {
      selectedAffectedIds.value = selectedAffectedIds.value.filter(
        (id) => !visibleIds.includes(id),
      )
    } else {
      selectedAffectedIds.value = [...new Set([...selectedAffectedIds.value, ...visibleIds])]
    }
  }

  function clearSelection() {
    selectedAffectedIds.value = []
  }

  function resetFilters() {
    causeFilter.value = ''
    routeFilter.value = ''
    dateFrom.value = ''
    dateTo.value = ''
  }

  return {
    causeFilter,
    routeFilter,
    dateFrom,
    dateTo,
    selectedAffectedIds,
    filteredAffectedTrips,
    summaryByCause,
    buildApiFilters,
    toggleAffectedSelection,
    toggleSelectAllVisible,
    clearSelection,
    resetFilters,
  }
}
