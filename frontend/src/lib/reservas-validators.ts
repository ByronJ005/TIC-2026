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
