import { ref } from 'vue'
import { defineStore } from 'pinia'
import type { ApiError } from '@/services/api-client'
import {
  assignDirectBatch,
  assignManualBus,
  cancelTrip,
  cancelTripsBatch,
  createExtraTrip,
  createFrequency,
  generateTrips,
  getAffectedTrips,
  getFrequencies,
  getTrips,
  interruptTrip,
  linkTripPair,
  replaceTripBus,
  resolveAffectedTrip,
  resolveAffectedTripsBatch,
  unassignTripBus,
  unlinkTripPair,
  updateFrequency,
  updateFrequencyStatus,
  updateTrip,
  type AffectedTripBatchResolvePayload,
  type AffectedTripBatchResolveResponse,
  type AffectedTripFilters,
  type AffectedTripResolvePayload,
  type FrequencyFilters,
  type FrequencyItem,
  type FrequencyPayload,
  type TripBatchAssignmentResponse,
  type TripBatchCancelPayload,
  type TripBatchCancelResponse,
  type TripBusAssignManualPayload,
  type TripBusBatchDirectPayload,
  type TripBusReplacePayload,
  type TripCancelPayload,
  type TripCreateExtraPayload,
  type TripFilters,
  type TripGeneratePayload,
  type TripGenerateSummaryResponse,
  type TripInterruptPayload,
  type TripItem,
  type TripUpdatePayload,
} from '@/services/turnos.service'

export const useTurnosStore = defineStore('turnos', () => {
  const frequencies = ref<FrequencyItem[]>([])
  const frequenciesTotal = ref(0)
  const trips = ref<TripItem[]>([])
  const tripsTotal = ref(0)
  const affectedTrips = ref<TripItem[]>([])
  const affectedTotal = ref(0)

  const isCooperativeInactive = ref(false)
  const isLoadingFrequencies = ref(false)
  const isLoadingTrips = ref(false)
  const isLoadingAffected = ref(false)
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

  function checkCooperativeInactiveError(err: unknown): boolean {
    const apiErr = err as ApiError | undefined
    if (
      apiErr?.status === 403 &&
      typeof apiErr.detail === 'object' &&
      apiErr.detail !== null &&
      (apiErr.detail as { code?: string }).code === 'COOPERATIVA_ASIGNADA_INACTIVA'
    ) {
      isCooperativeInactive.value = true
      return true
    }
    return false
  }

  function clearFeedback() {
    feedbackMessage.value = null
  }

  function clearError() {
    error.value = null
  }

  function upsertTripInState(updated: TripItem) {
    const idx = trips.value.findIndex((t) => t.id === updated.id)
    if (idx !== -1) {
      trips.value[idx] = updated
    } else {
      trips.value = [...trips.value, updated].sort((a, b) =>
        a.departure_at.localeCompare(b.departure_at),
      )
      tripsTotal.value = trips.value.length
    }
    const affIdx = affectedTrips.value.findIndex((t) => t.id === updated.id)
    if (updated.effective_status === 'PENDIENTE_REPROGRAMACION') {
      if (affIdx !== -1) {
        affectedTrips.value[affIdx] = updated
      } else {
        affectedTrips.value = [...affectedTrips.value, updated]
        affectedTotal.value = affectedTrips.value.length
      }
    } else if (affIdx !== -1) {
      affectedTrips.value = affectedTrips.value.filter((t) => t.id !== updated.id)
      affectedTotal.value = affectedTrips.value.length
    }
  }

  // ------------------------------------------------------------------
  // Frequencies
  // ------------------------------------------------------------------
  async function fetchFrequencies(filters: FrequencyFilters = {}) {
    isLoadingFrequencies.value = true
    error.value = null
    try {
      const res = await getFrequencies(filters)
      if (res.cooperativa_is_active !== undefined) {
        isCooperativeInactive.value = !res.cooperativa_is_active
      }
      frequencies.value = res.items
      frequenciesTotal.value = res.total
    } catch (err: unknown) {
      if (!checkCooperativeInactiveError(err)) {
        error.value = extractErrorMessage(err, 'No se pudieron cargar las frecuencias')
      }
    } finally {
      isLoadingFrequencies.value = false
    }
  }

  async function addFrequency(payload: FrequencyPayload): Promise<FrequencyItem> {
    const created = await createFrequency(payload)
    frequencies.value = [created, ...frequencies.value]
    frequenciesTotal.value = frequencies.value.length
    feedbackMessage.value = 'Frecuencia registrada exitosamente'
    return created
  }

  async function editFrequency(
    frequencyId: number,
    payload: FrequencyPayload,
  ): Promise<FrequencyItem> {
    const updated = await updateFrequency(frequencyId, payload)
    const idx = frequencies.value.findIndex((f) => f.id === frequencyId)
    if (idx !== -1) {
      frequencies.value[idx] = updated
    }
    feedbackMessage.value = 'Frecuencia actualizada exitosamente'
    return updated
  }

  async function toggleFrequencyStatus(
    frequencyId: number,
    isActive: boolean,
  ): Promise<FrequencyItem> {
    const updated = await updateFrequencyStatus(frequencyId, isActive)
    const idx = frequencies.value.findIndex((f) => f.id === frequencyId)
    if (idx !== -1) {
      frequencies.value[idx] = updated
    }
    feedbackMessage.value = isActive
      ? 'Frecuencia activada exitosamente'
      : 'Frecuencia desactivada (los turnos ya generados se conservan)'
    return updated
  }

  // ------------------------------------------------------------------
  // Trips & Generation
  // ------------------------------------------------------------------
  async function fetchTrips(filters: TripFilters = {}) {
    isLoadingTrips.value = true
    error.value = null
    try {
      const res = await getTrips(filters)
      if (res.cooperativa_is_active !== undefined) {
        isCooperativeInactive.value = !res.cooperativa_is_active
      }
      trips.value = res.items
      tripsTotal.value = res.total
    } catch (err: unknown) {
      if (!checkCooperativeInactiveError(err)) {
        error.value = extractErrorMessage(err, 'No se pudieron cargar los turnos')
      }
    } finally {
      isLoadingTrips.value = false
    }
  }

  async function runGenerateTrips(
    payload: TripGeneratePayload,
  ): Promise<TripGenerateSummaryResponse> {
    const summary = await generateTrips(payload)
    feedbackMessage.value = `Generación completada: ${summary.created_count} turno(s) creado(s), ${summary.skipped_count} omitido(s)`
    return summary
  }

  async function addExtraTrip(payload: TripCreateExtraPayload): Promise<TripItem> {
    const created = await createExtraTrip(payload)
    upsertTripInState(created)
    feedbackMessage.value = 'Turno extra registrado exitosamente'
    return created
  }

  async function editTrip(tripId: number, payload: TripUpdatePayload): Promise<TripItem> {
    const updated = await updateTrip(tripId, payload)
    upsertTripInState(updated)
    feedbackMessage.value = 'Turno actualizado exitosamente'
    return updated
  }

  // ------------------------------------------------------------------
  // Bus Assignment, Pairs & Seats sync
  // ------------------------------------------------------------------
  async function assignBusToTrip(
    tripId: number,
    payload: TripBusAssignManualPayload,
  ): Promise<TripItem> {
    const updated = await assignManualBus(tripId, payload)
    upsertTripInState(updated)
    feedbackMessage.value = `Bus #${updated.bus_number} asignado al turno exitosamente`
    return updated
  }

  async function assignBusDirectBatch(
    payload: TripBusBatchDirectPayload,
  ): Promise<TripBatchAssignmentResponse> {
    const res = await assignDirectBatch(payload)
    feedbackMessage.value = `Asignación directa en lote: ${res.assigned_count} asignado(s), ${res.unassigned_count} sin asignar`
    return res
  }

  async function replaceBusOnTrip(
    tripId: number,
    payload: TripBusReplacePayload,
  ): Promise<TripItem> {
    const updated = await replaceTripBus(tripId, payload)
    upsertTripInState(updated)
    feedbackMessage.value = `Bus reemplazado por unidad #${updated.bus_number}`
    return updated
  }

  async function unassignBusFromTrip(tripId: number): Promise<TripItem> {
    const updated = await unassignTripBus(tripId)
    upsertTripInState(updated)
    feedbackMessage.value = 'Bus desasignado del turno'
    return updated
  }

  async function pairTrips(tripId: number, returnTripId: number): Promise<TripItem> {
    const updated = await linkTripPair(tripId, returnTripId)
    upsertTripInState(updated)
    const pairIdx = trips.value.findIndex((t) => t.id === returnTripId)
    if (pairIdx !== -1 && trips.value[pairIdx]) {
      trips.value[pairIdx] = { ...trips.value[pairIdx], paired_trip_id: tripId }
    }
    feedbackMessage.value = 'Turnos de ida y vuelta enlazados exitosamente'
    return updated
  }

  async function unpairTrips(tripId: number): Promise<TripItem> {
    const existing = trips.value.find((t) => t.id === tripId)
    const oldPairId = existing?.paired_trip_id ?? null
    const updated = await unlinkTripPair(tripId)
    upsertTripInState(updated)
    if (oldPairId !== null) {
      const pairIdx = trips.value.findIndex((t) => t.id === oldPairId)
      if (pairIdx !== -1 && trips.value[pairIdx]) {
        trips.value[pairIdx] = { ...trips.value[pairIdx], paired_trip_id: null }
      }
    }
    feedbackMessage.value = 'Enlace de turno par eliminado'
    return updated
  }

  function syncTripSeatCounts(
    tripId: number,
    counts: { available_seats: number; blocked_seats: number },
  ) {
    const idx = trips.value.findIndex((t) => t.id === tripId)
    if (idx !== -1 && trips.value[idx]) {
      trips.value[idx] = {
        ...trips.value[idx],
        available_seats: counts.available_seats,
        blocked_seats: counts.blocked_seats,
      }
    }
  }

  // ------------------------------------------------------------------
  // Lifecycle & Affected Trips
  // ------------------------------------------------------------------
  async function cancelSingleTrip(tripId: number, payload: TripCancelPayload): Promise<TripItem> {
    const updated = await cancelTrip(tripId, payload)
    upsertTripInState(updated)
    feedbackMessage.value = 'Turno cancelado exitosamente'
    return updated
  }

  async function cancelMultipleTrips(
    payload: TripBatchCancelPayload,
  ): Promise<TripBatchCancelResponse> {
    const res = await cancelTripsBatch(payload)
    feedbackMessage.value = `Cancelación en lote: ${res.cancelled_count} cancelado(s), ${res.rejected_count} rechazado(s)`
    return res
  }

  async function markTripInterrupted(
    tripId: number,
    payload: TripInterruptPayload,
  ): Promise<TripItem> {
    const updated = await interruptTrip(tripId, payload)
    upsertTripInState(updated)
    feedbackMessage.value = 'Interrupción del turno registrada'
    return updated
  }

  async function fetchAffectedTrips(filters: AffectedTripFilters = {}) {
    isLoadingAffected.value = true
    error.value = null
    try {
      const res = await getAffectedTrips(filters)
      if (res.cooperativa_is_active !== undefined) {
        isCooperativeInactive.value = !res.cooperativa_is_active
      }
      affectedTrips.value = res.items
      affectedTotal.value = res.total
    } catch (err: unknown) {
      if (!checkCooperativeInactiveError(err)) {
        error.value = extractErrorMessage(err, 'No se pudieron cargar los turnos afectados')
      }
    } finally {
      isLoadingAffected.value = false
    }
  }

  async function resolveSingleAffectedTrip(
    tripId: number,
    payload: AffectedTripResolvePayload,
  ): Promise<TripItem> {
    const updated = await resolveAffectedTrip(tripId, payload)
    upsertTripInState(updated)
    feedbackMessage.value = 'Turno afectado resuelto exitosamente'
    return updated
  }

  async function resolveMultipleAffectedTrips(
    payload: AffectedTripBatchResolvePayload,
  ): Promise<AffectedTripBatchResolveResponse> {
    const res = await resolveAffectedTripsBatch(payload)
    feedbackMessage.value = `Resolución en lote: ${res.resolved_count} resuelto(s), ${res.rejected_count} rechazado(s)`
    return res
  }

  return {
    frequencies,
    frequenciesTotal,
    trips,
    tripsTotal,
    affectedTrips,
    affectedTotal,
    isCooperativeInactive,
    isLoadingFrequencies,
    isLoadingTrips,
    isLoadingAffected,
    error,
    feedbackMessage,
    clearFeedback,
    clearError,
    fetchFrequencies,
    addFrequency,
    editFrequency,
    toggleFrequencyStatus,
    fetchTrips,
    runGenerateTrips,
    addExtraTrip,
    editTrip,
    assignBusToTrip,
    assignBusDirectBatch,
    replaceBusOnTrip,
    unassignBusFromTrip,
    pairTrips,
    unpairTrips,
    syncTripSeatCounts,
    cancelSingleTrip,
    cancelMultipleTrips,
    markTripInterrupted,
    fetchAffectedTrips,
    resolveSingleAffectedTrip,
    resolveMultipleAffectedTrips,
  }
})
