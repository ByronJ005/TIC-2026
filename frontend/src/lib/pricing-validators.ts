export const PRICE_MIN_CENTS = 35
export const PRICE_MAX_CENTS = 9995
export const PRICE_STEP_CENTS = 5
export const PRICE_REASON_MAX_LENGTH = 150

export const ADJUSTMENT_PCT_MIN_BASIS = 100 // 1.00%
export const ADJUSTMENT_PCT_MAX_BASIS = 20000 // +200.00%

export const FARE_NAME_MAX_LENGTH = 80
export const FARE_CONDITIONS_MAX_LENGTH = 200
export const FARE_DISCOUNT_MIN_BASIS = 100 // 1.00%
export const FARE_DISCOUNT_MAX_BASIS = 10000 // 100.00%
export const FARE_SURCHARGE_MIN_BASIS = 100 // 1.00%
export const FARE_SURCHARGE_MAX_BASIS = 20000 // 200.00%

export type FareAdjustmentType = 'DESCUENTO' | 'RECARGO'

export const ERROR_PRICE_REQUIRED = 'El precio es obligatorio'
export const ERROR_PRICE_INVALID_NUMBER = 'Ingrese un precio numérico válido'
export const ERROR_PRICE_OUT_OF_RANGE = 'El precio debe estar entre $0.35 y $99.95'
export const ERROR_PRICE_NOT_MULTIPLE_OF_STEP =
  'El precio debe ser un múltiplo de $0.05 (ej. 0.75, 1.90)'
export const ERROR_PRICE_REASON_TOO_LONG = 'El motivo no puede exceder los 150 caracteres'

export const ERROR_ADJUSTMENT_PERCENTAGE_INVALID =
  'El porcentaje debe estar entre 1% y +200%'
export const ERROR_NO_ELIGIBLE_ROUTES_FOR_ADJUSTMENT =
  'No existen rutas con precio vigente para aplicar un ajuste porcentual'

export const ERROR_FARE_NAME_EMPTY = 'El nombre de la tarifa no puede quedar vacío'
export const ERROR_FARE_NAME_TOO_LONG = 'El nombre de la tarifa no puede exceder los 80 caracteres'
export const ERROR_FARE_DISCOUNT_OUT_OF_RANGE =
  'El porcentaje de descuento debe estar entre 1% y 100%'
export const ERROR_FARE_SURCHARGE_OUT_OF_RANGE =
  'El porcentaje de recargo debe estar entre 1% y 200%'
export const ERROR_FARE_CONDITIONS_TOO_LONG =
  'Las condiciones no pueden exceder los 200 caracteres'

const SIGNED_DECIMAL_REGEX = /^[+-]?\d+(\.\d+)?$/

interface ParsedFixedScale {
  scaled: number
  decimalDigits: number
}

/**
 * Parses a decimal string/number into an exact integer scaled by 10^scaleDigits
 * without binary floating-point rounding drift.
 */
function parseScaledInteger(
  raw: string | number | null | undefined,
  scaleDigits: number,
): ParsedFixedScale | null {
  if (raw === null || raw === undefined) return null
  const text = String(raw).trim()
  if (!text || !SIGNED_DECIMAL_REGEX.test(text)) return null

  const isNegative = text.startsWith('-')
  const unsigned = text.replace(/^[+-]/, '')
  const parts = unsigned.split('.')
  const intPart = parts[0] || '0'
  const fracPart = parts[1] || ''
  const decimalDigits = fracPart.length

  if (decimalDigits > scaleDigits) {
    return null
  }

  const paddedFrac = fracPart.padEnd(scaleDigits, '0')
  const combined = Number(`${intPart}${paddedFrac}`)
  if (!Number.isSafeInteger(combined)) return null

  return {
    scaled: isNegative ? -combined : combined,
    decimalDigits,
  }
}

export function centsToDollarsString(cents: number): string {
  const sign = cents < 0 ? '-' : ''
  const abs = Math.abs(cents)
  const whole = Math.floor(abs / 100)
  const rem = String(abs % 100).padStart(2, '0')
  return `${sign}${whole}.${rem}`
}

/**
 * Commercial upward rounding to immediate superior multiple of $0.05 using integer sub-cents (10^-4).
 * Examples:
 * - "1.848" -> "1.85"
 * - "1.904" -> "1.95"
 * - "1.40"  -> "1.40"
 */
export function roundUpToFiveCents(value: string | number): string {
  const parsed = parseScaledInteger(value, 6)
  if (!parsed) return '0.00'
  // 1 cent = 10_000 units in 10^-6 scale; $0.05 = 50_000 units
  const stepUnits = 50_000
  const steps = Math.ceil(parsed.scaled / stepUnits)
  const roundedCents = steps * PRICE_STEP_CENTS
  return centsToDollarsString(roundedCents)
}

export function getFixedPriceError(raw: string | number | null | undefined): string | null {
  if (raw === null || raw === undefined || String(raw).trim() === '') {
    return ERROR_PRICE_REQUIRED
  }
  const text = String(raw).trim()
  if (!SIGNED_DECIMAL_REGEX.test(text)) {
    return ERROR_PRICE_INVALID_NUMBER
  }

  // Parse up to 6 decimals so "1.904" fails on multiple-of-$0.05 if in range, while "0.30" fails on range
  const sub = parseScaledInteger(text, 6)
  if (!sub) {
    return ERROR_PRICE_NOT_MULTIPLE_OF_STEP
  }

  const minUnits = PRICE_MIN_CENTS * 10_000
  const maxUnits = PRICE_MAX_CENTS * 10_000
  if (sub.scaled < minUnits || sub.scaled > maxUnits) {
    return ERROR_PRICE_OUT_OF_RANGE
  }

  const centsParsed = parseScaledInteger(text, 2)
  if (!centsParsed || centsParsed.scaled % PRICE_STEP_CENTS !== 0) {
    return ERROR_PRICE_NOT_MULTIPLE_OF_STEP
  }

  return null
}

export function getPriceReasonError(reason: string | null | undefined): string | null {
  if (!reason) return null
  if (reason.trim().length > PRICE_REASON_MAX_LENGTH) {
    return ERROR_PRICE_REASON_TOO_LONG
  }
  return null
}

export function getAdjustmentPercentageError(
  raw: string | number | null | undefined,
): string | null {
  if (raw === null || raw === undefined || String(raw).trim() === '') {
    return ERROR_ADJUSTMENT_PERCENTAGE_INVALID
  }
  const parsed = parseScaledInteger(raw, 2)
  if (!parsed) {
    return ERROR_ADJUSTMENT_PERCENTAGE_INVALID
  }
  if (
    parsed.scaled === 0 ||
    parsed.scaled < ADJUSTMENT_PCT_MIN_BASIS ||
    parsed.scaled > ADJUSTMENT_PCT_MAX_BASIS
  ) {
    return ERROR_ADJUSTMENT_PERCENTAGE_INVALID
  }
  return null
}

export function normalizeFareName(name: string | null | undefined): string {
  if (!name) return ''
  return name.trim().replace(/\s+/g, ' ')
}

export function getFareNameError(name: string | null | undefined): string | null {
  const normalized = normalizeFareName(name)
  if (!normalized) return ERROR_FARE_NAME_EMPTY
  if (normalized.length > FARE_NAME_MAX_LENGTH) return ERROR_FARE_NAME_TOO_LONG
  return null
}

export function getFarePercentageError(
  adjustmentType: FareAdjustmentType,
  raw: string | number | null | undefined,
): string | null {
  const errMsg =
    adjustmentType === 'DESCUENTO'
      ? ERROR_FARE_DISCOUNT_OUT_OF_RANGE
      : ERROR_FARE_SURCHARGE_OUT_OF_RANGE

  if (raw === null || raw === undefined || String(raw).trim() === '') {
    return errMsg
  }
  const text = String(raw).trim()
  if (text.startsWith('-') || text.startsWith('+')) {
    // Users register positive magnitude only; sign is applied automatically by adjustmentType
    if (text.startsWith('-')) return errMsg
  }

  const parsed = parseScaledInteger(text, 2)
  if (!parsed) return errMsg

  const maxBasis =
    adjustmentType === 'DESCUENTO' ? FARE_DISCOUNT_MAX_BASIS : FARE_SURCHARGE_MAX_BASIS
  const minBasis =
    adjustmentType === 'DESCUENTO' ? FARE_DISCOUNT_MIN_BASIS : FARE_SURCHARGE_MIN_BASIS

  if (parsed.scaled < minBasis || parsed.scaled > maxBasis) {
    return errMsg
  }
  return null
}

export function getFareConditionsError(conditions: string | null | undefined): string | null {
  if (!conditions) return null
  if (conditions.trim().length > FARE_CONDITIONS_MAX_LENGTH) {
    return ERROR_FARE_CONDITIONS_TOO_LONG
  }
  return null
}

export function formatSignedFarePreview(
  adjustmentType: FareAdjustmentType,
  rawPercentage: string | number,
): string {
  const parsed = parseScaledInteger(rawPercentage, 2)
  if (!parsed || parsed.scaled <= 0) {
    return adjustmentType === 'DESCUENTO' ? '-0%' : '+0%'
  }
  const sign = adjustmentType === 'DESCUENTO' ? '-' : '+'
  const isWhole = parsed.scaled % 100 === 0
  const formattedNum = isWhole
    ? String(parsed.scaled / 100)
    : centsToDollarsString(parsed.scaled)
  return `${sign}${formattedNum}%`
}

export function formatUsdPrice(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === '') {
    return 'Sin precio'
  }
  const parsed = parseScaledInteger(value, 2)
  if (!parsed) {
    const fallback = Number(value)
    return Number.isFinite(fallback) ? `$${fallback.toFixed(2)}` : 'Sin precio'
  }
  return `$${centsToDollarsString(parsed.scaled)}`
}

export function sanitizePriceInput(raw: string): string {
  const cleaned = raw.replace(/[^0-9.]/g, '')
  const parts = cleaned.split('.')
  const whole = (parts[0] || '').slice(0, 2)
  if (parts.length > 1) {
    return `${whole}.${(parts[1] || '').slice(0, 2)}`
  }
  return whole
}

export function sanitizeSignedPercentageInput(raw: string): string {
  const trimmed = raw.replace(/[^0-9.-]/g, '')
  const hasLeadingMinus = trimmed.startsWith('-')
  const unsigned = trimmed.replace(/-/g, '')
  const parts = unsigned.split('.')
  const whole = (parts[0] || '').slice(0, 3)
  const normalized =
    parts.length > 1 ? `${whole}.${(parts[1] || '').slice(0, 2)}` : whole
  return hasLeadingMinus ? `-${normalized}` : normalized
}

export function sanitizePositivePercentageInput(raw: string): string {
  const cleaned = raw.replace(/[^0-9.]/g, '')
  const parts = cleaned.split('.')
  const whole = (parts[0] || '').slice(0, 3)
  if (parts.length > 1) {
    return `${whole}.${(parts[1] || '').slice(0, 2)}`
  }
  return whole
}
