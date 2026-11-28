import { computed, reactive, ref, watch } from 'vue'
import {
  formatSignedFarePreview,
  getFareConditionsError,
  getFareNameError,
  getFarePercentageError,
  normalizeFareName,
  sanitizePositivePercentageInput,
  type FareAdjustmentType,
} from '@/lib/pricing-validators'
import type { CooperativaFare, CooperativaFarePayload } from '@/services/tarifas.service'

export function useCooperativaFares() {
  const name = ref('')
  const adjustmentType = ref<FareAdjustmentType>('DESCUENTO')
  const percentage = ref('')
  const requiresVerification = ref(false)
  const conditions = ref('')

  const errors = reactive<{
    name: string | null
    percentage: string | null
    conditions: string | null
  }>({
    name: null,
    percentage: null,
    conditions: null,
  })

  watch(adjustmentType, () => {
    if (errors.percentage && percentage.value) {
      errors.percentage = getFarePercentageError(adjustmentType.value, percentage.value)
    }
  })

  const signedPreviewLabel = computed(() =>
    formatSignedFarePreview(adjustmentType.value, percentage.value),
  )

  function resetForm(existing?: CooperativaFare | null) {
    if (existing) {
      name.value = existing.name
      adjustmentType.value = existing.adjustment_type
      const num = Number(existing.percentage)
      percentage.value = Number.isFinite(num)
        ? num % 1 === 0
          ? String(num)
          : num.toFixed(2)
        : String(existing.percentage)
      requiresVerification.value = Boolean(existing.requires_verification)
      conditions.value = existing.conditions || ''
    } else {
      name.value = ''
      adjustmentType.value = 'DESCUENTO'
      percentage.value = ''
      requiresVerification.value = false
      conditions.value = ''
    }
    errors.name = null
    errors.percentage = null
    errors.conditions = null
  }

  function handlePercentageInput(raw: string) {
    percentage.value = sanitizePositivePercentageInput(raw)
    if (errors.percentage) {
      errors.percentage = getFarePercentageError(adjustmentType.value, percentage.value)
    }
  }

  function validateField(field: 'name' | 'percentage' | 'conditions'): boolean {
    if (field === 'name') {
      errors.name = getFareNameError(name.value)
      return errors.name === null
    }
    if (field === 'percentage') {
      errors.percentage = getFarePercentageError(adjustmentType.value, percentage.value)
      return errors.percentage === null
    }
    errors.conditions = getFareConditionsError(conditions.value)
    return errors.conditions === null
  }

  function validateAll(): boolean {
    const nOk = validateField('name')
    const pOk = validateField('percentage')
    const cOk = validateField('conditions')
    return nOk && pOk && cOk
  }

  function buildPayload(): CooperativaFarePayload {
    const trimmedConditions = conditions.value.trim()
    return {
      name: normalizeFareName(name.value),
      adjustment_type: adjustmentType.value,
      percentage: percentage.value.trim(),
      requires_verification: requiresVerification.value,
      conditions: trimmedConditions ? trimmedConditions : null,
    }
  }

  return {
    name,
    adjustmentType,
    percentage,
    requiresVerification,
    conditions,
    errors,
    signedPreviewLabel,
    resetForm,
    handlePercentageInput,
    validateField,
    validateAll,
    buildPayload,
  }
}
