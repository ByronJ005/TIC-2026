import { ref } from 'vue'
import type { ApiError } from '@/services/api-client'

export function useTurnosAction() {
  const busy = ref(false)
  const error = ref<string | null>(null)

  async function run(action: () => Promise<void>) {
    if (busy.value) return
    busy.value = true
    error.value = null
    try {
      await action()
    } catch (cause) {
      const apiError = cause as Partial<ApiError> | null
      error.value = apiError?.message || 'No se pudo completar la operación'
    } finally {
      busy.value = false
    }
  }

  return { busy, error, run }
}
