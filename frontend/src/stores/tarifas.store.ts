import { ref } from 'vue'
import { defineStore } from 'pinia'
import type { ApiError } from '@/services/api-client'
import {
  createCooperativaFare,
  getCooperativaFares,
  updateCooperativaFare,
  updateCooperativaFareStatus,
  type CooperativaFare,
  type CooperativaFarePayload,
} from '@/services/tarifas.service'

export const useTarifasStore = defineStore('tarifas', () => {
  const fares = ref<CooperativaFare[]>([])
  const isLoading = ref(false)
  const error = ref<string | null>(null)
  const feedbackMessage = ref<string | null>(null)

  function extractErrorMessage(err: unknown, fallback: string): string {
    const apiErr = err as ApiError | undefined
    if (apiErr?.message) return apiErr.message
    if (err instanceof Error) return err.message
    return fallback
  }

  function clearFeedback() {
    feedbackMessage.value = null
  }

  async function fetchFares() {
    isLoading.value = true
    error.value = null
    try {
      fares.value = await getCooperativaFares()
    } catch (err: unknown) {
      error.value = extractErrorMessage(err, 'No se pudieron cargar las tarifas de la cooperativa')
    } finally {
      isLoading.value = false
    }
  }

  async function createFare(payload: CooperativaFarePayload): Promise<CooperativaFare> {
    const created = await createCooperativaFare(payload)
    fares.value = [created, ...fares.value]
    feedbackMessage.value = 'Tarifa registrada exitosamente'
    return created
  }

  async function updateFare(
    fareId: number,
    payload: CooperativaFarePayload,
  ): Promise<CooperativaFare> {
    const updated = await updateCooperativaFare(fareId, payload)
    const idx = fares.value.findIndex((f) => f.id === fareId)
    if (idx !== -1) {
      fares.value[idx] = updated
    }
    feedbackMessage.value = 'Tarifa actualizada exitosamente'
    return updated
  }

  async function toggleFareStatus(fareId: number, isActive: boolean): Promise<CooperativaFare> {
    const updated = await updateCooperativaFareStatus(fareId, isActive)
    const idx = fares.value.findIndex((f) => f.id === fareId)
    if (idx !== -1) {
      fares.value[idx] = updated
    }
    feedbackMessage.value = isActive
      ? 'Tarifa activada exitosamente'
      : 'Tarifa desactivada exitosamente'
    return updated
  }

  return {
    fares,
    isLoading,
    error,
    feedbackMessage,
    clearFeedback,
    fetchFares,
    createFare,
    updateFare,
    toggleFareStatus,
  }
})
