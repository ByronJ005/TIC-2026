import { apiClient } from './api-client'
import type {
  AffectedCause,
  AffectedTripAction,
  AffectedTripBatchAction,
  ChainedAssignmentMode,
  FrequencyMode,
  FrequencyStatus,
  SeatBlockOrigin,
  ServiceCategory,
  TripSeatStatus,
  TripStatus,
  TripType,
} from '@/lib/turnos-validators'

// ------------------------------------------------------------------
// Frequencies (RF-19)
// ------------------------------------------------------------------
export interface FrequencyItem {
  id: number
  cooperativa_id: number
  route_id: number
  route_name: string | null
  origin_name: string | null
  destination_name: string | null
  mode: FrequencyMode
  departure_time: string | null
  start_time: string | null
  end_time: string | null
  interval_minutes: number | null
  weekdays: number[]
  valid_from: string
  valid_until: string | null
  service_category: ServiceCategory
  surcharge_fare_id: number | null
  surcharge_fare_name: string | null
  surcharge_percentage: string | number | null
  is_active: boolean
  status: FrequencyStatus
  estimated_daily_departures: number
  route_locked: boolean
  created_at: string
  updated_at: string
}

export interface FrequencyListResponse {
  items: FrequencyItem[]
  total: number
  cooperativa_is_active?: boolean
}

export interface FrequencyFilters {
  route_id?: number
  mode?: FrequencyMode | ''
  service_category?: ServiceCategory | ''
  status?: FrequencyStatus | ''
}

export interface FrequencyPayload {
  route_id: number
  mode: FrequencyMode
  departure_time?: string | null
  start_time?: string | null
  end_time?: string | null
  interval_minutes?: number | null
  weekdays: number[]
  valid_from: string
  valid_until?: string | null
  service_category: ServiceCategory
  surcharge_fare_id?: number | null
}

// ------------------------------------------------------------------
// Trips & Mass Generation (RF-19)
// ------------------------------------------------------------------
export interface TripItem {
  id: number
  cooperativa_id: number
  route_id: number
  route_name: string | null
  origin_id: number | null
  destination_id: number | null
  origin_name: string | null
  destination_name: string | null
  frequency_id: number | null
  origin_trip_id: number | null
  paired_trip_id: number | null
  bus_id: number | null
  bus_number: number | null
  bus_plate: string | null
  bus_seat_count: number | null
  original_bus_id: number | null
  original_bus_number: number | null
  original_bus_plate: string | null
  original_bus_seat_count: number | null
  departure_at: string
  scheduled_at: string
  estimated_arrival_at: string
  local_date: string
  trip_type: TripType
  status: TripStatus
  stored_status: TripStatus
  effective_status: TripStatus
  service_category: ServiceCategory
  surcharge_fare_id: number | null
  surcharge_fare_name: string | null
  surcharge_percentage: string | number | null
  route_current_price: string | number | null
  reason: string | null
  affected_cause: AffectedCause | null
  cancel_reason: string | null
  generation_batch_id: string | null
  active_reservations_count: number
  total_seats: number
  available_seats: number
  blocked_seats: number
  reserved_seats: number
  sold_seats: number
  online_sales_closes_at: string
  payment_closes_at: string
  direct_sale_only_from_at: string
  can_sell_online: boolean
  can_sell_at_counter: boolean
  can_reserve_unpaid_at_counter: boolean
  direct_sale_only_at_counter: boolean
  continuity_warnings: string[]
  created_at: string
  updated_at: string
}

export interface TripListResponse {
  items: TripItem[]
  total: number
  cooperativa_is_active?: boolean
}

export interface TripFilters {
  date_from?: string
  date_to?: string
  all_dates?: boolean
  route_id?: number
  bus_id?: number
  bus_search?: string
  status?: TripStatus | ''
  trip_type?: TripType | ''
  service_category?: ServiceCategory | ''
  frequency_id?: number
}

export interface TripGeneratePayload {
  frequency_ids?: number[] | null
  start_date?: string | null
  days_count: number
  chain_assignment_mode?: ChainedAssignmentMode | null
  chain_bus_id?: number | null
}

export interface TripGenerateSkippedItem {
  frequency_id: number
  route_id: number
  local_date: string
  scheduled_at: string
  reason_code: string
}

export interface TripGenerateRejectedItem {
  frequency_id: number
  route_id: number
  reason_code: string
  message: string
}

export interface TripGenerateSummaryResponse {
  generation_batch_id: string
  created_count: number
  created_trip_ids: number[]
  skipped_count: number
  skipped_by_reason: Record<string, number>
  skipped_items: TripGenerateSkippedItem[]
  rejected_count: number
  rejected_items: TripGenerateRejectedItem[]
  assigned_bus_count: number
  unassigned_bus_count: number
}

export interface TripCreateExtraPayload {
  route_id: number
  departure_at: string
  service_category: ServiceCategory
  surcharge_fare_id?: number | null
  reason: string
  bus_id?: number | null
  acknowledge_continuity_warning?: boolean
}

export interface TripUpdatePayload {
  departure_at?: string | null
  service_category?: ServiceCategory | null
  surcharge_fare_id?: number | null
  clear_surcharge_fare?: boolean
  reason?: string | null
  acknowledge_continuity_warning?: boolean
}

// ------------------------------------------------------------------
// Bus Assignment, Pairs & Trip Seats (RF-20)
// ------------------------------------------------------------------
export interface EligibleBusCandidate {
  bus_id: number
  bus_number: number
  plate: string
  bus_type: string
  seat_count: number
  active_seats_count: number
  status: string
  logical_location_id: number | null
  logical_location_unknown: boolean
  has_continuity_warning: boolean
  continuity_warnings: string[]
}

export interface EligibleBusListResponse {
  items: EligibleBusCandidate[]
  suggest_cancel: boolean
}

export interface TripBusAssignManualPayload {
  bus_id: number
  acknowledge_continuity_warning?: boolean
}

export interface TripBusBatchDirectPayload {
  trip_ids: number[]
  bus_id: number
  acknowledge_continuity_warning?: boolean
}

export interface TripBatchAssignItemResult {
  trip_id: number
  assigned: boolean
  bus_id: number | null
  bus_number: number | null
  bus_plate: string | null
  reason_code: string | null
  message: string | null
  continuity_warnings: string[]
}

export interface TripBatchAssignmentResponse {
  operation_id: string
  assigned_count: number
  unassigned_count: number
  results: TripBatchAssignItemResult[]
}

export interface TripBusReplacePayload {
  bus_id: number
  reason?: string | null
  acknowledge_continuity_warning?: boolean
}

export interface TripSeatItem {
  id: number
  trip_id: number
  seat_number: number
  floor: number
  status: TripSeatStatus
  block_reason: string | null
  block_origin: SeatBlockOrigin | null
  blocked_by_user_id: number | null
  blocked_at: string | null
}

export interface TripSeatMapResponse {
  trip_id: number
  bus_id: number | null
  bus_type: string | null
  first_floor_seat_count: number | null
  total_seats: number
  available_seats: number
  blocked_seats: number
  reserved_seats: number
  sold_seats: number
  seats: TripSeatItem[]
}

// ------------------------------------------------------------------
// Lifecycle & Affected Trips (RF-21)
// ------------------------------------------------------------------
export interface TripCancelPayload {
  reason: string
}

export interface TripBatchCancelPayload {
  trip_ids: number[]
  reason: string
}

export interface TripBatchCancelItemResult {
  trip_id: number
  cancelled: boolean
  message: string | null
}

export interface TripBatchCancelResponse {
  operation_id: string
  cancelled_count: number
  rejected_count: number
  results: TripBatchCancelItemResult[]
}

export interface TripInterruptPayload {
  reason: string
}

export interface AffectedTripFilters {
  affected_cause?: AffectedCause | ''
  route_id?: number
  date_from?: string
  date_to?: string
}

export interface AffectedTripResolvePayload {
  action: AffectedTripAction
  bus_id?: number | null
  departure_at?: string | null
  reason?: string | null
  acknowledge_continuity_warning?: boolean
}

export interface AffectedTripBatchResolvePayload {
  trip_ids: number[]
  action: AffectedTripBatchAction
  days_offset?: number | null
  reason?: string | null
}

export interface AffectedTripBatchItemResult {
  trip_id: number
  resolved: boolean
  new_status: TripStatus | null
  message: string | null
}

export interface AffectedTripBatchResolveResponse {
  operation_id: string
  resolved_count: number
  rejected_count: number
  results: AffectedTripBatchItemResult[]
}

// ------------------------------------------------------------------
// Frequency API calls
// ------------------------------------------------------------------
export async function getFrequencies(
  filters: FrequencyFilters = {},
): Promise<FrequencyListResponse> {
  const params: Record<string, string | number | boolean> = {}
  if (filters.route_id) params.route_id = filters.route_id
  if (filters.mode) params.mode = filters.mode
  if (filters.service_category) params.service_category = filters.service_category
  if (filters.status) params.status = filters.status

  return apiClient<FrequencyListResponse>('/frecuencias', 'GET', {
    params: Object.keys(params).length > 0 ? params : undefined,
  })
}

export async function getFrequencyById(frequencyId: number): Promise<FrequencyItem> {
  return apiClient<FrequencyItem>(`/frecuencias/${frequencyId}`, 'GET')
}

export async function createFrequency(payload: FrequencyPayload): Promise<FrequencyItem> {
  return apiClient<FrequencyItem>('/frecuencias', 'POST', { body: payload })
}

export async function updateFrequency(
  frequencyId: number,
  payload: FrequencyPayload,
): Promise<FrequencyItem> {
  return apiClient<FrequencyItem>(`/frecuencias/${frequencyId}`, 'PUT', { body: payload })
}

export async function updateFrequencyStatus(
  frequencyId: number,
  isActive: boolean,
): Promise<FrequencyItem> {
  return apiClient<FrequencyItem>(`/frecuencias/${frequencyId}/estado`, 'PATCH', {
    body: { is_active: isActive },
  })
}

// ------------------------------------------------------------------
// Trip & Generation API calls
// ------------------------------------------------------------------
export async function getTrips(filters: TripFilters = {}): Promise<TripListResponse> {
  const params: Record<string, string | number | boolean> = {}
  if (filters.date_from) params.date_from = filters.date_from
  if (filters.date_to) params.date_to = filters.date_to
  if (filters.all_dates !== undefined) params.all_dates = filters.all_dates
  if (filters.route_id) params.route_id = filters.route_id
  if (filters.bus_id) params.bus_id = filters.bus_id
  if (filters.bus_search?.trim()) params.bus_search = filters.bus_search.trim()
  if (filters.status) params.status = filters.status
  if (filters.trip_type) params.trip_type = filters.trip_type
  if (filters.service_category) params.service_category = filters.service_category
  if (filters.frequency_id) params.frequency_id = filters.frequency_id

  return apiClient<TripListResponse>('/turnos', 'GET', {
    params: Object.keys(params).length > 0 ? params : undefined,
  })
}

export async function getTripById(tripId: number): Promise<TripItem> {
  return apiClient<TripItem>(`/turnos/${tripId}`, 'GET')
}

export async function generateTrips(
  payload: TripGeneratePayload,
): Promise<TripGenerateSummaryResponse> {
  return apiClient<TripGenerateSummaryResponse>('/turnos/generar', 'POST', { body: payload })
}

export async function createExtraTrip(payload: TripCreateExtraPayload): Promise<TripItem> {
  return apiClient<TripItem>('/turnos/extra', 'POST', { body: payload })
}

export async function updateTrip(tripId: number, payload: TripUpdatePayload): Promise<TripItem> {
  return apiClient<TripItem>(`/turnos/${tripId}`, 'PUT', { body: payload })
}

// ------------------------------------------------------------------
// Bus Assignment & Pair API calls
// ------------------------------------------------------------------
export async function getEligibleBuses(
  tripId: number,
  forReplacement: boolean = false,
): Promise<EligibleBusListResponse> {
  return apiClient<EligibleBusListResponse>(`/turnos/${tripId}/buses-elegibles`, 'GET', {
    params: { for_replacement: forReplacement },
  })
}

export async function assignManualBus(
  tripId: number,
  payload: TripBusAssignManualPayload,
): Promise<TripItem> {
  return apiClient<TripItem>(`/turnos/${tripId}/asignar-bus`, 'POST', { body: payload })
}

export async function assignDirectBatch(
  payload: TripBusBatchDirectPayload,
): Promise<TripBatchAssignmentResponse> {
  return apiClient<TripBatchAssignmentResponse>('/turnos/asignar-lote-directo', 'POST', {
    body: payload,
  })
}

export async function replaceTripBus(
  tripId: number,
  payload: TripBusReplacePayload,
): Promise<TripItem> {
  return apiClient<TripItem>(`/turnos/${tripId}/reemplazar-bus`, 'POST', { body: payload })
}

export async function unassignTripBus(tripId: number): Promise<TripItem> {
  return apiClient<TripItem>(`/turnos/${tripId}/desasignar-bus`, 'POST')
}

export async function linkTripPair(tripId: number, returnTripId: number): Promise<TripItem> {
  return apiClient<TripItem>(`/turnos/${tripId}/par`, 'POST', {
    body: { return_trip_id: returnTripId },
  })
}

export async function unlinkTripPair(tripId: number): Promise<TripItem> {
  return apiClient<TripItem>(`/turnos/${tripId}/par`, 'DELETE')
}

// ------------------------------------------------------------------
// Trip Seats API calls
// ------------------------------------------------------------------
export async function getTripSeats(tripId: number): Promise<TripSeatMapResponse> {
  return apiClient<TripSeatMapResponse>(`/turnos/${tripId}/asientos`, 'GET')
}

export async function blockTripSeat(
  tripId: number,
  seatNumber: number,
  reason: string,
): Promise<TripSeatItem> {
  return apiClient<TripSeatItem>(`/turnos/${tripId}/asientos/${seatNumber}/bloquear`, 'PATCH', {
    body: { reason },
  })
}

export async function unblockTripSeat(
  tripId: number,
  seatNumber: number,
): Promise<TripSeatItem> {
  return apiClient<TripSeatItem>(`/turnos/${tripId}/asientos/${seatNumber}/desbloquear`, 'PATCH')
}

// ------------------------------------------------------------------
// Lifecycle & Affected Trips API calls
// ------------------------------------------------------------------
export async function cancelTrip(tripId: number, payload: TripCancelPayload): Promise<TripItem> {
  return apiClient<TripItem>(`/turnos/${tripId}/cancelar`, 'POST', { body: payload })
}

export async function cancelTripsBatch(
  payload: TripBatchCancelPayload,
): Promise<TripBatchCancelResponse> {
  return apiClient<TripBatchCancelResponse>('/turnos/cancelar-lote', 'POST', { body: payload })
}

export async function interruptTrip(
  tripId: number,
  payload: TripInterruptPayload,
): Promise<TripItem> {
  return apiClient<TripItem>(`/turnos/${tripId}/interrumpir`, 'POST', { body: payload })
}

export async function getAffectedTrips(
  filters: AffectedTripFilters = {},
): Promise<TripListResponse> {
  const params: Record<string, string | number | boolean> = {}
  if (filters.affected_cause) params.affected_cause = filters.affected_cause
  if (filters.route_id) params.route_id = filters.route_id
  if (filters.date_from) params.date_from = filters.date_from
  if (filters.date_to) params.date_to = filters.date_to

  return apiClient<TripListResponse>('/turnos/afectados', 'GET', {
    params: Object.keys(params).length > 0 ? params : undefined,
  })
}

export async function resolveAffectedTrip(
  tripId: number,
  payload: AffectedTripResolvePayload,
): Promise<TripItem> {
  return apiClient<TripItem>(`/turnos/afectados/${tripId}/resolver`, 'POST', { body: payload })
}

export async function resolveAffectedTripsBatch(
  payload: AffectedTripBatchResolvePayload,
): Promise<AffectedTripBatchResolveResponse> {
  return apiClient<AffectedTripBatchResolveResponse>('/turnos/afectados/resolver-lote', 'POST', {
    body: payload,
  })
}
