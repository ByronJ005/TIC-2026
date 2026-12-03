import { reactive, ref } from 'vue'
import {
  DOBLE_PISO_MAX_SEATS,
  DOBLE_PISO_MIN_SEATS,
  ERROR_BUS_NUMBER_BATCH_DUPLICATED,
  ERROR_PLATE_BATCH_DUPLICATED,
  ESTANDAR_MAX_SEATS,
  ESTANDAR_MIN_SEATS,
  getBatchLimitsError,
  getBrandError,
  getBusNumberError,
  getFirstFloorError,
  getManufactureYearError,
  getPlateError,
  getSeatCountError,
  normalizePlate,
  type BusType,
} from '@/lib/bus-validators'
import type { BusBatchErrorDetail, BusBatchPayload } from '@/services/buses.service'

export interface BatchEditableRow {
  bus_number: string | number
  plate: string
  bus_type: BusType
  seat_count: string | number
  first_floor_seat_count: string | number
  brand: string
  manufacture_year: string | number
}

export type BatchRowFieldErrors = Partial<Record<keyof BatchEditableRow, string>>

export function useBusBatch() {
  const batchCount = ref<string | number>('3')
  const initialBusNumber = ref<string | number>('1')
  const baseBusType = ref<BusType>('ESTANDAR')
  const baseSeatCount = ref<string | number>('40')
  const baseFirstFloorCount = ref<string | number>('')
  const baseBrand = ref('')
  const baseManufactureYear = ref<string | number>('')

  const baseErrors = reactive<{
    count?: string
    initialNumber?: string
    seatCount?: string
    firstFloor?: string
    brand?: string
    year?: string
  }>({})

  const rows = ref<BatchEditableRow[]>([])
  const rowErrors = ref<Record<number, BatchRowFieldErrors>>({})
  const generalError = ref<string | null>(null)

  function clearAllErrors() {
    baseErrors.count = undefined
    baseErrors.initialNumber = undefined
    baseErrors.seatCount = undefined
    baseErrors.firstFloor = undefined
    baseErrors.brand = undefined
    baseErrors.year = undefined
    rowErrors.value = {}
    generalError.value = null
  }

  function resetBatch() {
    batchCount.value = '3'
    initialBusNumber.value = '1'
    baseBusType.value = 'ESTANDAR'
    baseSeatCount.value = '40'
    baseFirstFloorCount.value = ''
    baseBrand.value = ''
    baseManufactureYear.value = ''
    rows.value = []
    clearAllErrors()
  }

  function handleBaseTypeChange(nextType: BusType) {
    baseBusType.value = nextType
    if (nextType === 'ESTANDAR') {
      baseFirstFloorCount.value = ''
      const n = Number(baseSeatCount.value)
      if (!Number.isInteger(n) || n < ESTANDAR_MIN_SEATS || n > ESTANDAR_MAX_SEATS) {
        baseSeatCount.value = '42'
      }
    } else {
      const n = Number(baseSeatCount.value)
      if (!Number.isInteger(n) || n < DOBLE_PISO_MIN_SEATS || n > DOBLE_PISO_MAX_SEATS) {
        baseSeatCount.value = '60'
      }
      if (!baseFirstFloorCount.value) baseFirstFloorCount.value = '12'
    }
    baseErrors.seatCount = undefined
    baseErrors.firstFloor = undefined
  }

  function validateBaseParams(): boolean {
    clearAllErrors()
    const limitsErr = getBatchLimitsError(batchCount.value, initialBusNumber.value)
    baseErrors.count = limitsErr.count
    baseErrors.initialNumber = limitsErr.initialNumber
    baseErrors.seatCount = getSeatCountError(baseBusType.value, baseSeatCount.value) ?? undefined
    baseErrors.firstFloor =
      getFirstFloorError(baseBusType.value, baseSeatCount.value, baseFirstFloorCount.value) ??
      undefined
    baseErrors.brand = getBrandError(baseBrand.value) ?? undefined
    baseErrors.year = getManufactureYearError(baseManufactureYear.value) ?? undefined

    return Object.values(baseErrors).every((val) => !val)
  }

  function generateTableRows(): boolean {
    if (!validateBaseParams()) return false

    const count = Number(String(batchCount.value ?? '').trim())
    const startNumber = Number(String(initialBusNumber.value ?? '').trim())
    const previousPlates = rows.value.map((r) => r.plate)

    rows.value = Array.from({ length: count }, (_, idx) => ({
      bus_number: String(startNumber + idx),
      plate: previousPlates[idx] ?? '',
      bus_type: baseBusType.value,
      seat_count: String(baseSeatCount.value ?? '').trim(),
      first_floor_seat_count:
        baseBusType.value === 'DOBLE_PISO' ? String(baseFirstFloorCount.value ?? '').trim() : '',
      brand: String(baseBrand.value ?? '').trim(),
      manufacture_year: String(baseManufactureYear.value ?? '').trim(),
    }))
    rowErrors.value = {}
    generalError.value = null
    return true
  }

  function handleRowTypeChange(index: number, nextType: BusType) {
    const row = rows.value[index]
    if (!row) return
    row.bus_type = nextType
    if (nextType === 'ESTANDAR') {
      row.first_floor_seat_count = ''
      const current = Number(row.seat_count)
      if (!Number.isInteger(current) || current < ESTANDAR_MIN_SEATS || current > ESTANDAR_MAX_SEATS) {
        row.seat_count = '42'
      }
    } else {
      const current = Number(row.seat_count)
      if (!Number.isInteger(current) || current < DOBLE_PISO_MIN_SEATS || current > DOBLE_PISO_MAX_SEATS) {
        row.seat_count = '60'
      }
      if (!row.first_floor_seat_count) row.first_floor_seat_count = '12'
    }
  }

  function validateRows(): boolean {
    rowErrors.value = {}
    generalError.value = null

    if (rows.value.length === 0) {
      generalError.value = 'Genere primero la tabla rápida con los parámetros base del lote'
      return false
    }

    const nextRowErrors: Record<number, BatchRowFieldErrors> = {}
    const numberMap = new Map<number, number[]>()
    const plateMap = new Map<string, number[]>()

    rows.value.forEach((row, idx) => {
      const errs: BatchRowFieldErrors = {}
      row.plate = normalizePlate(row.plate)

      const numErr = getBusNumberError(row.bus_number)
      if (numErr) {
        errs.bus_number = numErr
      } else {
        const num = Number(String(row.bus_number ?? '').trim())
        numberMap.set(num, [...(numberMap.get(num) ?? []), idx])
      }

      const plateErr = getPlateError(row.plate)
      if (plateErr) {
        errs.plate = plateErr
      } else {
        plateMap.set(row.plate, [...(plateMap.get(row.plate) ?? []), idx])
      }

      const seatErr = getSeatCountError(row.bus_type, row.seat_count)
      if (seatErr) errs.seat_count = seatErr

      const floorErr = getFirstFloorError(row.bus_type, row.seat_count, row.first_floor_seat_count)
      if (floorErr) errs.first_floor_seat_count = floorErr

      const brandErr = getBrandError(row.brand)
      if (brandErr) errs.brand = brandErr

      const yearErr = getManufactureYearError(row.manufacture_year)
      if (yearErr) errs.manufacture_year = yearErr

      if (Object.keys(errs).length > 0) {
        nextRowErrors[idx] = errs
      }
    })

    for (const indices of numberMap.values()) {
      if (indices.length > 1) {
        for (const idx of indices) {
          nextRowErrors[idx] = {
            ...nextRowErrors[idx],
            bus_number: ERROR_BUS_NUMBER_BATCH_DUPLICATED,
          }
        }
      }
    }

    for (const indices of plateMap.values()) {
      if (indices.length > 1) {
        for (const idx of indices) {
          nextRowErrors[idx] = {
            ...nextRowErrors[idx],
            plate: ERROR_PLATE_BATCH_DUPLICATED,
          }
        }
      }
    }

    rowErrors.value = nextRowErrors
    return Object.keys(nextRowErrors).length === 0
  }

  function applyServerErrors(detail: unknown, fallbackMessage: string) {
    if (detail && typeof detail === 'object') {
      const batchDetail = detail as BusBatchErrorDetail
      generalError.value = batchDetail.message || fallbackMessage
      if (Array.isArray(batchDetail.row_errors)) {
        const mapped: Record<number, BatchRowFieldErrors> = {}
        for (const item of batchDetail.row_errors) {
          mapped[item.row_index] = item.errors as BatchRowFieldErrors
        }
        rowErrors.value = mapped
        return
      }
    }
    generalError.value = fallbackMessage
  }

  function buildBatchPayload(): BusBatchPayload {
    const initTrimmed = String(initialBusNumber.value ?? '').trim()
    const parsedInitial = initTrimmed ? Number(initTrimmed) : undefined
    return {
      initial_bus_number:
        parsedInitial !== undefined &&
        Number.isInteger(parsedInitial) &&
        parsedInitial + rows.value.length - 1 <= 999
          ? parsedInitial
          : undefined,
      items: rows.value.map((row) => {
        const yearStr = String(row.manufacture_year ?? '').trim()
        return {
          bus_number: Number(String(row.bus_number ?? '').trim()),
          plate: normalizePlate(row.plate),
          bus_type: row.bus_type,
          seat_count: Number(String(row.seat_count ?? '').trim()),
          first_floor_seat_count:
            row.bus_type === 'DOBLE_PISO'
              ? Number(String(row.first_floor_seat_count ?? '').trim())
              : null,
          brand: String(row.brand ?? '').trim() || null,
          manufacture_year: yearStr ? Number(yearStr) : null,
        }
      }),
    }
  }

  return {
    batchCount,
    initialBusNumber,
    baseBusType,
    baseSeatCount,
    baseFirstFloorCount,
    baseBrand,
    baseManufactureYear,
    baseErrors,
    rows,
    rowErrors,
    generalError,
    resetBatch,
    handleBaseTypeChange,
    validateBaseParams,
    generateTableRows,
    handleRowTypeChange,
    validateRows,
    applyServerErrors,
    buildBatchPayload,
  }
}
