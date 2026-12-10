import { ref } from 'vue'
import { getTrips, type TripItem } from '@/services/turnos.service'

export function useTripPairCandidates() {
  const items = ref<TripItem[]>([])
  async function load() {
    const { items: candidates } = await getTrips({ all_dates: true })
    items.value = candidates.filter(
      (item) => item.effective_status === 'PENDIENTE_BUS' || item.effective_status === 'PROGRAMADO',
    )
  }
  return { items, load }
}
