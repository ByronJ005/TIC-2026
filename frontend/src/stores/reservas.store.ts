import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import {
  computeSuggestedDateForFrequency,
  getEcuadorTodayIso,
  MAX_SEATS_PER_RESERVATION,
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
  type PublicSeatStatus,
  type PublicTripDetailResponse,
  type PublicTripItem,
  type PublicTripSeatMapResponse,
} from '@/services/catalogo.service'
import {
  createReservation,
  getMyReservations,
  getPublicTripFares,
  type PublicTripFaresResponse,
  type ReservationCreatePayload,
  type ReservationItem,
} from '@/services/reservas.service'

export type ReservasTab = 'reservar' | 'historial' | 'cooperativas'
export type BookingStep = 1 | 2 | 3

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

  // Seat map view & interactive selection (RF-24 & RF-25)
  const selectedTripForSeats = ref<PublicTripItem | null>(null)
  const seatMap = ref<PublicTripSeatMapResponse | null>(null)
  const isLoadingSeatMap = ref(false)
  const seatMapError = ref<string | null>(null)
  const selectedSeatNumbers = ref<number[]>([])
  const seatSelectionNotice = ref<string | null>(null)

  // Occupants & confirmation (RF-25)
  const tripFares = ref<PublicTripFaresResponse | null>(null)
  const isLoadingTripFares = ref(false)
  const tripFaresError = ref<string | null>(null)
  const isSubmittingReservation = ref(false)
  const reservationSubmitError = ref<string | null>(null)
  const conflictingSeatNumbers = ref<number[]>([])
  const lastCreatedReservation = ref<ReservationItem | null>(null)

  // Reservation history (RF-26)
  const myReservations = ref<ReservationItem[]>([])
  const isLoadingHistory = ref(false)
  const historyError = ref<string | null>(null)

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

  function recomputeSeatCounters() {
    if (!seatMap.value) return
    const seats = seatMap.value.seats
    seatMap.value.available_seats = seats.filter((s) => s.status === 'DISPONIBLE').length
    seatMap.value.reserved_seats = seats.filter((s) => s.status === 'RESERVADO').length
    seatMap.value.sold_seats = seats.filter((s) => s.status === 'VENDIDO').length
    seatMap.value.unavailable_seats = seats.filter((s) => s.status === 'BLOQUEADO').length
  }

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
    lastCreatedReservation.value = null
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

  async function refreshCurrentSeatMap() {
    if (!selectedTripForSeats.value) return
    try {
      const updated = await getPublicTripSeatMap(selectedTripForSeats.value.id)
      seatMap.value = updated
      const availableSet = new Set(
        updated.seats.filter((s) => s.status === 'DISPONIBLE').map((s) => s.seat_number),
      )
      selectedSeatNumbers.value = selectedSeatNumbers.value.filter((n) => availableSet.has(n))
    } catch {
      // keep existing seat map if background refresh fails
    }
  }

  async function openTripSeatMap(trip: PublicTripItem) {
    if (trip.is_sold_out) return
    closeTripDetail()
    selectedTripForSeats.value = trip
    bookingStep.value = 2
    seatMap.value = null
    seatMapError.value = null
    selectedSeatNumbers.value = []
    seatSelectionNotice.value = null
    lastCreatedReservation.value = null
    reservationSubmitError.value = null
    conflictingSeatNumbers.value = []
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

  function toggleSeatSelection(seatNumber: number) {
    if (!seatMap.value) return
    const target = seatMap.value.seats.find((s) => s.seat_number === seatNumber)
    if (!target || target.status !== 'DISPONIBLE') return

    seatSelectionNotice.value = null
    const existingIdx = selectedSeatNumbers.value.indexOf(seatNumber)
    if (existingIdx >= 0) {
      selectedSeatNumbers.value = selectedSeatNumbers.value.filter((n) => n !== seatNumber)
      return
    }

    if (selectedSeatNumbers.value.length >= MAX_SEATS_PER_RESERVATION) {
      seatSelectionNotice.value = `Solo puedes seleccionar hasta ${MAX_SEATS_PER_RESERVATION} asientos por transacción. Si necesitas más, realiza una nueva reserva.`
      return
    }

    selectedSeatNumbers.value = [...selectedSeatNumbers.value, seatNumber].sort((a, b) => a - b)
  }

  function applyLiveSeatUpdates(
    updates: Array<{ seat_number: number; status: PublicSeatStatus }>,
  ) {
    if (!seatMap.value || updates.length === 0) return

    const removedFromSelection: number[] = []
    for (const upd of updates) {
      const seat = seatMap.value.seats.find((s) => s.seat_number === upd.seat_number)
      if (seat) {
        seat.status = upd.status
      }
      if (upd.status !== 'DISPONIBLE' && selectedSeatNumbers.value.includes(upd.seat_number)) {
        removedFromSelection.push(upd.seat_number)
      }
    }

    recomputeSeatCounters()

    if (removedFromSelection.length > 0) {
      selectedSeatNumbers.value = selectedSeatNumbers.value.filter(
        (n) => !removedFromSelection.includes(n),
      )
      seatSelectionNotice.value = `El/los asiento(s) ${removedFromSelection.join(', ')} dejaron de estar disponibles y fueron retirados de tu selección.`
    }
  }

  async function goToOccupantsStep() {
    if (!selectedTripForSeats.value || selectedSeatNumbers.value.length === 0) return
    bookingStep.value = 3
    lastCreatedReservation.value = null
    reservationSubmitError.value = null
    conflictingSeatNumbers.value = []
    tripFaresError.value = null
    isLoadingTripFares.value = true
    try {
      tripFares.value = await getPublicTripFares(selectedTripForSeats.value.id)
    } catch (err: unknown) {
      const apiErr = err as ApiError | undefined
      tripFaresError.value =
        apiErr?.message || 'No se pudieron cargar las tarifas disponibles para este turno'
    } finally {
      isLoadingTripFares.value = false
    }
  }

  function backToSeatMap() {
    bookingStep.value = 2
    reservationSubmitError.value = null
    conflictingSeatNumbers.value = []
    lastCreatedReservation.value = null
    void refreshCurrentSeatMap()
  }

  function backToDepartures() {
    bookingStep.value = 1
    seatMapError.value = null
    selectedSeatNumbers.value = []
    seatSelectionNotice.value = null
    lastCreatedReservation.value = null
    reservationSubmitError.value = null
    conflictingSeatNumbers.value = []
  }

  async function submitReservation(payload: ReservationCreatePayload): Promise<ReservationItem | null> {
    isSubmittingReservation.value = true
    reservationSubmitError.value = null
    conflictingSeatNumbers.value = []
    try {
      const created = await createReservation(payload)
      lastCreatedReservation.value = created
      selectedSeatNumbers.value = []
      // Immediately reflect newly reserved seats in local seat map
      applyLiveSeatUpdates(
        created.passengers.map((p) => ({
          seat_number: p.seat_number,
          status: 'RESERVADO' as PublicSeatStatus,
        })),
      )
      return created
    } catch (err: unknown) {
      const apiErr = err as ApiError | undefined
      reservationSubmitError.value =
        apiErr?.message || 'No se pudo registrar la reserva. Intenta nuevamente.'
      if (
        apiErr?.status === 409 &&
        apiErr.detail &&
        typeof apiErr.detail === 'object' &&
        'conflicting_seats' in apiErr.detail
      ) {
        const seats = (apiErr.detail as { conflicting_seats?: number[] }).conflicting_seats ?? []
        conflictingSeatNumbers.value = seats
        await refreshCurrentSeatMap()
      }
      return null
    } finally {
      isSubmittingReservation.value = false
    }
  }

  async function loadMyReservations() {
    isLoadingHistory.value = true
    historyError.value = null
    try {
      const res = await getMyReservations()
      myReservations.value = res.items
    } catch (err: unknown) {
      const apiErr = err as ApiError | undefined
      historyError.value =
        apiErr?.message || 'No se pudo cargar tu historial de reservas'
    } finally {
      isLoadingHistory.value = false
    }
  }

  function goToHistoryTab() {
    activeTab.value = 'historial'
    void loadMyReservations()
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
    selectedSeatNumbers,
    seatSelectionNotice,
    tripFares,
    isLoadingTripFares,
    tripFaresError,
    isSubmittingReservation,
    reservationSubmitError,
    conflictingSeatNumbers,
    lastCreatedReservation,
    myReservations,
    isLoadingHistory,
    historyError,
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
    refreshCurrentSeatMap,
    toggleSeatSelection,
    applyLiveSeatUpdates,
    goToOccupantsStep,
    backToSeatMap,
    backToDepartures,
    submitReservation,
    loadMyReservations,
    goToHistoryTab,
  }
})
