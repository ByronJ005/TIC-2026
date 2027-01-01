import { computed, ref } from 'vue'
import { storeToRefs } from 'pinia'
import type { ReservationStatus } from '@/services/reservas.service'
import { useReservasStore } from '@/stores/reservas.store'

export type HistoryStatusFilter = 'ALL' | ReservationStatus

export function useReservationHistory() {
  const store = useReservasStore()
  const { myReservations, isLoadingHistory, historyError } = storeToRefs(store)

  const statusFilter = ref<HistoryStatusFilter>('ALL')

  const filteredReservations = computed(() => {
    if (statusFilter.value === 'ALL') {
      return myReservations.value
    }
    return myReservations.value.filter((r) => r.status === statusFilter.value)
  })

  const activeSeatCount = computed(() =>
    myReservations.value
      .filter((r) => r.status === 'RESERVADA' || r.status === 'CONFIRMADA')
      .reduce((sum, r) => sum + r.seat_count, 0),
  )

  const activeReservedTotal = computed(() =>
    myReservations.value
      .filter((r) => r.status === 'RESERVADA')
      .reduce((sum, r) => sum + Number(r.total_amount), 0),
  )

  return {
    myReservations,
    filteredReservations,
    statusFilter,
    activeSeatCount,
    activeReservedTotal,
    isLoadingHistory,
    historyError,
    loadMyReservations: store.loadMyReservations,
  }
}
