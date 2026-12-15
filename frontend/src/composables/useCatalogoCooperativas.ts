import { storeToRefs } from 'pinia'
import { useReservasStore } from '@/stores/reservas.store'

export function useCatalogoCooperativas() {
  const store = useReservasStore()
  const {
    cooperatives,
    isLoadingCooperatives,
    cooperativesError,
    selectedCooperative,
    cooperativeFrequencies,
    isLoadingFrequencies,
    frequenciesError,
  } = storeToRefs(store)

  return {
    cooperatives,
    isLoadingCooperatives,
    cooperativesError,
    selectedCooperative,
    cooperativeFrequencies,
    isLoadingFrequencies,
    frequenciesError,
    loadCooperatives: store.loadCooperatives,
    openCooperativeFrequencies: store.openCooperativeFrequencies,
    closeCooperativeFrequencies: store.closeCooperativeFrequencies,
    jumpFromFrequency: store.jumpFromFrequency,
  }
}
