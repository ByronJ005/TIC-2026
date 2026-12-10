import { computed, ref, type Ref } from 'vue'
import {
  GENERACION_DIAS_DEFAULT,
  CIERRE_VENTA_ONLINE_MINUTOS,
  getEcuadorTodayIso,
  getGenerationDaysError,
  GENERACION_DIAS_MAX,
  parseTimeToMinutes,
  TOPE_TURNOS_POR_CORRIDA,
  type ChainedAssignmentMode,
} from '@/lib/turnos-validators'
import type {
  FrequencyItem,
  TripGeneratePayload,
  TripGenerateSummaryResponse,
} from '@/services/turnos.service'

export function useTripGeneration(frequenciesSource: Ref<FrequencyItem[]>) {
  const daysCount = ref<number>(GENERACION_DIAS_DEFAULT)
  const startDate = ref<string>(getEcuadorTodayIso())
  const selectedFrequencyIds = ref<number[]>([])
  const useAllActiveFrequencies = ref<boolean>(true)
  const chainAssignmentMode = ref<ChainedAssignmentMode | ''>('')
  const chainBusId = ref<number | ''>('')
  const validationError = ref<string | null>(null)
  const lastSummary = ref<TripGenerateSummaryResponse | null>(null)

  const activeFrequencies = computed(() =>
    frequenciesSource.value.filter((f) => f.is_active),
  )

  const effectiveTargetFrequencies = computed(() => {
    if (useAllActiveFrequencies.value) return activeFrequencies.value
    return activeFrequencies.value.filter((f) => selectedFrequencyIds.value.includes(f.id))
  })

  const estimatedCandidateSlots = computed(() => {
    if (getGenerationDaysError(daysCount.value)) return 0
    const now = new Date()
    const today = getEcuadorTodayIso(now)
    const todayCutoff = now.getTime() + CIERRE_VENTA_ONLINE_MINUTOS * 60_000
    const firstDate = startDate.value || today
    const calendarDay = new Date(`${firstDate}T00:00:00Z`)
    if (Number.isNaN(calendarDay.getTime())) return 0
    let total = 0
    for (let day = 0; day < Math.min(daysCount.value, GENERACION_DIAS_MAX); day++) {
      const date = calendarDay.toISOString().slice(0, 10)
      const weekday = calendarDay.getUTCDay() || 7
      for (const frequency of effectiveTargetFrequencies.value) {
        if (date < frequency.valid_from || (frequency.valid_until && date > frequency.valid_until) || !frequency.weekdays.includes(weekday)) continue
        if (date !== today) {
          total += frequency.estimated_daily_departures
          continue
        }
        const time = frequency.mode === 'HORA_FIJA' ? frequency.departure_time : frequency.start_time
        const firstMinute = parseTimeToMinutes(time?.slice(0, 5))
        const midnight = Date.parse(`${date}T00:00:00-05:00`)
        if (firstMinute === null) continue
        for (let slot = 0; slot < frequency.estimated_daily_departures; slot++) {
          const minute = firstMinute + slot * (frequency.interval_minutes ?? 0)
          if (midnight + minute * 60_000 > todayCutoff) total++
        }
      }
      calendarDay.setUTCDate(calendarDay.getUTCDate() + 1)
    }
    return total
  })

  const exceedsBatchCeiling = computed(
    () => estimatedCandidateSlots.value > TOPE_TURNOS_POR_CORRIDA,
  )

  function resetGenerationForm() {
    daysCount.value = GENERACION_DIAS_DEFAULT
    startDate.value = getEcuadorTodayIso()
    selectedFrequencyIds.value = []
    useAllActiveFrequencies.value = true
    chainAssignmentMode.value = ''
    chainBusId.value = ''
    validationError.value = null
    lastSummary.value = null
  }

  function toggleFrequencySelection(id: number) {
    if (selectedFrequencyIds.value.includes(id)) {
      selectedFrequencyIds.value = selectedFrequencyIds.value.filter((item) => item !== id)
    } else {
      selectedFrequencyIds.value = [...selectedFrequencyIds.value, id]
    }
  }

  function validateAndBuildPayload(): TripGeneratePayload | null {
    validationError.value = null
    const daysErr = getGenerationDaysError(Number(daysCount.value))
    if (daysErr) {
      validationError.value = daysErr
      return null
    }
    if (startDate.value && startDate.value < getEcuadorTodayIso()) {
      validationError.value = 'La fecha de inicio no puede ser anterior a hoy'
      return null
    }
    if (!useAllActiveFrequencies.value && selectedFrequencyIds.value.length === 0) {
      validationError.value = 'Seleccione al menos una frecuencia activa o marque todas'
      return null
    }
    if (effectiveTargetFrequencies.value.length === 0) {
      validationError.value = 'No hay frecuencias activas disponibles para generar turnos'
      return null
    }
    if (chainAssignmentMode.value === 'DIRECTA' && chainBusId.value === '') {
      validationError.value = 'Seleccione el bus para la asignación directa encadenada'
      return null
    }

    return {
      frequency_ids: useAllActiveFrequencies.value ? null : [...selectedFrequencyIds.value],
      start_date: startDate.value || null,
      days_count: Number(daysCount.value),
      chain_assignment_mode: chainAssignmentMode.value || null,
      chain_bus_id:
        chainAssignmentMode.value === 'DIRECTA' && chainBusId.value !== ''
          ? Number(chainBusId.value)
          : null,
    }
  }

  return {
    daysCount,
    startDate,
    selectedFrequencyIds,
    useAllActiveFrequencies,
    chainAssignmentMode,
    chainBusId,
    validationError,
    lastSummary,
    activeFrequencies,
    effectiveTargetFrequencies,
    estimatedCandidateSlots,
    exceedsBatchCeiling,
    resetGenerationForm,
    toggleFrequencySelection,
    validateAndBuildPayload,
  }
}
