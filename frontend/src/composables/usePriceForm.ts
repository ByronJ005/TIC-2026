import { reactive, ref } from 'vue'
import {
  getFixedPriceError,
  getPriceReasonError,
  sanitizePriceInput,
} from '@/lib/pricing-validators'
import type { PriceFixedPayload, RoutePriceItem } from '@/services/precios.service'

export function usePriceForm() {
  const price = ref('')
  const reason = ref('')
  const errors = reactive<{ price: string | null; reason: string | null }>({
    price: null,
    reason: null,
  })

  function resetForm(routeItem?: RoutePriceItem | null) {
    if (routeItem && routeItem.current_price !== null && routeItem.current_price !== undefined) {
      const num = Number(routeItem.current_price)
      price.value = Number.isFinite(num) ? num.toFixed(2) : String(routeItem.current_price)
    } else {
      price.value = ''
    }
    reason.value = ''
    errors.price = null
    errors.reason = null
  }

  function handlePriceInput(raw: string) {
    price.value = sanitizePriceInput(raw)
    if (errors.price) {
      errors.price = getFixedPriceError(price.value)
    }
  }

  function validateField(field: 'price' | 'reason'): boolean {
    if (field === 'price') {
      errors.price = getFixedPriceError(price.value)
      return errors.price === null
    }
    errors.reason = getPriceReasonError(reason.value)
    return errors.reason === null
  }

  function validateAll(): boolean {
    const pOk = validateField('price')
    const rOk = validateField('reason')
    return pOk && rOk
  }

  function buildPayload(): PriceFixedPayload {
    const trimmedReason = reason.value.trim()
    return {
      price: price.value.trim(),
      reason: trimmedReason ? trimmedReason : null,
    }
  }

  return {
    price,
    reason,
    errors,
    resetForm,
    handlePriceInput,
    validateField,
    validateAll,
    buildPayload,
  }
}
