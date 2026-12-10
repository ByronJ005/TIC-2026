import { computed, ref, type Ref } from 'vue'
import {
  getEcuadorTodayIso,
  getEcuadorTomorrowIso,
  type ServiceCategory,
  type TripStatus,
  type TripType,
} from '@/lib/turnos-validators'
import type { TripFilters, TripItem } from '@/services/turnos.service'

export function useTrips(tripsSource: Ref<TripItem[]>) {
  const today = getEcuadorTodayIso()
  const tomorrow = getEcuadorTomorrowIso()
  const dateFrom = ref(today)
  const dateTo = ref(tomorrow)
  const allDates = ref(false)
  const routeFilter = ref<number | ''>('')
  const frequencyFilter = ref<number | ''>('')
  const busSearch = ref('')
  const statusFilter = ref<TripStatus | ''>('')
  const typeFilter = ref<TripType | ''>('')
  const categoryFilter = ref<ServiceCategory | ''>('')

  const selectedTripIds = ref<number[]>([])

  const filteredTrips = computed(() => {
    const query = busSearch.value.trim().toLowerCase()
    return tripsSource.value.filter((item) => {
      if (routeFilter.value !== '' && item.route_id !== Number(routeFilter.value)) {
        return false
      }
      if (frequencyFilter.value !== '' && item.frequency_id !== frequencyFilter.value) {
        return false
      }
      if (statusFilter.value && item.effective_status !== statusFilter.value) {
        return false
      }
      if (typeFilter.value && item.trip_type !== typeFilter.value) {
        return false
      }
      if (categoryFilter.value && item.service_category !== categoryFilter.value) {
        return false
      }
      if (query) {
        const plateText = (item.bus_plate ?? '').toLowerCase()
        const numberText = item.bus_number !== null ? String(item.bus_number) : ''
        const routeText = (item.route_name ?? '').toLowerCase()
        if (
          !plateText.includes(query) &&
          !numberText.includes(query) &&
          !routeText.includes(query)
        ) {
          return false
        }
      }
      return true
    })
  })

  const summaryCounts = computed(() => {
    let total = 0
    let pendienteBus = 0
    let programado = 0
    let enCurso = 0
    let afectado = 0
    for (const t of tripsSource.value) {
      total += 1
      if (t.effective_status === 'PENDIENTE_BUS') pendienteBus += 1
      else if (t.effective_status === 'PROGRAMADO') programado += 1
      else if (t.effective_status === 'EN_CURSO') enCurso += 1
      else if (
        t.effective_status === 'PENDIENTE_REPROGRAMACION' ||
        t.effective_status === 'INTERRUMPIDO'
      ) {
        afectado += 1
      }
    }
    return { total, pendienteBus, programado, enCurso, afectado }
  })

  const selectedPendingBusIds = computed(() =>
    selectedTripIds.value.filter((id) => {
      const found = tripsSource.value.find((t) => t.id === id)
      return found?.effective_status === 'PENDIENTE_BUS'
    }),
  )

  const selectedCancellableIds = computed(() =>
    selectedTripIds.value.filter((id) => {
      const found = tripsSource.value.find((t) => t.id === id)
      return (
        found?.effective_status === 'PENDIENTE_BUS' ||
        found?.effective_status === 'PROGRAMADO' ||
        found?.effective_status === 'PENDIENTE_REPROGRAMACION'
      )
    }),
  )

  function buildApiFilters(): TripFilters {
    return {
      date_from: allDates.value ? undefined : dateFrom.value || undefined,
      date_to: allDates.value ? undefined : dateTo.value || undefined,
      all_dates: allDates.value,
      route_id: routeFilter.value !== '' ? Number(routeFilter.value) : undefined,
      frequency_id: frequencyFilter.value || undefined,
      bus_search: busSearch.value.trim() || undefined,
      status: statusFilter.value || undefined,
      trip_type: typeFilter.value || undefined,
      service_category: categoryFilter.value || undefined,
    }
  }

  function toggleTripSelection(tripId: number) {
    if (selectedTripIds.value.includes(tripId)) {
      selectedTripIds.value = selectedTripIds.value.filter((id) => id !== tripId)
    } else {
      selectedTripIds.value = [...selectedTripIds.value, tripId]
    }
  }

  function toggleSelectAllVisible() {
    const visibleIds = filteredTrips.value.map((t) => t.id)
    const allSelected =
      visibleIds.length > 0 && visibleIds.every((id) => selectedTripIds.value.includes(id))
    if (allSelected) {
      selectedTripIds.value = selectedTripIds.value.filter((id) => !visibleIds.includes(id))
    } else {
      selectedTripIds.value = [...new Set([...selectedTripIds.value, ...visibleIds])]
    }
  }

  function clearSelection() {
    selectedTripIds.value = []
  }

  function resetFilters() {
    const nextToday = getEcuadorTodayIso()
    dateFrom.value = nextToday
    dateTo.value = getEcuadorTomorrowIso()
    allDates.value = false
    routeFilter.value = ''
    frequencyFilter.value = ''
    busSearch.value = ''
    statusFilter.value = ''
    typeFilter.value = ''
    categoryFilter.value = ''
  }

  return {
    dateFrom,
    dateTo,
    allDates,
    routeFilter,
    frequencyFilter,
    busSearch,
    statusFilter,
    typeFilter,
    categoryFilter,
    selectedTripIds,
    selectedPendingBusIds,
    selectedCancellableIds,
    filteredTrips,
    summaryCounts,
    buildApiFilters,
    toggleTripSelection,
    toggleSelectAllVisible,
    clearSelection,
    resetFilters,
  }
}
