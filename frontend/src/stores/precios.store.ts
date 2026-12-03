import { ref } from 'vue'
import { defineStore } from 'pinia'
import type { ApiError } from '@/services/api-client'
import {
  confirmCooperativaAdjustment,
  confirmCooperativaRollback,
  confirmGeneralAdjustment,
  confirmGeneralRollback,
  getAdoptedGeneralRoutePriceHistory,
  getAdoptedGeneralRoutePrices,
  getCooperativaLastReversibleAdjustment,
  getCooperativaPricingContext,
  getCooperativaSpecificRoutePriceHistory,
  getCooperativaSpecificRoutePrices,
  getGeneralLastReversibleAdjustment,
  getGeneralRoutePriceHistory,
  getGeneralRoutePrices,
  getSpecificRoutePriceHistorySupervision,
  getSpecificRoutesPricesSupervision,
  previewCooperativaAdjustment,
  previewCooperativaRollback,
  previewGeneralAdjustment,
  previewGeneralRollback,
  setCooperativaSpecificRouteFixedPrice,
  setGeneralRouteFixedPrice,
  type AdjustmentConfirmPayload,
  type AdjustmentConfirmResponse,
  type AdjustmentPreviewPayload,
  type AdjustmentPreviewResponse,
  type CooperativaPricingContext,
  type CooperativaSpecificPricesGroup,
  type LastReversibleOperation,
  type PriceFixedPayload,
  type PriceHistoryResponse,
  type RollbackConfirmPayload,
  type RollbackConfirmResponse,
  type RollbackPreviewResponse,
  type RoutePriceFilters,
  type RoutePriceItem,
} from '@/services/precios.service'
import {
  getTerminalParameters,
  type NationalFare,
  type TerminalFee,
} from '@/services/parametros.service'

export const usePreciosStore = defineStore('precios', () => {
  const generalRoutes = ref<RoutePriceItem[]>([])
  const specificRoutesSupervision = ref<CooperativaSpecificPricesGroup[]>([])
  const adoptedGeneralRoutes = ref<RoutePriceItem[]>([])
  const coopSpecificRoutes = ref<RoutePriceItem[]>([])
  const nationalFares = ref<NationalFare[]>([])
  const terminalFees = ref<TerminalFee[]>([])
  const coopContext = ref<CooperativaPricingContext | null>(null)
  const isCooperativeInactive = ref(false)
  const generalLastReversible = ref<LastReversibleOperation>({ has_reversible: false })
  const coopLastReversible = ref<LastReversibleOperation>({ has_reversible: false })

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

  async function fetchTerminalParameters() {
    const res = await getTerminalParameters()
    nationalFares.value = res.national_fares
    terminalFees.value = res.terminal_fees
  }

  async function fetchGeneralPricingDashboard(filters: RoutePriceFilters = {}) {
    isLoading.value = true
    error.value = null
    try {
      const [routes, specificGroups, lastRev] = await Promise.all([
        getGeneralRoutePrices(filters),
        getSpecificRoutesPricesSupervision(),
        getGeneralLastReversibleAdjustment().catch(() => ({ has_reversible: false })),
        fetchTerminalParameters(),
      ])
      generalRoutes.value = routes
      specificRoutesSupervision.value = specificGroups
      generalLastReversible.value = lastRev ?? { has_reversible: false }
    } catch (err: unknown) {
      error.value = extractErrorMessage(err, 'No se pudieron cargar los precios generales')
    } finally {
      isLoading.value = false
    }
  }

  async function fetchCoopPricingDashboard(filters: RoutePriceFilters = {}) {
    isLoading.value = true
    error.value = null
    try {
      const ctx = await getCooperativaPricingContext()
      coopContext.value = ctx
      isCooperativeInactive.value = !ctx.cooperativa_is_active

      if (!ctx.cooperativa_is_active) {
        adoptedGeneralRoutes.value = []
        coopSpecificRoutes.value = []
        coopLastReversible.value = { has_reversible: false }
        return
      }

      const [adopted, ownRoutes, lastRev] = await Promise.all([
        getAdoptedGeneralRoutePrices(),
        getCooperativaSpecificRoutePrices(filters),
        getCooperativaLastReversibleAdjustment().catch(() => ({ has_reversible: false })),
        fetchTerminalParameters(),
      ])
      adoptedGeneralRoutes.value = adopted
      coopSpecificRoutes.value = ownRoutes
      coopLastReversible.value = lastRev ?? { has_reversible: false }
    } catch (err: unknown) {
      const apiErr = err as ApiError | undefined
      if (apiErr?.status === 403) {
        isCooperativeInactive.value = true
      } else {
        error.value = extractErrorMessage(
          err,
          'No se pudieron cargar los precios de la cooperativa',
        )
      }
    } finally {
      isLoading.value = false
    }
  }

  async function saveFixedPrice(
    scope: 'GENERAL' | 'COOPERATIVA',
    routeId: number,
    payload: PriceFixedPayload,
  ): Promise<RoutePriceItem> {
    const updated =
      scope === 'GENERAL'
        ? await setGeneralRouteFixedPrice(routeId, payload)
        : await setCooperativaSpecificRouteFixedPrice(routeId, payload)

    const targetList = scope === 'GENERAL' ? generalRoutes : coopSpecificRoutes
    const idx = targetList.value.findIndex((r) => r.id === routeId)
    if (idx !== -1) {
      targetList.value[idx] = updated
    }
    feedbackMessage.value = 'Precio actualizado exitosamente'
    return updated
  }

  async function requestAdjustmentPreview(
    scope: 'GENERAL' | 'COOPERATIVA',
    payload: AdjustmentPreviewPayload,
  ): Promise<AdjustmentPreviewResponse> {
    return scope === 'GENERAL'
      ? previewGeneralAdjustment(payload)
      : previewCooperativaAdjustment(payload)
  }

  async function applyAdjustmentConfirm(
    scope: 'GENERAL' | 'COOPERATIVA',
    payload: AdjustmentConfirmPayload,
  ): Promise<AdjustmentConfirmResponse> {
    const res =
      scope === 'GENERAL'
        ? await confirmGeneralAdjustment(payload)
        : await confirmCooperativaAdjustment(payload)
    feedbackMessage.value = res.message
    return res
  }

  async function requestRollbackPreview(
    scope: 'GENERAL' | 'COOPERATIVA',
  ): Promise<RollbackPreviewResponse> {
    return scope === 'GENERAL' ? previewGeneralRollback() : previewCooperativaRollback()
  }

  async function applyRollbackConfirm(
    scope: 'GENERAL' | 'COOPERATIVA',
    payload: RollbackConfirmPayload,
  ): Promise<RollbackConfirmResponse> {
    const res =
      scope === 'GENERAL'
        ? await confirmGeneralRollback(payload)
        : await confirmCooperativaRollback(payload)
    feedbackMessage.value = res.message
    return res
  }

  async function fetchHistory(
    mode: 'GENERAL' | 'SUPERVISION_SPECIFIC' | 'COOP_ADOPTED' | 'COOP_OWN',
    routeId: number,
  ): Promise<PriceHistoryResponse> {
    if (mode === 'GENERAL') return getGeneralRoutePriceHistory(routeId)
    if (mode === 'SUPERVISION_SPECIFIC') return getSpecificRoutePriceHistorySupervision(routeId)
    if (mode === 'COOP_ADOPTED') return getAdoptedGeneralRoutePriceHistory(routeId)
    return getCooperativaSpecificRoutePriceHistory(routeId)
  }

  return {
    generalRoutes,
    specificRoutesSupervision,
    adoptedGeneralRoutes,
    coopSpecificRoutes,
    nationalFares,
    terminalFees,
    coopContext,
    isCooperativeInactive,
    generalLastReversible,
    coopLastReversible,
    isLoading,
    error,
    feedbackMessage,
    clearFeedback,
    fetchTerminalParameters,
    fetchGeneralPricingDashboard,
    fetchCoopPricingDashboard,
    saveFixedPrice,
    requestAdjustmentPreview,
    applyAdjustmentConfirm,
    requestRollbackPreview,
    applyRollbackConfirm,
    fetchHistory,
  }
})
