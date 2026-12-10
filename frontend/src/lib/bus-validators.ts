export const MIN_BUS_NUMBER = 1
export const MAX_BUS_NUMBER = 999

export const MIN_BATCH_SIZE = 1
export const MAX_BATCH_SIZE = 30

export const MIN_ACTIVE_SEATS = 10

export const ESTANDAR_MIN_SEATS = 40
export const ESTANDAR_MAX_SEATS = 45
export const DOBLE_PISO_MIN_SEATS = 43
export const DOBLE_PISO_MAX_SEATS = 64
export const DOBLE_PISO_FIRST_FLOOR_MIN = 12
export const DOBLE_PISO_FIRST_FLOOR_MAX = 16

export const BRAND_MAX_LENGTH = 50
export const MIN_MANUFACTURE_YEAR = 2000

export const PLATE_REGEX = /^[A-Z]{3}-\d{3,4}$/
const STRICT_INT_REGEX = /^-?\d+$/

export type BusType = 'ESTANDAR' | 'DOBLE_PISO'
export type BusStatus = 'EN_SERVICIO' | 'EN_REPOSO' | 'INACTIVO'
export type OperationalBusStatus = 'EN_SERVICIO' | 'EN_REPOSO'

export const ERROR_BUS_NUMBER_REQUIRED = 'El número de bus es obligatorio'
export const ERROR_BUS_NUMBER_INVALID = 'El número de bus debe ser un entero entre 1 y 999'
export const ERROR_BUS_NUMBER_BATCH_DUPLICATED = 'El número de bus está repetido dentro del lote'

export const ERROR_PLATE_REQUIRED = 'La placa es obligatoria'
export const ERROR_PLATE_INVALID_FORMAT =
  'La placa debe tener el formato ecuatoriano de 3 letras, guión y 3 o 4 dígitos (ej. AAA-1234)'
export const ERROR_PLATE_BATCH_DUPLICATED = 'La placa está repetida dentro del lote'

export const ERROR_BUS_TYPE_INVALID = 'El tipo de bus debe ser ESTANDAR o DOBLE_PISO'
export const ERROR_SEAT_COUNT_REQUIRED = 'La cantidad de asientos es obligatoria'
export const ERROR_SEAT_COUNT_INVALID = 'La cantidad de asientos debe ser un número entero válido'
export const ERROR_ESTANDAR_SEATS_OUT_OF_RANGE =
  'La capacidad de un bus estándar debe estar entre 40 y 45 asientos'
export const ERROR_DOBLE_PISO_SEATS_OUT_OF_RANGE =
  'La capacidad de un bus de dos pisos debe estar entre 43 y 64 asientos'
export const ERROR_FIRST_FLOOR_REQUIRED =
  'Debe indicar la cantidad de asientos del primer piso para un bus de dos pisos'
export const ERROR_FIRST_FLOOR_OUT_OF_RANGE =
  'El primer piso de un bus de dos pisos debe tener entre 12 y 16 asientos'

export const ERROR_BRAND_TOO_LONG = 'La marca no puede exceder los 50 caracteres'
export const ERROR_YEAR_INVALID = 'El año de fabricación debe ser un número entero válido'

export const ERROR_BATCH_SIZE_OUT_OF_RANGE = 'El lote debe contener entre 1 y 30 buses'
export const ERROR_BATCH_SEQUENCE_OVERFLOW =
  'El último número autogenerado de la secuencia no puede superar 999'

export const ERROR_MIN_ACTIVE_SEATS =
  'El bus requiere un mínimo de 10 asientos activos. Si necesita inhabilitar más asientos, se recomienda desactivar el bus por completo'
export const ERROR_REACTIVATE_REQUIRES_OPERATIONAL_STATUS =
  'Al reactivar un bus inactivo debe seleccionar EN_SERVICIO o EN_REPOSO'

function parseStrictInt(raw: string | number | null | undefined): number | null {
  if (raw === null || raw === undefined) return null
  if (typeof raw === 'number') {
    return Number.isInteger(raw) ? raw : null
  }
  const trimmed = raw.trim()
  if (!trimmed || !STRICT_INT_REGEX.test(trimmed)) return null
  const num = Number(trimmed)
  return Number.isSafeInteger(num) ? num : null
}

export const BUS_NUMBER_MAX_DIGITS = 3
export const BATCH_COUNT_MAX_DIGITS = 2
export const SEAT_COUNT_MAX_DIGITS = 2
export const YEAR_MAX_DIGITS = 4

export function sanitizeNumericDigits(raw: string, maxLength: number): string {
  return raw.replace(/\D/g, '').slice(0, maxLength)
}

export function getMaxManufactureYear(referenceYear?: number): number {
  return referenceYear ?? new Date().getUTCFullYear()
}

export function normalizePlate(raw: string | null | undefined): string {
  if (!raw) return ''
  return raw.trim().toUpperCase()
}

export function getBusNumberError(raw: string | number | null | undefined): string | null {
  if (raw === null || raw === undefined || String(raw).trim() === '') {
    return ERROR_BUS_NUMBER_REQUIRED
  }
  const num = parseStrictInt(raw)
  if (num === null || num < MIN_BUS_NUMBER || num > MAX_BUS_NUMBER) {
    return ERROR_BUS_NUMBER_INVALID
  }
  return null
}

export function getPlateError(raw: string | null | undefined): string | null {
  const normalized = normalizePlate(raw)
  if (!normalized) return ERROR_PLATE_REQUIRED
  if (!PLATE_REGEX.test(normalized)) return ERROR_PLATE_INVALID_FORMAT
  return null
}

export function getSeatCountError(
  busType: BusType,
  rawSeatCount: string | number | null | undefined,
): string | null {
  if (rawSeatCount === null || rawSeatCount === undefined || String(rawSeatCount).trim() === '') {
    return ERROR_SEAT_COUNT_REQUIRED
  }
  const count = parseStrictInt(rawSeatCount)
  if (count === null) return ERROR_SEAT_COUNT_INVALID

  if (busType === 'ESTANDAR') {
    if (count < ESTANDAR_MIN_SEATS || count > ESTANDAR_MAX_SEATS) {
      return ERROR_ESTANDAR_SEATS_OUT_OF_RANGE
    }
    return null
  }

  if (count < DOBLE_PISO_MIN_SEATS || count > DOBLE_PISO_MAX_SEATS) {
    return ERROR_DOBLE_PISO_SEATS_OUT_OF_RANGE
  }
  return null
}

export function getFirstFloorError(
  busType: BusType,
  _rawSeatCount: string | number | null | undefined,
  rawFirstFloor: string | number | null | undefined,
): string | null {
  if (busType === 'ESTANDAR') return null

  if (rawFirstFloor === null || rawFirstFloor === undefined || String(rawFirstFloor).trim() === '') {
    return ERROR_FIRST_FLOOR_REQUIRED
  }

  const firstFloor = parseStrictInt(rawFirstFloor)
  if (
    firstFloor === null ||
    firstFloor < DOBLE_PISO_FIRST_FLOOR_MIN ||
    firstFloor > DOBLE_PISO_FIRST_FLOOR_MAX
  ) {
    return ERROR_FIRST_FLOOR_OUT_OF_RANGE
  }
  return null
}

export function getBrandError(raw: string | null | undefined): string | null {
  if (!raw) return null
  const trimmed = raw.trim()
  if (trimmed.length > BRAND_MAX_LENGTH) return ERROR_BRAND_TOO_LONG
  return null
}

export function getManufactureYearError(
  raw: string | number | null | undefined,
  referenceYear?: number,
): string | null {
  if (raw === null || raw === undefined || String(raw).trim() === '') return null
  const maxYear = getMaxManufactureYear(referenceYear)
  const year = parseStrictInt(raw)
  if (year === null) return ERROR_YEAR_INVALID
  if (year < MIN_MANUFACTURE_YEAR || year > maxYear) {
    return `El año de fabricación debe estar entre ${MIN_MANUFACTURE_YEAR} y ${maxYear}`
  }
  return null
}

export function getBatchLimitsError(
  rawCount: string | number | null | undefined,
  rawInitialNumber: string | number | null | undefined,
): { count?: string; initialNumber?: string } {
  const errors: { count?: string; initialNumber?: string } = {}

  const count = parseStrictInt(rawCount)
  if (count === null || count < MIN_BATCH_SIZE || count > MAX_BATCH_SIZE) {
    errors.count = ERROR_BATCH_SIZE_OUT_OF_RANGE
  }

  const initialErr = getBusNumberError(rawInitialNumber)
  if (initialErr) {
    errors.initialNumber = initialErr
  } else if (count !== null && count >= MIN_BATCH_SIZE && count <= MAX_BATCH_SIZE) {
    const initial = parseStrictInt(rawInitialNumber)
    if (initial !== null && initial + count - 1 > MAX_BUS_NUMBER) {
      errors.initialNumber = ERROR_BATCH_SEQUENCE_OVERFLOW
    }
  }

  return errors
}

export interface SeatDeckRow<TSeat> {
  rowIndex: number
  leftSide: [TSeat | null, TSeat | null]
  rightSide: [TSeat | null, TSeat | null]
}

/**
 * Organizes seats of a single floor into 2 + aisle + 2 rows, preserving exact
 * sequential seat positions and leaving trailing slots null on an incomplete last row.
 */
export function buildFloorDeckRows<TSeat extends { seat_number: number }>(
  floorSeats: TSeat[],
): SeatDeckRow<TSeat>[] {
  const sorted = [...floorSeats].sort((a, b) => a.seat_number - b.seat_number)
  const rows: SeatDeckRow<TSeat>[] = []
  for (let i = 0; i < sorted.length; i += 4) {
    rows.push({
      rowIndex: Math.floor(i / 4) + 1,
      leftSide: [sorted[i] ?? null, sorted[i + 1] ?? null],
      rightSide: [sorted[i + 2] ?? null, sorted[i + 3] ?? null],
    })
  }
  return rows
}
