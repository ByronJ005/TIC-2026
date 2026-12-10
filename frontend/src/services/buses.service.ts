import { apiClient } from './api-client'
import type { BusStatus, BusType } from '@/lib/bus-validators'

export interface BusItem {
  id: number
  cooperativa_id: number
  bus_number: number
  plate: string
  bus_type: BusType
  seat_count: number
  first_floor_seat_count: number | null
  active_seats_count: number
  brand: string | null
  manufacture_year: number | null
  status: BusStatus
  structure_locked: boolean
  created_at: string
  updated_at: string
}

export interface BusListResponse {
  items: BusItem[]
  total: number
  cooperativa_is_active: boolean
}

export interface BusListFilters {
  search?: string
  status?: BusStatus | ''
  bus_type?: BusType | ''
  offset?: number
  limit?: number
}

export interface BusCreatePayload {
  bus_number: number
  plate: string
  bus_type: BusType
  seat_count: number
  first_floor_seat_count?: number | null
  brand?: string | null
  manufacture_year?: number | null
}

export interface BusUpdatePayload {
  bus_number: number
  plate: string
  brand?: string | null
  manufacture_year?: number | null
  bus_type?: BusType
  seat_count?: number
  first_floor_seat_count?: number | null
}

export interface BusBatchRowPayload {
  bus_number: number
  plate: string
  bus_type: BusType
  seat_count: number
  first_floor_seat_count?: number | null
  brand?: string | null
  manufacture_year?: number | null
}

export interface BusBatchPayload {
  initial_bus_number?: number
  items: BusBatchRowPayload[]
}

export interface BusBatchRowError {
  row_index: number
  errors: Record<string, string>
}

export interface BusBatchErrorDetail {
  message?: string
  row_errors?: BusBatchRowError[]
}

export interface BusBatchCreatedResponse {
  operation_id: string
  created_count: number
  items: BusItem[]
}

export interface BusStatusPayload {
  status: BusStatus
}

export interface BusSeatItem {
  id: number
  bus_id: number
  seat_number: number
  floor: number
  is_active: boolean
}

export interface BusSeatMapResponse {
  bus_id: number
  bus_number: number
  plate: string
  bus_type: BusType
  seat_count: number
  first_floor_seat_count: number | null
  active_seats_count: number
  min_active_seats: number
  seats: BusSeatItem[]
}

export interface BusSeatStatusPayload {
  is_active: boolean
}

export interface BusDeactivationImpactResponse {
  bus_id: number
  can_deactivate: boolean
  has_in_progress_trip: boolean
  future_trips_count: number
  affected_reservations_count: number
}

export interface BusEmergencyDeactivationPayload {
  reason: string
  confirmation_text: string
}

export interface BusEmergencyDeactivationResponse {
  bus_id: number
  bus_number: number
  plate: string
  new_bus_status: BusStatus
  interrupted_trip_ids: number[]
  affected_future_trip_count: number
  can_create_rescue: boolean
}

export async function getBuses(filters: BusListFilters = {}): Promise<BusListResponse> {
  const params: Record<string, string | number | boolean> = {}
  if (filters.search?.trim()) params.search = filters.search.trim()
  if (filters.status) params.status = filters.status
  if (filters.bus_type) params.bus_type = filters.bus_type
  if (filters.offset !== undefined) params.offset = filters.offset
  if (filters.limit !== undefined) params.limit = filters.limit

  return apiClient<BusListResponse>('/buses', 'GET', {
    params: Object.keys(params).length > 0 ? params : undefined,
  })
}

export async function getBusById(busId: number): Promise<BusItem> {
  return apiClient<BusItem>(`/buses/${busId}`, 'GET')
}

export async function createBus(payload: BusCreatePayload): Promise<BusItem> {
  return apiClient<BusItem>('/buses', 'POST', { body: payload })
}

export async function createBusesBatch(
  payload: BusBatchPayload,
): Promise<BusBatchCreatedResponse> {
  return apiClient<BusBatchCreatedResponse>('/buses/lote', 'POST', { body: payload })
}

export async function updateBus(busId: number, payload: BusUpdatePayload): Promise<BusItem> {
  return apiClient<BusItem>(`/buses/${busId}`, 'PUT', { body: payload })
}

export async function updateBusStatus(
  busId: number,
  payload: BusStatusPayload,
): Promise<BusItem> {
  return apiClient<BusItem>(`/buses/${busId}/estado`, 'PATCH', { body: payload })
}

export async function getBusDeactivationImpact(
  busId: number,
): Promise<BusDeactivationImpactResponse> {
  return apiClient<BusDeactivationImpactResponse>(
    `/buses/${busId}/impacto-desactivacion`,
    'GET',
  )
}

export async function emergencyDeactivateBus(
  busId: number,
  payload: BusEmergencyDeactivationPayload,
): Promise<BusEmergencyDeactivationResponse> {
  return apiClient<BusEmergencyDeactivationResponse>(
    `/buses/${busId}/baja-emergencia`,
    'POST',
    { body: payload },
  )
}

export async function getBusSeats(busId: number): Promise<BusSeatMapResponse> {
  return apiClient<BusSeatMapResponse>(`/buses/${busId}/asientos`, 'GET')
}

export async function updateBusSeatStatus(
  busId: number,
  seatNumber: number,
  payload: BusSeatStatusPayload,
): Promise<BusSeatItem> {
  return apiClient<BusSeatItem>(`/buses/${busId}/asientos/${seatNumber}`, 'PATCH', {
    body: payload,
  })
}
