import { computed, ref, watch } from 'vue'
import {
  getAdjustmentPercentageError,
  getPriceReasonError,
  sanitizePositivePercentageInput,
} from '@/lib/pricing-validators'
import type { ApiError } from '@/services/api-client'
import type {
  AdjustmentConfirmResponse,
  AdjustmentPreviewResponse,
} from '@/services/precios.service'
import { usePreciosStore } from '@/stores/precios.store'

export function useBulkAdjustment(scope: 'GENERAL' | 'COOPERATIVA') {
  const store = usePreciosStore()

  const percentage = ref('')
  const reason = ref('')
  const percentageError = ref<string | null>(null)
  const reasonError = ref<string | null>(null)
  const submitError = ref<string | null>(null)

  const preview = ref<AdjustmentPreviewResponse | null>(null)
  const isPreviewLoading = ref(false)
  const isConfirming = ref(false)

  // Discard operation_id and version whenever percentage changes
  watch(percentage, () => {
    preview.value = null
    submitError.value = null
  })

  const canConfirm = computed(
    () =>
      Boolean(preview.value) &&
      Boolean(preview.value?.can_confirm) &&
      !isConfirming.value &&
      !isPreviewLoading.value,
  )

  function handlePercentageInput(raw: string) {
    percentage.value = sanitizePositivePercentageInput(raw)
    if (percentageError.value) {
      percentageError.value = getAdjustmentPercentageError(percentage.value)
    }
  }

  function resetAdjustmentState() {
    percentage.value = ''
    reason.value = ''
    percentageError.value = null
    reasonError.value = null
    submitError.value = null
    preview.value = null
    isPreviewLoading.value = false
    isConfirming.value = false
  }

  async function generatePreview(): Promise<boolean> {
    percentageError.value = getAdjustmentPercentageError(percentage.value)
    reasonError.value = getPriceReasonError(reason.value)
    submitError.value = null
    if (percentageError.value || reasonError.value) {
      preview.value = null
      return false
    }

    isPreviewLoading.value = true
    try {
      preview.value = await store.requestAdjustmentPreview(scope, {
        percentage: percentage.value.trim(),
        reason: reason.value.trim() || null,
      })
      return true
    } catch (err: unknown) {
      preview.value = null
      const apiErr = err as ApiError | undefined
      submitError.value =
        apiErr?.message || 'No se pudo generar la vista previa del ajuste porcentual'
      return false
    } finally {
      isPreviewLoading.value = false
    }
  }

  async function confirmAdjustment(): Promise<AdjustmentConfirmResponse | null> {
    if (!preview.value || !preview.value.can_confirm) {
      return null
    }
    reasonError.value = getPriceReasonError(reason.value)
    if (reasonError.value) return null

    isConfirming.value = true
    submitError.value = null
    try {
      const response = await store.applyAdjustmentConfirm(scope, {
        percentage: preview.value.percentage,
        operation_id: preview.value.operation_id,
        version: preview.value.version,
        reason: reason.value.trim() || null,
      })
      return response
    } catch (err: unknown) {
      const apiErr = err as ApiError | undefined
      if (apiErr?.status === 409) {
        // Stale preview or duplicate operation -> discard token and request fresh preview
        preview.value = null
      }
      submitError.value =
        apiErr?.message || 'No se pudo aplicar el ajuste porcentual masivo'
      return null
    } finally {
      isConfirming.value = false
    }
  }

  return {
    percentage,
    reason,
    percentageError,
    reasonError,
    submitError,
    preview,
    isPreviewLoading,
    isConfirming,
    canConfirm,
    handlePercentageInput,
    resetAdjustmentState,
    generatePreview,
    confirmAdjustment,
  }
}
