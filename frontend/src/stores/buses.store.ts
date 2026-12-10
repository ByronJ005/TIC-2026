import { ref } from 'vue'
import { defineStore } from 'pinia'
import type { BusStatus } from '@/lib/bus-validators'
import type { ApiError } from '@/services/api-client'
import {
  createBus,
  createBusesBatch,
  emergencyDeactivateBus,
  getBusDeactivationImpact,
  getBuses,
  updateBus,
  updateBusStatus,
  type BusBatchCreatedResponse,
  type BusBatchPayload,
  type BusCreatePayload,
  type BusDeactivationImpactResponse,
  type BusEmergencyDeactivationPayload,
  type BusEmergencyDeactivationResponse,
  type BusItem,
  type BusListFilters,
  type BusUpdatePayload,
} from '@/services/buses.service'

export const useBusesStore = defineStore('buses', () => {
  const buses = ref<BusItem[]>([])
  const total = ref(0)
  const isCooperativeInactive = ref(false)
  const isLoading = ref(false)
  const error = ref<string | null>(null)
  const feedbackMessage = ref<string | null>(null)

  function extractErrorMessage(err: unknown, fallback: string): string {
    const apiErr = err as ApiError | undefined
    if (apiErr?.detail && typeof apiErr.detail === 'object' && 'message' in apiErr.detail) {
      const msg = (apiErr.detail as { message?: string }).message
      if (msg) return msg
    }
    if (apiErr?.message) return apiErr.message
    if (err instanceof Error) return err.message
    return fallback
  }

  function clearFeedback() {
    feedbackMessage.value = null
  }

  function clearError() {
    error.value = null
  }

  function sortBuses(list: BusItem[]): BusItem[] {
    return [...list].sort((a, b) => a.bus_number - b.bus_number || a.id - b.id)
  }

  async function fetchBuses(filters: BusListFilters = {}) {
    isLoading.value = true
    error.value = null
    try {
      const response = await getBuses(filters)
      isCooperativeInactive.value = !response.cooperativa_is_active
      buses.value = response.cooperativa_is_active ? response.items : []
      total.value = response.cooperativa_is_active ? response.total : 0
    } catch (err: unknown) {
      const apiErr = err as ApiError | undefined
      if (
        apiErr?.status === 403 &&
        typeof apiErr.detail === 'object' &&
        apiErr.detail !== null &&
        (apiErr.detail as { code?: string }).code === 'COOPERATIVA_ASIGNADA_INACTIVA'
      ) {
        isCooperativeInactive.value = true
        buses.value = []
        total.value = 0
      } else {
        error.value = extractErrorMessage(err, 'No se pudieron cargar los buses de la cooperativa')
      }
    } finally {
      isLoading.value = false
    }
  }

  async function addBus(payload: BusCreatePayload): Promise<BusItem> {
    const created = await createBus(payload)
    buses.value = sortBuses([...buses.value, created])
    total.value += 1
    feedbackMessage.value = 'Bus registrado exitosamente'
    return created
  }

  async function addBusesBatch(payload: BusBatchPayload): Promise<BusBatchCreatedResponse> {
    const response = await createBusesBatch(payload)
    buses.value = sortBuses([...buses.value, ...response.items])
    total.value += response.created_count
    feedbackMessage.value =
      response.created_count === 1
        ? 'Lote de 1 bus registrado exitosamente'
        : `Lote de ${response.created_count} buses registrado exitosamente`
    return response
  }

  async function editBus(busId: number, payload: BusUpdatePayload): Promise<BusItem> {
    const updated = await updateBus(busId, payload)
    const idx = buses.value.findIndex((b) => b.id === busId)
    if (idx !== -1) {
      const copy = [...buses.value]
      copy[idx] = updated
      buses.value = sortBuses(copy)
    }
    feedbackMessage.value = 'Bus actualizado exitosamente'
    return updated
  }

  async function changeStatus(
    busId: number,
    targetStatus: BusStatus,
    previousStatus: BusStatus,
  ): Promise<BusItem> {
    const updated = await updateBusStatus(busId, { status: targetStatus })
    const idx = buses.value.findIndex((b) => b.id === busId)
    if (idx !== -1) {
      buses.value[idx] = updated
    }
    if (targetStatus === 'INACTIVO') {
      feedbackMessage.value = 'Bus desactivado exitosamente'
    } else if (previousStatus === 'INACTIVO') {
      feedbackMessage.value = 'Bus reactivado exitosamente'
    } else {
      feedbackMessage.value = 'Estado operativo del bus actualizado exitosamente'
    }
    return updated
  }

  async function fetchDeactivationImpact(
    busId: number,
  ): Promise<BusDeactivationImpactResponse> {
    return getBusDeactivationImpact(busId)
  }

  async function executeEmergencyDeactivation(
    busId: number,
    payload: BusEmergencyDeactivationPayload,
  ): Promise<BusEmergencyDeactivationResponse> {
    const res = await emergencyDeactivateBus(busId, payload)
    const idx = buses.value.findIndex((b) => b.id === busId)
    if (idx !== -1 && buses.value[idx]) {
      buses.value[idx] = {
        ...buses.value[idx],
        status: res.new_bus_status,
      }
    }
    feedbackMessage.value = `Baja de emergencia ejecutada para el bus #${res.bus_number}`
    return res
  }

  function syncBusActiveSeats(busId: number, activeSeatsCount: number) {
    const idx = buses.value.findIndex((b) => b.id === busId)
    if (idx !== -1 && buses.value[idx]) {
      buses.value[idx] = {
        ...buses.value[idx],
        active_seats_count: activeSeatsCount,
      }
    }
  }

  return {
    buses,
    total,
    isCooperativeInactive,
    isLoading,
    error,
    feedbackMessage,
    clearFeedback,
    clearError,
    fetchBuses,
    addBus,
    addBusesBatch,
    editBus,
    changeStatus,
    fetchDeactivationImpact,
    executeEmergencyDeactivation,
    syncBusActiveSeats,
  }
})
