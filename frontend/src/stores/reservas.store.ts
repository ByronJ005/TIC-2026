import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import {
  computeSuggestedDateForFrequency,
  getEcuadorTodayIso,
  validateTripSearchParams,
} from '@/lib/reservas-validators'
import type { ApiError } from '@/services/api-client'
import {
  getPublicCooperativeFrequencies,
  getPublicCooperatives,
  getPublicLocalities,
  getPublicTripDetail,
  getPublicTripSeatMap,
  searchPublicTrips,
  type PublicCooperativeItem,
  type PublicFrequencyItem,
  type PublicLocalityItem,
  type PublicTripDetailResponse,
  type PublicTripItem,
  type PublicTripSeatMapResponse,
} from '@/services/catalogo.service'

export type ReservasTab = 'reservar' | 'historial' | 'cooperativas'
export type BookingStep = 1 | 2

export const useReservasStore = defineStore('reservas', () => {
  // Navigation state
  const activeTab = ref<ReservasTab>('reservar')
  const bookingStep = ref<BookingStep>(1)

  // Cooperatives directory (RF-11)
  const cooperatives = ref<PublicCooperativeItem[]>([])
  const isLoadingCooperatives = ref(false)
  const cooperativesError = ref<string | null>(null)

  const selectedCooperative = ref<PublicCooperativeItem | null>(null)
  const cooperativeFrequencies = ref<PublicFrequencyItem[]>([])
  const isLoadingFrequencies = ref(false)
  const frequenciesError = ref<string | null>(null)

  // Localities & trip search (RF-22)
  const localities = ref<PublicLocalityItem[]>([])
  const isLoadingLocalities = ref(false)
  const localitiesError = ref<string | null>(null)

  const originId = ref<number | null>(null)
  const destinationId = ref<number | null>(null)
  const travelDate = ref<string>(getEcuadorTodayIso())
  const searchValidationError = ref<string | null>(null)

  const trips = ref<PublicTripItem[]>([])
  const hasSearched = ref(false)
  const isSearchingTrips = ref(false)
  const searchError = ref<string | null>(null)
  const selectedCooperativeFilterId = ref<number | null>(null)

  // Trip detail modal (RF-23)
  const tripDetail = ref<PublicTripDetailResponse | null>(null)
  const isLoadingDetail = ref(false)
  const detailError = ref<string | null>(null)
  const isDetailModalOpen = ref(false)

  // Seat map view (RF-24)
  const selectedTripForSeats = ref<PublicTripItem | null>(null)
  const seatMap = ref<PublicTripSeatMapResponse | null>(null)
  const isLoadingSeatMap = ref(false)
  const seatMapError = ref<string | null>(null)

  const availableCooperativesInResults = computed(() => {
    const map = new Map<number, { id: number; name: string; count: number }>()
    for (const trip of trips.value) {
      const existing = map.get(trip.cooperativa_id)
      if (existing) {
        existing.count += 1
      } else {
        map.set(trip.cooperativa_id, {
          id: trip.cooperativa_id,
          name: trip.cooperativa_name,
          count: 1,
        })
      }
    }
    return Array.from(map.values())
  })

  const filteredTrips = computed(() => {
    if (selectedCooperativeFilterId.value === null) {
      return trips.value
    }
    return trips.value.filter(
      (trip) => trip.cooperativa_id === selectedCooperativeFilterId.value,
    )
  })

  async function loadCooperatives() {
    isLoadingCooperatives.value = true
    cooperativesError.value = null
    try {
      const res = await getPublicCooperatives()
      cooperatives.value = res.items
    } catch (err: unknown) {
      const apiErr = err as ApiError | undefined
      cooperativesError.value =
        apiErr?.message || 'No se pudo cargar el listado de cooperativas'
    } finally {
      isLoadingCooperatives.value = false
    }
  }

  async function openCooperativeFrequencies(coop: PublicCooperativeItem) {
    selectedCooperative.value = coop
    cooperativeFrequencies.value = []
    frequenciesError.value = null
    isLoadingFrequencies.value = true
    try {
      const res = await getPublicCooperativeFrequencies(coop.id)
      cooperativeFrequencies.value = res.items
    } catch (err: unknown) {
      const apiErr = err as ApiError | undefined
      frequenciesError.value =
        apiErr?.message || 'No se pudieron cargar las frecuencias de la cooperativa'
    } finally {
      isLoadingFrequencies.value = false
    }
  }

  function closeCooperativeFrequencies() {
    selectedCooperative.value = null
    cooperativeFrequencies.value = []
    frequenciesError.value = null
  }

  async function loadLocalities() {
    if (localities.value.length > 0) return
    isLoadingLocalities.value = true
    localitiesError.value = null
    try {
      const res = await getPublicLocalities()
      localities.value = res.items
    } catch (err: unknown) {
      const apiErr = err as ApiError | undefined
      localitiesError.value = apiErr?.message || 'No se pudo cargar el catálogo de localidades'
    } finally {
      isLoadingLocalities.value = false
    }
  }

  function swapOriginAndDestination() {
    const prevOrigin = originId.value
    originId.value = destinationId.value
    destinationId.value = prevOrigin
    searchValidationError.value = null
  }

  async function executeSearch(preserveCooperativeFilterId: number | null = null) {
    searchValidationError.value = validateTripSearchParams(
      originId.value,
      destinationId.value,
      travelDate.value,
    )
    if (searchValidationError.value) {
      return false
    }

    isSearchingTrips.value = true
    searchError.value = null
    hasSearched.value = true
    selectedCooperativeFilterId.value = preserveCooperativeFilterId
    try {
      const res = await searchPublicTrips({
        origin_id: originId.value!,
        destination_id: destinationId.value!,
        date: travelDate.value,
      })
      trips.value = res.items
      if (
        preserveCooperativeFilterId !== null &&
        !res.items.some((t) => t.cooperativa_id === preserveCooperativeFilterId)
      ) {
        selectedCooperativeFilterId.value = null
      }
      return true
    } catch (err: unknown) {
      const apiErr = err as ApiError | undefined
      searchError.value = apiErr?.message || 'No se pudieron consultar los turnos disponibles'
      trips.value = []
      return false
    } finally {
      isSearchingTrips.value = false
    }
  }

  async function jumpFromFrequency(frequency: PublicFrequencyItem) {
    const suggestedDate = computeSuggestedDateForFrequency(
      frequency.weekdays,
      frequency.valid_from,
      frequency.valid_until,
    )
    closeCooperativeFrequencies()
    activeTab.value = 'reservar'
    bookingStep.value = 1
    originId.value = frequency.origin_id
    destinationId.value = frequency.destination_id
    travelDate.value = suggestedDate
    searchValidationError.value = null
    await loadLocalities()
    await executeSearch(frequency.cooperativa_id)
  }

  async function openTripDetail(tripId: number) {
    isDetailModalOpen.value = true
    tripDetail.value = null
    detailError.value = null
    isLoadingDetail.value = true
    try {
      tripDetail.value = await getPublicTripDetail(tripId)
    } catch (err: unknown) {
      const apiErr = err as ApiError | undefined
      detailError.value = apiErr?.message || 'No se pudo cargar el detalle del turno'
    } finally {
      isLoadingDetail.value = false
    }
  }

  function closeTripDetail() {
    isDetailModalOpen.value = false
    tripDetail.value = null
    detailError.value = null
  }

  async function openTripSeatMap(trip: PublicTripItem) {
    if (trip.is_sold_out) return
    closeTripDetail()
    selectedTripForSeats.value = trip
    bookingStep.value = 2
    seatMap.value = null
    seatMapError.value = null
    isLoadingSeatMap.value = true
    try {
      seatMap.value = await getPublicTripSeatMap(trip.id)
    } catch (err: unknown) {
      const apiErr = err as ApiError | undefined
      seatMapError.value =
        apiErr?.message || 'No se pudo cargar el croquis de asientos del turno'
    } finally {
      isLoadingSeatMap.value = false
    }
  }

  function backToDepartures() {
    bookingStep.value = 1
    seatMapError.value = null
  }

  return {
    activeTab,
    bookingStep,
    cooperatives,
    isLoadingCooperatives,
    cooperativesError,
    selectedCooperative,
    cooperativeFrequencies,
    isLoadingFrequencies,
    frequenciesError,
    localities,
    isLoadingLocalities,
    localitiesError,
    originId,
    destinationId,
    travelDate,
    searchValidationError,
    trips,
    filteredTrips,
    availableCooperativesInResults,
    hasSearched,
    isSearchingTrips,
    searchError,
    selectedCooperativeFilterId,
    tripDetail,
    isLoadingDetail,
    detailError,
    isDetailModalOpen,
    selectedTripForSeats,
    seatMap,
    isLoadingSeatMap,
    seatMapError,
    loadCooperatives,
    openCooperativeFrequencies,
    closeCooperativeFrequencies,
    loadLocalities,
    swapOriginAndDestination,
    executeSearch,
    jumpFromFrequency,
    openTripDetail,
    closeTripDetail,
    openTripSeatMap,
    backToDepartures,
  }
})
