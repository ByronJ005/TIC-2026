import { computed, reactive, ref, type Ref } from 'vue'
import {
  DOBLE_PISO_MAX_SEATS,
  DOBLE_PISO_MIN_SEATS,
  ESTANDAR_MAX_SEATS,
  ESTANDAR_MIN_SEATS,
  getBrandError,
  getBusNumberError,
  getFirstFloorError,
  getManufactureYearError,
  getPlateError,
  getSeatCountError,
  normalizePlate,
  type BusStatus,
  type BusType,
} from '@/lib/bus-validators'
import type { BusCreatePayload, BusItem, BusUpdatePayload } from '@/services/buses.service'

export function useBuses(busesSource: Ref<BusItem[]>) {
  const searchQuery = ref('')
  const statusFilter = ref<BusStatus | ''>('')
  const typeFilter = ref<BusType | ''>('')

  const filteredBuses = computed(() => {
    const term = searchQuery.value.trim().toUpperCase()
    return busesSource.value.filter((bus) => {
      if (statusFilter.value && bus.status !== statusFilter.value) return false
      if (typeFilter.value && bus.bus_type !== typeFilter.value) return false
      if (term) {
        const matchesNumber = String(bus.bus_number).includes(term)
        const matchesPlate = bus.plate.toUpperCase().includes(term)
        if (!matchesNumber && !matchesPlate) return false
      }
      return true
    })
  })

  const summaryCounts = computed(() => {
    let enServicio = 0
    let enReposo = 0
    let inactivo = 0
    for (const bus of busesSource.value) {
      if (bus.status === 'EN_SERVICIO') enServicio += 1
      else if (bus.status === 'EN_REPOSO') enReposo += 1
      else inactivo += 1
    }
    return {
      total: busesSource.value.length,
      enServicio,
      enReposo,
      inactivo,
    }
  })

  function resetFilters() {
    searchQuery.value = ''
    statusFilter.value = ''
    typeFilter.value = ''
  }

  return {
    searchQuery,
    statusFilter,
    typeFilter,
    filteredBuses,
    summaryCounts,
    resetFilters,
  }
}

export interface BusFormErrors {
  bus_number?: string
  plate?: string
  seat_count?: string
  first_floor_seat_count?: string
  brand?: string
  manufacture_year?: string
}

export function useBusForm() {
  const busNumber = ref<string | number>('')
  const plate = ref('')
  const busType = ref<BusType>('ESTANDAR')
  const seatCount = ref<string | number>('40')
  const firstFloorSeatCount = ref<string | number>('')
  const brand = ref('')
  const manufactureYear = ref<string | number>('')
  const isStructureLocked = ref(false)
  const errors = reactive<BusFormErrors>({})

  function clearErrors() {
    errors.bus_number = undefined
    errors.plate = undefined
    errors.seat_count = undefined
    errors.first_floor_seat_count = undefined
    errors.brand = undefined
    errors.manufacture_year = undefined
  }

  function resetForm(existing: BusItem | null = null) {
    clearErrors()
    if (existing) {
      busNumber.value = String(existing.bus_number)
      plate.value = existing.plate
      busType.value = existing.bus_type
      seatCount.value = String(existing.seat_count)
      firstFloorSeatCount.value =
        existing.first_floor_seat_count !== null ? String(existing.first_floor_seat_count) : ''
      brand.value = existing.brand ?? ''
      manufactureYear.value =
        existing.manufacture_year !== null ? String(existing.manufacture_year) : ''
      isStructureLocked.value = existing.structure_locked
    } else {
      busNumber.value = ''
      plate.value = ''
      busType.value = 'ESTANDAR'
      seatCount.value = '40'
      firstFloorSeatCount.value = ''
      brand.value = ''
      manufactureYear.value = ''
      isStructureLocked.value = false
    }
  }

  function handleTypeChange(nextType: BusType) {
    if (isStructureLocked.value) return
    busType.value = nextType
    if (nextType === 'ESTANDAR') {
      firstFloorSeatCount.value = ''
      const current = Number(seatCount.value)
      if (!Number.isInteger(current) || current < ESTANDAR_MIN_SEATS || current > ESTANDAR_MAX_SEATS) {
        seatCount.value = '42'
      }
    } else {
      const current = Number(seatCount.value)
      if (!Number.isInteger(current) || current < DOBLE_PISO_MIN_SEATS || current > DOBLE_PISO_MAX_SEATS) {
        seatCount.value = '60'
      }
      if (!firstFloorSeatCount.value) {
        firstFloorSeatCount.value = '12'
      }
    }
    errors.seat_count = undefined
    errors.first_floor_seat_count = undefined
  }

  function validateField(field: keyof BusFormErrors) {
    if (field === 'bus_number') {
      errors.bus_number = getBusNumberError(busNumber.value) ?? undefined
    } else if (field === 'plate') {
      plate.value = normalizePlate(plate.value)
      errors.plate = getPlateError(plate.value) ?? undefined
    } else if (field === 'seat_count' && !isStructureLocked.value) {
      errors.seat_count = getSeatCountError(busType.value, seatCount.value) ?? undefined
      if (busType.value === 'DOBLE_PISO' && firstFloorSeatCount.value) {
        errors.first_floor_seat_count =
          getFirstFloorError(busType.value, seatCount.value, firstFloorSeatCount.value) ?? undefined
      }
    } else if (field === 'first_floor_seat_count' && !isStructureLocked.value) {
      errors.first_floor_seat_count =
        getFirstFloorError(busType.value, seatCount.value, firstFloorSeatCount.value) ?? undefined
    } else if (field === 'brand') {
      errors.brand = getBrandError(brand.value) ?? undefined
    } else if (field === 'manufacture_year') {
      errors.manufacture_year = getManufactureYearError(manufactureYear.value) ?? undefined
    }
  }

  function validateAll(): boolean {
    clearErrors()
    plate.value = normalizePlate(plate.value)
    errors.bus_number = getBusNumberError(busNumber.value) ?? undefined
    errors.plate = getPlateError(plate.value) ?? undefined
    errors.brand = getBrandError(brand.value) ?? undefined
    errors.manufacture_year = getManufactureYearError(manufactureYear.value) ?? undefined

    if (!isStructureLocked.value) {
      errors.seat_count = getSeatCountError(busType.value, seatCount.value) ?? undefined
      errors.first_floor_seat_count =
        getFirstFloorError(busType.value, seatCount.value, firstFloorSeatCount.value) ?? undefined
    }

    return Object.values(errors).every((val) => !val)
  }

  function buildCreatePayload(): BusCreatePayload {
    const trimmedBrand = String(brand.value ?? '').trim()
    const trimmedYear = String(manufactureYear.value ?? '').trim()
    return {
      bus_number: Number(String(busNumber.value ?? '').trim()),
      plate: normalizePlate(plate.value),
      bus_type: busType.value,
      seat_count: Number(String(seatCount.value ?? '').trim()),
      first_floor_seat_count:
        busType.value === 'DOBLE_PISO'
          ? Number(String(firstFloorSeatCount.value ?? '').trim())
          : null,
      brand: trimmedBrand || null,
      manufacture_year: trimmedYear ? Number(trimmedYear) : null,
    }
  }

  function buildUpdatePayload(): BusUpdatePayload {
    const trimmedBrand = String(brand.value ?? '').trim()
    const trimmedYear = String(manufactureYear.value ?? '').trim()
    const base: BusUpdatePayload = {
      bus_number: Number(String(busNumber.value ?? '').trim()),
      plate: normalizePlate(plate.value),
      brand: trimmedBrand || null,
      manufacture_year: trimmedYear ? Number(trimmedYear) : null,
    }
    if (!isStructureLocked.value) {
      base.bus_type = busType.value
      base.seat_count = Number(String(seatCount.value ?? '').trim())
      base.first_floor_seat_count =
        busType.value === 'DOBLE_PISO'
          ? Number(String(firstFloorSeatCount.value ?? '').trim())
          : null
    }
    return base
  }

  return {
    busNumber,
    plate,
    busType,
    seatCount,
    firstFloorSeatCount,
    brand,
    manufactureYear,
    isStructureLocked,
    errors,
    resetForm,
    handleTypeChange,
    validateField,
    validateAll,
    buildCreatePayload,
    buildUpdatePayload,
  }
}
