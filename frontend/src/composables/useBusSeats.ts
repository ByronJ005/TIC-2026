import { computed, ref } from 'vue'
import {
  buildFloorDeckRows,
  ERROR_MIN_ACTIVE_SEATS,
  MIN_ACTIVE_SEATS,
  type SeatDeckRow,
} from '@/lib/bus-validators'
import type { ApiError } from '@/services/api-client'
import {
  getBusSeats,
  updateBusSeatStatus,
  type BusSeatItem,
  type BusSeatMapResponse,
} from '@/services/buses.service'

export interface FloorDeckGroup {
  floor: number
  label: string
  totalSeats: number
  activeSeats: number
  rows: SeatDeckRow<BusSeatItem>[]
}

export function useBusSeats(
  onActiveCountChanged?: (busId: number, activeSeatsCount: number) => void,
) {
  const seatMap = ref<BusSeatMapResponse | null>(null)
  const isLoading = ref(false)
  const togglingSeatNumber = ref<number | null>(null)
  const errorMessage = ref<string | null>(null)

  const activeSeatsCount = computed(() => {
    if (!seatMap.value) return 0
    return seatMap.value.seats.filter((s) => s.is_active).length
  })

  const minActiveSeats = computed(() => seatMap.value?.min_active_seats ?? MIN_ACTIVE_SEATS)

  const isAtMinimumActiveSeats = computed(
    () => activeSeatsCount.value <= minActiveSeats.value,
  )

  const floorDecks = computed<FloorDeckGroup[]>(() => {
    if (!seatMap.value) return []
    const floors = seatMap.value.bus_type === 'DOBLE_PISO' ? [1, 2] : [1]
    return floors.map((floor) => {
      const floorSeats = seatMap.value!.seats.filter((s) => s.floor === floor)
      return {
        floor,
        label:
          seatMap.value!.bus_type === 'DOBLE_PISO' ? `Piso ${floor}` : 'Piso único',
        totalSeats: floorSeats.length,
        activeSeats: floorSeats.filter((s) => s.is_active).length,
        rows: buildFloorDeckRows(floorSeats),
      }
    })
  })

  async function loadSeats(busId: number) {
    isLoading.value = true
    errorMessage.value = null
    seatMap.value = null
    try {
      seatMap.value = await getBusSeats(busId)
    } catch (err: unknown) {
      const apiErr = err as ApiError | undefined
      errorMessage.value = apiErr?.message || 'No se pudo cargar el croquis de asientos'
    } finally {
      isLoading.value = false
    }
  }

  async function toggleSeat(seat: BusSeatItem): Promise<boolean> {
    if (!seatMap.value || togglingSeatNumber.value !== null) return false
    errorMessage.value = null

    const nextActive = !seat.is_active
    if (!nextActive && activeSeatsCount.value <= minActiveSeats.value) {
      errorMessage.value = ERROR_MIN_ACTIVE_SEATS
      return false
    }

    togglingSeatNumber.value = seat.seat_number
    try {
      const updated = await updateBusSeatStatus(seatMap.value.bus_id, seat.seat_number, {
        is_active: nextActive,
      })
      const idx = seatMap.value.seats.findIndex((s) => s.seat_number === seat.seat_number)
      if (idx !== -1) {
        seatMap.value.seats[idx] = updated
      }
      const nextCount = seatMap.value.seats.filter((s) => s.is_active).length
      seatMap.value.active_seats_count = nextCount
      onActiveCountChanged?.(seatMap.value.bus_id, nextCount)
      return true
    } catch (err: unknown) {
      const apiErr = err as ApiError | undefined
      errorMessage.value = apiErr?.message || 'No se pudo actualizar el estado del asiento'
      return false
    } finally {
      togglingSeatNumber.value = null
    }
  }

  function clearSeatError() {
    errorMessage.value = null
  }

  return {
    seatMap,
    isLoading,
    togglingSeatNumber,
    errorMessage,
    activeSeatsCount,
    minActiveSeats,
    isAtMinimumActiveSeats,
    floorDecks,
    loadSeats,
    toggleSeat,
    clearSeatError,
  }
}
