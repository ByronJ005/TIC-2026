export type FrequencyMode = 'HORA_FIJA' | 'INTERVALO'
export type FrequencyStatus = 'ACTIVA' | 'INACTIVA'
export type ServiceCategory = 'NORMAL' | 'VIP'

export type TripType = 'REGULAR' | 'EXTRA'
export type TripStatus =
  | 'PENDIENTE_BUS'
  | 'PROGRAMADO'
  | 'EN_CURSO'
  | 'FINALIZADO'
  | 'PENDIENTE_REPROGRAMACION'
  | 'INTERRUMPIDO'
  | 'CANCELADO'

export type AffectedCause = 'BAJA_BUS' | 'SUSPENSION_RUTA'
export type TripSeatStatus = 'DISPONIBLE' | 'RESERVADO' | 'VENDIDO' | 'BLOQUEADO'
export type SeatBlockOrigin = 'ASIENTO_INACTIVO_BUS' | 'MANUAL'
export type ChainedAssignmentMode = 'DIRECTA'
export type AffectedTripAction = 'REEMPLAZAR_BUS' | 'CAMBIAR_HORARIO' | 'REANUDAR' | 'CANCELAR'
export type AffectedTripBatchAction = 'DESPLAZAR_DIAS' | 'CANCELAR'

export const GENERACION_DIAS_MIN = 1
export const GENERACION_DIAS_MAX = 30
export const GENERACION_DIAS_DEFAULT = 15
export const TOPE_TURNOS_POR_CORRIDA = 2000
export const CIERRE_VENTA_ONLINE_MINUTOS = 30

export const INTERVALO_MIN_MINUTOS = 10
export const INTERVALO_MAX_MINUTOS = 120
export const INTERVALO_MULTIPLO_MINUTOS = 5
export const MIN_SALIDAS_INTERVALO = 2

export const MOTIVO_TURNO_MIN_LEN = 5
export const MOTIVO_TURNO_MAX_LEN = 200
export const MOTIVO_BAJA_EMERGENCIA_MIN_LEN = 10
export const MOTIVO_BAJA_EMERGENCIA_MAX_LEN = 200
export const CONFIRMACION_BAJA_EMERGENCIA = 'CONFIRMAR'
export const MOTIVO_BLOQUEO_ASIENTO_MAX_LEN = 200
export const MIN_ASIENTOS_NO_BLOQUEADOS = 10

export interface WeekdayOption {
  value: number
  shortLabel: string
  fullLabel: string
}

export const WEEKDAY_OPTIONS: readonly WeekdayOption[] = [
  { value: 1, shortLabel: 'Lun', fullLabel: 'Lunes' },
  { value: 2, shortLabel: 'Mar', fullLabel: 'Martes' },
  { value: 3, shortLabel: 'Mié', fullLabel: 'Miércoles' },
  { value: 4, shortLabel: 'Jue', fullLabel: 'Jueves' },
  { value: 5, shortLabel: 'Vie', fullLabel: 'Viernes' },
  { value: 6, shortLabel: 'Sáb', fullLabel: 'Sábado' },
  { value: 7, shortLabel: 'Dom', fullLabel: 'Domingo' },
] as const

export const TRIP_STATUS_LABELS: Record<TripStatus, string> = {
  PENDIENTE_BUS: 'Pendiente de bus',
  PROGRAMADO: 'Programado',
  EN_CURSO: 'En curso',
  FINALIZADO: 'Finalizado',
  PENDIENTE_REPROGRAMACION: 'Pendiente de reprogramación',
  INTERRUMPIDO: 'Interrumpido',
  CANCELADO: 'Cancelado',
}

export const TRIP_TYPE_LABELS: Record<TripType, string> = {
  REGULAR: 'Regular',
  EXTRA: 'Extra',
}

export const SERVICE_CATEGORY_LABELS: Record<ServiceCategory, string> = {
  NORMAL: 'Normal',
  VIP: 'VIP',
}

export const FREQUENCY_MODE_LABELS: Record<FrequencyMode, string> = {
  HORA_FIJA: 'Hora fija',
  INTERVALO: 'Por intervalo',
}

export const AFFECTED_CAUSE_LABELS: Record<AffectedCause, string> = {
  BAJA_BUS: 'Baja de bus',
  SUSPENSION_RUTA: 'Suspensión de ruta',
}

export const TRIP_SEAT_STATUS_LABELS: Record<TripSeatStatus, string> = {
  DISPONIBLE: 'Disponible',
  RESERVADO: 'Reservado',
  VENDIDO: 'Vendido',
  BLOQUEADO: 'Bloqueado',
}

const HHMM_REGEX = /^([01]\d|2[0-3]):([0-5]\d)$/

export function parseTimeToMinutes(hhmm: string | null | undefined): number | null {
  if (!hhmm) return null
  const trimmed = hhmm.trim()
  const match = HHMM_REGEX.exec(trimmed)
  if (!match) return null
  return Number(match[1]) * 60 + Number(match[2])
}

export function formatWeekdaysSummary(weekdays: number[]): string {
  const uniqueSorted = [...new Set(weekdays)].sort((a, b) => a - b)
  if (uniqueSorted.length === 7) return 'Todos los días'
  if (
    uniqueSorted.length === 5 &&
    uniqueSorted[0] === 1 &&
    uniqueSorted[4] === 5
  ) {
    return 'Lun a Vie'
  }
  const map = new Map(WEEKDAY_OPTIONS.map((opt) => [opt.value, opt.shortLabel]))
  return uniqueSorted.map((d) => map.get(d) ?? String(d)).join(', ')
}

export function getIntervalMinutesError(raw: string | number | null | undefined): string | null {
  if (raw === null || raw === undefined || String(raw).trim() === '') {
    return 'El intervalo en minutos es obligatorio'
  }
  const num = Number(String(raw).trim())
  if (!Number.isInteger(num)) {
    return 'El intervalo debe ser un número entero'
  }
  if (num < INTERVALO_MIN_MINUTOS || num > INTERVALO_MAX_MINUTOS) {
    return `El intervalo debe estar entre ${INTERVALO_MIN_MINUTOS} y ${INTERVALO_MAX_MINUTOS} minutos`
  }
  if (num % INTERVALO_MULTIPLO_MINUTOS !== 0) {
    return `El intervalo debe ser múltiplo de ${INTERVALO_MULTIPLO_MINUTOS} minutos`
  }
  return null
}

export function estimateIntervalDepartures(
  startTime: string | null | undefined,
  endTime: string | null | undefined,
  intervalMinutes: number | null | undefined,
): number {
  const startMins = parseTimeToMinutes(startTime)
  const endMins = parseTimeToMinutes(endTime)
  if (startMins === null || endMins === null || !intervalMinutes || intervalMinutes <= 0) {
    return 0
  }
  if (endMins < startMins) return 0
  return Math.floor((endMins - startMins) / intervalMinutes) + 1
}

export function getFrequencyScheduleError(
  mode: FrequencyMode,
  departureTime: string | null | undefined,
  startTime: string | null | undefined,
  endTime: string | null | undefined,
  intervalMinutes: string | number | null | undefined,
): string | null {
  if (mode === 'HORA_FIJA') {
    if (parseTimeToMinutes(departureTime) === null) {
      return 'Debe ingresar una hora de salida válida en formato HH:MM'
    }
    return null
  }

  const startMins = parseTimeToMinutes(startTime)
  const endMins = parseTimeToMinutes(endTime)
  if (startMins === null) {
    return 'Debe ingresar una hora de inicio válida en formato HH:MM'
  }
  if (endMins === null) {
    return 'Debe ingresar una hora de fin válida en formato HH:MM'
  }
  const intervalErr = getIntervalMinutesError(intervalMinutes)
  if (intervalErr) return intervalErr

  const intervalNum = Number(String(intervalMinutes).trim())
  if (endMins < startMins + intervalNum) {
    return `La hora de fin debe permitir al menos ${MIN_SALIDAS_INTERVALO} salidas en el día`
  }
  return null
}

export function getFrequencyWeekdaysError(weekdays: number[]): string | null {
  if (!Array.isArray(weekdays) || weekdays.length === 0) {
    return 'Debe seleccionar al menos un día de operación'
  }
  const valid = weekdays.every((d) => Number.isInteger(d) && d >= 1 && d <= 7)
  if (!valid) {
    return 'Los días seleccionados no son válidos'
  }
  return null
}

export function getEcuadorTodayIso(now: Date = new Date()): string {
  // Ecuador fixed timezone UTC-5 (America/Guayaquil, no DST)
  const ecuadorMs = now.getTime() - 5 * 60 * 60 * 1000
  const ecDate = new Date(ecuadorMs)
  const yyyy = ecDate.getUTCFullYear()
  const mm = String(ecDate.getUTCMonth() + 1).padStart(2, '0')
  const dd = String(ecDate.getUTCDate()).padStart(2, '0')
  return `${yyyy}-${mm}-${dd}`
}

export function getEcuadorTomorrowIso(now: Date = new Date()): string {
  const tomorrow = new Date(now.getTime() + 24 * 60 * 60 * 1000)
  return getEcuadorTodayIso(tomorrow)
}

export function getFrequencyValidityError(
  validFrom: string | null | undefined,
  validUntil: string | null | undefined,
  isCreate: boolean,
  todayIso: string = getEcuadorTodayIso(),
): string | null {
  const fromStr = (validFrom ?? '').trim()
  if (!fromStr) {
    return 'La fecha de inicio de vigencia es obligatoria'
  }
  if (isCreate && fromStr < todayIso) {
    return 'La fecha de inicio de vigencia no puede ser anterior a hoy'
  }
  const untilStr = (validUntil ?? '').trim()
  if (untilStr && untilStr < fromStr) {
    return 'La fecha de fin de vigencia no puede ser anterior a la fecha de inicio'
  }
  return null
}

export function getGenerationDaysError(raw: string | number | null | undefined): string | null {
  if (raw === null || raw === undefined || String(raw).trim() === '') {
    return 'La cantidad de días es obligatoria'
  }
  const num = Number(String(raw).trim())
  if (!Number.isInteger(num) || num < GENERACION_DIAS_MIN || num > GENERACION_DIAS_MAX) {
    return `La cantidad de días debe estar entre ${GENERACION_DIAS_MIN} y ${GENERACION_DIAS_MAX}`
  }
  return null
}

export function getTripReasonError(
  reason: string | null | undefined,
  required: boolean = true,
): string | null {
  const trimmed = (reason ?? '').trim()
  if (!trimmed) {
    return required ? 'El motivo es obligatorio' : null
  }
  if (trimmed.length < MOTIVO_TURNO_MIN_LEN || trimmed.length > MOTIVO_TURNO_MAX_LEN) {
    return `El motivo debe tener entre ${MOTIVO_TURNO_MIN_LEN} y ${MOTIVO_TURNO_MAX_LEN} caracteres`
  }
  return null
}

export function getEmergencyReasonError(reason: string | null | undefined): string | null {
  const trimmed = (reason ?? '').trim()
  if (!trimmed) {
    return 'El motivo de emergencia es obligatorio'
  }
  if (
    trimmed.length < MOTIVO_BAJA_EMERGENCIA_MIN_LEN ||
    trimmed.length > MOTIVO_BAJA_EMERGENCIA_MAX_LEN
  ) {
    return `El motivo de emergencia debe tener entre ${MOTIVO_BAJA_EMERGENCIA_MIN_LEN} y ${MOTIVO_BAJA_EMERGENCIA_MAX_LEN} caracteres`
  }
  return null
}

export function getEmergencyConfirmationError(text: string | null | undefined): string | null {
  if ((text ?? '').trim() !== CONFIRMACION_BAJA_EMERGENCIA) {
    return `Debe escribir exactamente ${CONFIRMACION_BAJA_EMERGENCIA} para continuar`
  }
  return null
}

export function getSeatBlockReasonError(reason: string | null | undefined): string | null {
  const trimmed = (reason ?? '').trim()
  if (!trimmed) {
    return 'El motivo de bloqueo es obligatorio'
  }
  if (trimmed.length > MOTIVO_BLOQUEO_ASIENTO_MAX_LEN) {
    return `El motivo de bloqueo no puede superar ${MOTIVO_BLOQUEO_ASIENTO_MAX_LEN} caracteres`
  }
  return null
}

function toEcuadorShiftedDate(iso: string | Date): Date | null {
  const parsed = typeof iso === 'string' ? new Date(iso) : iso
  if (Number.isNaN(parsed.getTime())) return null
  return new Date(parsed.getTime() - 5 * 60 * 60 * 1000)
}

export function formatEcuadorDateTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const ec = toEcuadorShiftedDate(iso)
  if (!ec) return iso
  const dd = String(ec.getUTCDate()).padStart(2, '0')
  const mm = String(ec.getUTCMonth() + 1).padStart(2, '0')
  const yyyy = ec.getUTCFullYear()
  const hh = String(ec.getUTCHours()).padStart(2, '0')
  const min = String(ec.getUTCMinutes()).padStart(2, '0')
  return `${dd}/${mm}/${yyyy} ${hh}:${min}`
}

export function formatEcuadorTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const ec = toEcuadorShiftedDate(iso)
  if (!ec) return iso
  const hh = String(ec.getUTCHours()).padStart(2, '0')
  const min = String(ec.getUTCMinutes()).padStart(2, '0')
  return `${hh}:${min}`
}

export function toEcuadorDateTimeLocalInput(iso: string | null | undefined): string {
  if (!iso) return ''
  const ec = toEcuadorShiftedDate(iso)
  if (!ec) return ''
  const yyyy = ec.getUTCFullYear()
  const mm = String(ec.getUTCMonth() + 1).padStart(2, '0')
  const dd = String(ec.getUTCDate()).padStart(2, '0')
  const hh = String(ec.getUTCHours()).padStart(2, '0')
  const min = String(ec.getUTCMinutes()).padStart(2, '0')
  return `${yyyy}-${mm}-${dd}T${hh}:${min}`
}
