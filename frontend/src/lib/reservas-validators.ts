import type { PublicBusType, PublicSeatStatus } from '@/services/catalogo.service'

const ECUADOR_OFFSET_MS = -5 * 60 * 60 * 1000
const MAX_LOOKAHEAD_DAYS = 31

export const TARIFA_POR_CONFIRMAR_LABEL = 'Tarifa por confirmar'
export const RUTA_DIRECTA_LABEL = 'Ruta directa (sin paradas intermedias)'

export const PUBLIC_SEAT_STATUS_LABELS: Record<PublicSeatStatus, string> = {
  DISPONIBLE: 'Disponible',
  RESERVADO: 'Reservado',
  VENDIDO: 'Confirmado',
  BLOQUEADO: 'No disponible',
}

export const PUBLIC_BUS_TYPE_LABELS: Record<PublicBusType, string> = {
  ESTANDAR: 'Estándar',
  DOBLE_PISO: 'Doble piso',
}

const WEEKDAY_SHORT_LABELS: Record<number, string> = {
  1: 'Lun',
  2: 'Mar',
  3: 'Mié',
  4: 'Jue',
  5: 'Vie',
  6: 'Sáb',
  7: 'Dom',
}

function pad2(n: number): string {
  return String(n).padStart(2, '0')
}

/**
 * Returns today's YYYY-MM-DD date in America/Guayaquil (UTC-5).
 */
export function getEcuadorTodayIso(now: Date = new Date()): string {
  const ec = new Date(now.getTime() + ECUADOR_OFFSET_MS)
  return `${ec.getUTCFullYear()}-${pad2(ec.getUTCMonth() + 1)}-${pad2(ec.getUTCDate())}`
}

function parseIsoDate(isoDate: string): Date {
  const [y, m, d] = isoDate.split('-').map(Number)
  return new Date(Date.UTC(y ?? 2026, (m ?? 1) - 1, d ?? 1))
}

function formatUtcIsoDate(dt: Date): string {
  return `${dt.getUTCFullYear()}-${pad2(dt.getUTCMonth() + 1)}-${pad2(dt.getUTCDate())}`
}

/**
 * ISO weekday (1 = Monday ... 7 = Sunday) for a YYYY-MM-DD date string.
 */
export function getIsoWeekday(isoDate: string): number {
  const day = parseIsoDate(isoDate).getUTCDay()
  return day === 0 ? 7 : day
}

/**
 * Validates origin, destination, and travel date before running trip search.
 */
export function validateTripSearchParams(
  originId: number | null,
  destinationId: number | null,
  travelDate: string,
  todayIso: string = getEcuadorTodayIso(),
): string | null {
  if (!originId) {
    return 'Seleccione una localidad de origen'
  }
  if (!destinationId) {
    return 'Seleccione una localidad de destino'
  }
  if (originId === destinationId) {
    return 'El origen y el destino deben ser distintos'
  }
  if (!travelDate || !/^\d{4}-\d{2}-\d{2}$/.test(travelDate)) {
    return 'Seleccione una fecha de viaje válida'
  }
  if (travelDate < todayIso) {
    return 'La fecha de viaje no puede ser anterior a la fecha actual'
  }
  return null
}

/**
 * Suggests today if the frequency operates today and is within validity,
 * otherwise returns the next valid operating date matching its weekdays.
 */
export function computeSuggestedDateForFrequency(
  weekdays: number[],
  validFrom: string,
  validUntil: string | null,
  todayIso: string = getEcuadorTodayIso(),
): string {
  const startIso = validFrom > todayIso ? validFrom : todayIso
  if (!weekdays || weekdays.length === 0) {
    return startIso
  }
  const allowed = new Set(weekdays)
  const startDate = parseIsoDate(startIso)

  for (let offset = 0; offset <= MAX_LOOKAHEAD_DAYS; offset += 1) {
    const candidate = new Date(startDate.getTime() + offset * 24 * 60 * 60 * 1000)
    const candidateIso = formatUtcIsoDate(candidate)
    if (validUntil && candidateIso > validUntil) {
      break
    }
    if (allowed.has(getIsoWeekday(candidateIso))) {
      return candidateIso
    }
  }
  return startIso
}

export function formatTarifa(price: string | number | null | undefined): string {
  if (price === null || price === undefined || price === '') {
    return TARIFA_POR_CONFIRMAR_LABEL
  }
  const num = typeof price === 'number' ? price : Number(price)
  if (!Number.isFinite(num)) {
    return TARIFA_POR_CONFIRMAR_LABEL
  }
  return `$${num.toFixed(2)}`
}

export function formatDurationMinutes(minutes: number): string {
  const safe = Math.max(0, Math.round(minutes))
  const hours = Math.floor(safe / 60)
  const mins = safe % 60
  if (hours === 0) return `${mins}m`
  if (mins === 0) return `${hours}h`
  return `${hours}h ${pad2(mins)}m`
}

export function formatEcuadorTime(isoDatetime: string): string {
  const parsed = new Date(isoDatetime)
  if (Number.isNaN(parsed.getTime())) return isoDatetime
  const ec = new Date(parsed.getTime() + ECUADOR_OFFSET_MS)
  const hours24 = ec.getUTCHours()
  const mins = pad2(ec.getUTCMinutes())
  const suffix = hours24 >= 12 ? 'PM' : 'AM'
  const hours12 = hours24 % 12 === 0 ? 12 : hours24 % 12
  return `${pad2(hours12)}:${mins} ${suffix}`
}

export function formatEcuadorDateTime(isoDatetime: string): string {
  const parsed = new Date(isoDatetime)
  if (Number.isNaN(parsed.getTime())) return isoDatetime
  const ec = new Date(parsed.getTime() + ECUADOR_OFFSET_MS)
  const datePart = `${pad2(ec.getUTCDate())}/${pad2(ec.getUTCMonth() + 1)}/${ec.getUTCFullYear()}`
  return `${datePart} · ${formatEcuadorTime(isoDatetime)}`
}

export function formatWeekdaysLabel(weekdays: number[]): string {
  if (!weekdays || weekdays.length === 0) return 'Sin días definidos'
  if (weekdays.length === 7) return 'Todos los días'
  return [...weekdays]
    .sort((a, b) => a - b)
    .map((d) => WEEKDAY_SHORT_LABELS[d] ?? String(d))
    .join(', ')
}

export const MAX_SEATS_PER_RESERVATION = 6
export const NO_SEAT_HOLD_NOTICE =
  'Seleccionar no bloquea los asientos; la disponibilidad se verifica al registrar la reserva.'
export const TERMINAL_FEE_EXCLUDED_NOTICE =
  'El valor a pagar en ventanilla corresponde únicamente al pasaje y no incluye tasas de ingreso al andén de los terminales.'
export const DOCUMENTATION_REQUIRED_NOTICE =
  'Esta tarifa requiere presentar documentación de respaldo vigente en ventanilla al momento de confirmar y pagar el boleto.'

export const RESERVATION_STATUS_LABELS: Record<
  'RESERVADA' | 'CONFIRMADA' | 'CANCELADA' | 'EXPIRADA',
  string
> = {
  RESERVADA: 'Reservada · Pendiente de pago',
  CONFIRMADA: 'Confirmada · Pagada en ventanilla',
  CANCELADA: 'Cancelada',
  EXPIRADA: 'Expirada · Plazo vencido',
}

/**
 * Commercial upward rounding to the immediate superior multiple of $0.05.
 * Matches backend core/reservations.py calculate_ticket_price().
 */
export function calculateTicketPrice(
  effectivePrice: string | number | null | undefined,
  discountPercentage: string | number = 0,
): number | null {
  if (effectivePrice === null || effectivePrice === undefined || effectivePrice === '') {
    return null
  }
  const base = typeof effectivePrice === 'number' ? effectivePrice : Number(effectivePrice)
  const discount =
    typeof discountPercentage === 'number' ? discountPercentage : Number(discountPercentage)
  if (!Number.isFinite(base) || !Number.isFinite(discount)) {
    return null
  }
  if (discount <= 0) {
    return Math.round(base * 100) / 100
  }
  if (discount >= 100) {
    return 0
  }
  const raw = (base * (100 - discount)) / 100
  // Avoid floating point noise like 4.750000000000001 before ceiling
  const steps = Math.ceil(Math.round((raw / 0.05) * 1e6) / 1e6)
  return Math.round(steps * 5) / 100
}

export function validateHolderPhoneRequired(phone: string | null | undefined): string | null {
  const cleaned = (phone ?? '').trim()
  if (!cleaned) {
    return 'El número de celular del titular es obligatorio (10 dígitos)'
  }
  if (!/^\d+$/.test(cleaned)) {
    return 'El celular solo debe contener números'
  }
  if (cleaned.length !== 10) {
    return 'El número de celular debe tener exactamente 10 dígitos'
  }
  return null
}

export function findDuplicateDocumentSeats(
  passengers: Array<{
    seat_number: number
    document_type: string
    document_number: string
  }>,
): number[] {
  const seen = new Map<string, number>()
  const duplicates = new Set<number>()
  for (const pax of passengers) {
    const num = pax.document_number.trim().toUpperCase()
    if (!num) continue
    const key = `${pax.document_type.trim().toUpperCase()}::${num}`
    const firstSeat = seen.get(key)
    if (firstSeat !== undefined) {
      duplicates.add(firstSeat)
      duplicates.add(pax.seat_number)
    } else {
      seen.set(key, pax.seat_number)
    }
  }
  return Array.from(duplicates).sort((a, b) => a - b)
}
