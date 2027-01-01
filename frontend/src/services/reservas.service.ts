import { API_BASE_URL, apiClient } from '@/services/api-client'

export type FareSource = 'REGULAR' | 'NATIONAL' | 'COOPERATIVA'
export type ReservationStatus = 'RESERVADA' | 'CONFIRMADA' | 'CANCELADA' | 'EXPIRADA'
export type PassengerDocumentType = 'CEDULA' | 'PASAPORTE'

export interface TripFareOption {
  fare_source: FareSource
  fare_id: number | null
  name: string
  discount_percentage: string
  final_price: string | null
  requires_verification: boolean
  conditions: string | null
  legal_basis: string | null
}

export interface PublicTripFaresResponse {
  trip_id: number
  cooperativa_id: number
  effective_price: string | null
  terminal_fee_notice: string
  documentation_notice: string
  options: TripFareOption[]
}

export interface ReservationPassengerPayload {
  seat_number: number
  is_holder: boolean
  first_name: string
  last_name: string
  document_type: PassengerDocumentType
  document_number: string
  fare_source: FareSource
  fare_id: number | null
}

export interface ReservationCreatePayload {
  trip_id: number
  holder_email: string
  holder_phone: string
  passengers: ReservationPassengerPayload[]
}

export interface ReservationPassengerItem {
  id: number
  seat_number: number
  is_holder: boolean
  first_name: string
  last_name: string
  document_type: PassengerDocumentType
  document_number: string
  fare_source: FareSource
  fare_name: string
  discount_percentage: string
  requires_verification: boolean
  fare_conditions: string | null
  base_price: string
  final_price: string
}

export interface ReservationItem {
  id: number
  code: string
  trip_id: number
  cooperativa_id: number
  cooperativa_name: string
  route_name: string
  origin_name: string
  destination_name: string
  departure_at: string
  estimated_arrival_at: string
  local_date: string
  bus_number: number
  bus_type: string
  service_category: string
  status: ReservationStatus
  holder_email: string
  holder_phone: string
  seat_count: number
  total_amount: string
  payment_closes_at: string
  expired_at: string | null
  created_at: string
  requires_documentation_notice: boolean
  terminal_fee_notice: string
  passengers: ReservationPassengerItem[]
}

export interface ReservationListResponse {
  items: ReservationItem[]
  total: number
}

export function getPublicTripFares(tripId: number): Promise<PublicTripFaresResponse> {
  return apiClient<PublicTripFaresResponse>(`/catalogo/turnos/${tripId}/tarifas`)
}

export function getSeatMapStreamUrl(tripId: number): string {
  return `${API_BASE_URL}/catalogo/turnos/${tripId}/asientos/stream`
}

export function createReservation(payload: ReservationCreatePayload): Promise<ReservationItem> {
  return apiClient<ReservationItem>('/reservas', 'POST', { body: payload })
}

export function getMyReservations(): Promise<ReservationListResponse> {
  return apiClient<ReservationListResponse>('/reservas/mias')
}

export function getMyReservationById(reservationId: number): Promise<ReservationItem> {
  return apiClient<ReservationItem>(`/reservas/${reservationId}`)
}
