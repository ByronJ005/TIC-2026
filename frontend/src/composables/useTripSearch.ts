import { storeToRefs } from 'pinia'
import { useReservasStore } from '@/stores/reservas.store'

export function useTripSearch() {
  const store = useReservasStore()
  const {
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
  } = storeToRefs(store)

  return {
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
    loadLocalities: store.loadLocalities,
    swapOriginAndDestination: store.swapOriginAndDestination,
    executeSearch: store.executeSearch,
    openTripDetail: store.openTripDetail,
    closeTripDetail: store.closeTripDetail,
    openTripSeatMap: store.openTripSeatMap,
  }
}
