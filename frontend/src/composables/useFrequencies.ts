import { computed, ref, type Ref } from 'vue'
import {
  estimateIntervalDepartures,
  getEcuadorTodayIso,
  getFrequencyScheduleError,
  getFrequencyValidityError,
  getFrequencyWeekdaysError,
  type FrequencyMode,
  type FrequencyStatus,
  type ServiceCategory,
} from '@/lib/turnos-validators'
import type { FrequencyItem, FrequencyPayload } from '@/services/turnos.service'

export function useFrequencies(frequenciesSource: Ref<FrequencyItem[]>) {
  const routeFilter = ref<number | ''>('')
  const modeFilter = ref<FrequencyMode | ''>('')
  const categoryFilter = ref<ServiceCategory | ''>('')
  const statusFilter = ref<FrequencyStatus | ''>('')
  const searchQuery = ref('')

  const filteredFrequencies = computed(() => {
    const query = searchQuery.value.trim().toLowerCase()
    return frequenciesSource.value.filter((item) => {
      if (routeFilter.value !== '' && item.route_id !== Number(routeFilter.value)) {
        return false
      }
      if (modeFilter.value && item.mode !== modeFilter.value) {
        return false
      }
      if (categoryFilter.value && item.service_category !== categoryFilter.value) {
        return false
      }
      if (statusFilter.value && item.status !== statusFilter.value) {
        return false
      }
      if (query) {
        const routeText = (item.route_name ?? '').toLowerCase()
        const originText = (item.origin_name ?? '').toLowerCase()
        const destText = (item.destination_name ?? '').toLowerCase()
        if (
          !routeText.includes(query) &&
          !originText.includes(query) &&
          !destText.includes(query)
        ) {
          return false
        }
      }
      return true
    })
  })

  const summaryCounts = computed(() => {
    let total = 0
    let active = 0
    let inactive = 0
    let dailySlots = 0
    for (const freq of frequenciesSource.value) {
      total += 1
      if (freq.is_active) {
        active += 1
        dailySlots += freq.estimated_daily_departures
      } else {
        inactive += 1
      }
    }
    return { total, active, inactive, dailySlots }
  })

  function resetFilters() {
    routeFilter.value = ''
    modeFilter.value = ''
    categoryFilter.value = ''
    statusFilter.value = ''
    searchQuery.value = ''
  }

  return {
    routeFilter,
    modeFilter,
    categoryFilter,
    statusFilter,
    searchQuery,
    filteredFrequencies,
    summaryCounts,
    resetFilters,
  }
}

export function useFrequencyForm() {
  const routeId = ref<number | ''>('')
  const mode = ref<FrequencyMode>('HORA_FIJA')
  const departureTime = ref('08:00')
  const startTime = ref('06:00')
  const endTime = ref('18:00')
  const intervalMinutes = ref<number | null>(30)
  const weekdays = ref<number[]>([1, 2, 3, 4, 5, 6, 7])
  const validFrom = ref(getEcuadorTodayIso())
  const validUntil = ref('')
  const serviceCategory = ref<ServiceCategory>('NORMAL')
  const surchargeFareId = ref<number | ''>('')
  const validationError = ref<string | null>(null)

  const estimatedDailyDepartures = computed(() => {
    if (mode.value === 'HORA_FIJA') return 1
    return estimateIntervalDepartures(startTime.value, endTime.value, intervalMinutes.value)
  })

  function populateFromFrequency(freq: FrequencyItem | null) {
    validationError.value = null
    if (!freq) {
      routeId.value = ''
      mode.value = 'HORA_FIJA'
      departureTime.value = '08:00'
      startTime.value = '06:00'
      endTime.value = '18:00'
      intervalMinutes.value = 30
      weekdays.value = [1, 2, 3, 4, 5, 6, 7]
      validFrom.value = getEcuadorTodayIso()
      validUntil.value = ''
      serviceCategory.value = 'NORMAL'
      surchargeFareId.value = ''
      return
    }
    routeId.value = freq.route_id
    mode.value = freq.mode
    departureTime.value = freq.departure_time?.slice(0, 5) ?? '08:00'
    startTime.value = freq.start_time?.slice(0, 5) ?? '06:00'
    endTime.value = freq.end_time?.slice(0, 5) ?? '18:00'
    intervalMinutes.value = freq.interval_minutes ?? 30
    weekdays.value = [...freq.weekdays].sort((a, b) => a - b)
    validFrom.value = freq.valid_from
    validUntil.value = freq.valid_until ?? ''
    serviceCategory.value = freq.service_category
    surchargeFareId.value = freq.surcharge_fare_id ?? ''
  }

  function toggleWeekday(day: number) {
    if (weekdays.value.includes(day)) {
      weekdays.value = weekdays.value.filter((d) => d !== day)
    } else {
      weekdays.value = [...weekdays.value, day].sort((a, b) => a - b)
    }
  }

  function validateAndBuildPayload(isCreate: boolean): FrequencyPayload | null {
    validationError.value = null
    if (!routeId.value) {
      validationError.value = 'Debe seleccionar una ruta elegible'
      return null
    }

    const schedErr = getFrequencyScheduleError(
      mode.value,
      departureTime.value,
      startTime.value,
      endTime.value,
      intervalMinutes.value,
    )
    if (schedErr) {
      validationError.value = schedErr
      return null
    }

    const daysErr = getFrequencyWeekdaysError(weekdays.value)
    if (daysErr) {
      validationError.value = daysErr
      return null
    }

    const valErr = getFrequencyValidityError(validFrom.value, validUntil.value, isCreate)
    if (valErr) {
      validationError.value = valErr
      return null
    }

    if (serviceCategory.value === 'VIP' && surchargeFareId.value === '') {
      validationError.value = 'La categoría VIP requiere seleccionar una tarifa de recargo activa'
      return null
    }

    const effectiveSurchargeId =
      serviceCategory.value === 'VIP' && surchargeFareId.value !== ''
        ? Number(surchargeFareId.value)
        : null

    return {
      route_id: Number(routeId.value),
      mode: mode.value,
      departure_time: mode.value === 'HORA_FIJA' ? departureTime.value.slice(0, 5) : null,
      start_time: mode.value === 'INTERVALO' ? startTime.value.slice(0, 5) : null,
      end_time: mode.value === 'INTERVALO' ? endTime.value.slice(0, 5) : null,
      interval_minutes: mode.value === 'INTERVALO' ? Number(intervalMinutes.value) : null,
      weekdays: [...weekdays.value].sort((a, b) => a - b),
      valid_from: validFrom.value,
      valid_until: validUntil.value.trim() ? validUntil.value.trim() : null,
      service_category: serviceCategory.value,
      surcharge_fare_id: effectiveSurchargeId,
    }
  }

  return {
    routeId,
    mode,
    departureTime,
    startTime,
    endTime,
    intervalMinutes,
    weekdays,
    validFrom,
    validUntil,
    serviceCategory,
    surchargeFareId,
    validationError,
    estimatedDailyDepartures,
    populateFromFrequency,
    toggleWeekday,
    validateAndBuildPayload,
  }
}
