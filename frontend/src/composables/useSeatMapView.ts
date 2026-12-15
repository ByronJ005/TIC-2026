import { computed } from 'vue'
import { storeToRefs } from 'pinia'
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
  const { selectedTripForSeats, seatMap, isLoadingSeatMap, seatMapError } = storeToRefs(store)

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

  return {
    selectedTripForSeats,
    seatMap,
    floorDecks,
    isLoadingSeatMap,
    seatMapError,
    openTripSeatMap: store.openTripSeatMap,
    backToDepartures: store.backToDepartures,
  }
}
