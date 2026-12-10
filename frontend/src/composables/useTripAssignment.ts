import { computed, ref } from 'vue'
import { buildFloorDeckRows, type SeatDeckRow } from '@/lib/bus-validators'
import {
  getSeatBlockReasonError,
  MIN_ASIENTOS_NO_BLOQUEADOS,
} from '@/lib/turnos-validators'
import type { ApiError } from '@/services/api-client'
import {
  blockTripSeat,
  getEligibleBuses,
  getTripSeats,
  unblockTripSeat,
  type EligibleBusCandidate,
  type TripSeatItem,
  type TripSeatMapResponse,
} from '@/services/turnos.service'

export function useTripAssignment() {
  const eligibleBuses = ref<EligibleBusCandidate[]>([])
  const suggestCancel = ref(false)
  const isLoadingEligible = ref(false)
  const eligibleError = ref<string | null>(null)

  async function loadEligibleBuses(tripId: number, forReplacement: boolean = false) {
    isLoadingEligible.value = true
    eligibleError.value = null
    eligibleBuses.value = []
    suggestCancel.value = false
    try {
      const res = await getEligibleBuses(tripId, forReplacement)
      eligibleBuses.value = res.items
      suggestCancel.value = res.suggest_cancel
    } catch (err: unknown) {
      const apiErr = err as ApiError | undefined
      eligibleError.value =
        apiErr?.message || 'No se pudieron consultar los buses elegibles para el turno'
    } finally {
      isLoadingEligible.value = false
    }
  }

  function clearEligibleState() {
    eligibleBuses.value = []
    suggestCancel.value = false
    eligibleError.value = null
  }

  return {
    eligibleBuses,
    suggestCancel,
    isLoadingEligible,
    eligibleError,
    loadEligibleBuses,
    clearEligibleState,
  }
}

export interface TripFloorDeckGroup {
  floor: number
  label: string
  totalSeats: number
  availableSeats: number
  rows: SeatDeckRow<TripSeatItem>[]
}

export function useTripSeats(
  onSeatCountersChanged?: (
    tripId: number,
    counters: {
      total_seats: number
      available_seats: number
      blocked_seats: number
      reserved_seats: number
      sold_seats: number
    },
  ) => void,
) {
  const seatMap = ref<TripSeatMapResponse | null>(null)
  const isLoading = ref(false)
  const activeSeatActionNumber = ref<number | null>(null)
  const errorMessage = ref<string | null>(null)

  const nonBlockedCount = computed(() => {
    if (!seatMap.value) return 0
    return seatMap.value.seats.filter((s) => s.status !== 'BLOQUEADO').length
  })

  const isAtMinimumNonBlocked = computed(
    () => nonBlockedCount.value <= MIN_ASIENTOS_NO_BLOQUEADOS,
  )

  const floorDecks = computed<TripFloorDeckGroup[]>(() => {
    if (!seatMap.value) return []
    const floors = seatMap.value.bus_type === 'DOBLE_PISO' ? [1, 2] : [1]
    return floors.map((floor) => {
      const floorSeats = seatMap.value!.seats.filter((s) => s.floor === floor)
      return {
        floor,
        label: seatMap.value!.bus_type === 'DOBLE_PISO' ? `Piso ${floor}` : 'Piso único',
        totalSeats: floorSeats.length,
        availableSeats: floorSeats.filter((s) => s.status === 'DISPONIBLE').length,
        rows: buildFloorDeckRows(floorSeats),
      }
    })
  })

  function recomputeCounters(current: TripSeatMapResponse) {
    let available = 0
    let blocked = 0
    let reserved = 0
    let sold = 0
    for (const s of current.seats) {
      if (s.status === 'DISPONIBLE') available += 1
      else if (s.status === 'BLOQUEADO') blocked += 1
      else if (s.status === 'RESERVADO') reserved += 1
      else if (s.status === 'VENDIDO') sold += 1
    }
    current.available_seats = available
    current.blocked_seats = blocked
    current.reserved_seats = reserved
    current.sold_seats = sold
    onSeatCountersChanged?.(current.trip_id, {
      total_seats: current.total_seats,
      available_seats: available,
      blocked_seats: blocked,
      reserved_seats: reserved,
      sold_seats: sold,
    })
  }

  async function loadTripSeats(tripId: number) {
    isLoading.value = true
    errorMessage.value = null
    seatMap.value = null
    try {
      seatMap.value = await getTripSeats(tripId)
    } catch (err: unknown) {
      const apiErr = err as ApiError | undefined
      errorMessage.value =
        apiErr?.message || 'No se pudo cargar el inventario de asientos del turno'
    } finally {
      isLoading.value = false
    }
  }

  async function blockSeat(seatNumber: number, reason: string): Promise<boolean> {
    if (!seatMap.value || activeSeatActionNumber.value !== null) return false
    errorMessage.value = null

    const reasonErr = getSeatBlockReasonError(reason)
    if (reasonErr) {
      errorMessage.value = reasonErr
      return false
    }
    if (nonBlockedCount.value <= MIN_ASIENTOS_NO_BLOQUEADOS) {
      errorMessage.value = `El turno debe mantener al menos ${MIN_ASIENTOS_NO_BLOQUEADOS} asientos no bloqueados`
      return false
    }

    activeSeatActionNumber.value = seatNumber
    try {
      const updated = await blockTripSeat(seatMap.value.trip_id, seatNumber, reason.trim())
      const idx = seatMap.value.seats.findIndex((s) => s.seat_number === seatNumber)
      if (idx !== -1) {
        seatMap.value.seats[idx] = updated
      }
      recomputeCounters(seatMap.value)
      return true
    } catch (err: unknown) {
      const apiErr = err as ApiError | undefined
      errorMessage.value = apiErr?.message || 'No se pudo bloquear el asiento del turno'
      return false
    } finally {
      activeSeatActionNumber.value = null
    }
  }

  async function unblockSeat(seatNumber: number): Promise<boolean> {
    if (!seatMap.value || activeSeatActionNumber.value !== null) return false
    errorMessage.value = null
    activeSeatActionNumber.value = seatNumber
    try {
      const updated = await unblockTripSeat(seatMap.value.trip_id, seatNumber)
      const idx = seatMap.value.seats.findIndex((s) => s.seat_number === seatNumber)
      if (idx !== -1) {
        seatMap.value.seats[idx] = updated
      }
      recomputeCounters(seatMap.value)
      return true
    } catch (err: unknown) {
      const apiErr = err as ApiError | undefined
      errorMessage.value = apiErr?.message || 'No se pudo desbloquear el asiento del turno'
      return false
    } finally {
      activeSeatActionNumber.value = null
    }
  }

  function clearSeatError() {
    errorMessage.value = null
  }

  return {
    seatMap,
    isLoading,
    activeSeatActionNumber,
    errorMessage,
    nonBlockedCount,
    isAtMinimumNonBlocked,
    floorDecks,
    loadTripSeats,
    blockSeat,
    unblockSeat,
    clearSeatError,
  }
}
