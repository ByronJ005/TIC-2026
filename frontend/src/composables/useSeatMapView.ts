import { computed } from 'vue'
import { storeToRefs } from 'pinia'
import { useSeatMapStream } from '@/composables/useSeatMapStream'
import { buildFloorDeckRows, type SeatDeckRow } from '@/lib/bus-validators'
import type { PublicTripSeatItem } from '@/services/catalogo.service'
import { useReservasStore } from '@/stores/reservas.store'

export interface PublicFloorDeckGroup {
  floor: number
  label: string
  totalSeats: number
  availableSeats: number
  rows: SeatDeckRow<PublicTripSeatItem>[]
}

export function useSeatMapView() {
  const store = useReservasStore()
  const {
    selectedTripForSeats,
    seatMap,
    isLoadingSeatMap,
    seatMapError,
    selectedSeatNumbers,
    seatSelectionNotice,
  } = storeToRefs(store)

  const activeTripId = computed(() => selectedTripForSeats.value?.id ?? null)

  const { isConnected: isStreamConnected } = useSeatMapStream(
    activeTripId,
    (updates) => {
      store.applyLiveSeatUpdates(updates)
    },
    () => {
      void store.refreshCurrentSeatMap()
    },
  )

  const floorDecks = computed<PublicFloorDeckGroup[]>(() => {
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

  const canContinueToOccupants = computed(
    () =>
      selectedSeatNumbers.value.length > 0 &&
      selectedTripForSeats.value?.effective_price !== null &&
      selectedTripForSeats.value?.effective_price !== undefined,
  )

  return {
    selectedTripForSeats,
    seatMap,
    floorDecks,
    isLoadingSeatMap,
    seatMapError,
    selectedSeatNumbers,
    seatSelectionNotice,
    isStreamConnected,
    canContinueToOccupants,
    openTripSeatMap: store.openTripSeatMap,
    toggleSeatSelection: store.toggleSeatSelection,
    goToOccupantsStep: store.goToOccupantsStep,
    backToDepartures: store.backToDepartures,
  }
}
