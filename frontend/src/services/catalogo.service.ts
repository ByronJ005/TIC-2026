import { apiClient } from './api-client'

export type PublicSeatStatus = 'DISPONIBLE' | 'RESERVADO' | 'VENDIDO' | 'BLOQUEADO'
export type PublicBusType = 'ESTANDAR' | 'DOBLE_PISO'
export type PublicServiceCategory = 'NORMAL' | 'VIP'
export type PublicFrequencyMode = 'HORA_FIJA' | 'INTERVALO'

export interface PublicCooperativeItem {
  id: number
  name: string
  address: string | null
  phone: string | null
  logo_url: string | null
}

export interface PublicCooperativeListResponse {
  items: PublicCooperativeItem[]
  total: number
}

export interface PublicFrequencyItem {
  id: number
  cooperativa_id: number
  route_id: number
  route_name: string
  origin_id: number
  origin_name: string
  destination_id: number
  destination_name: string
  mode: PublicFrequencyMode
  departure_time: string | null
  start_time: string | null
  end_time: string | null
  interval_minutes: number | null
  weekdays: number[]
  valid_from: string
  valid_until: string | null
  service_category: PublicServiceCategory
}

export interface PublicFrequencyListResponse {
  cooperativa: PublicCooperativeItem
  items: PublicFrequencyItem[]
  total: number
}

export interface PublicLocalityItem {
  id: number
  name: string
}

export interface PublicLocalityListResponse {
  items: PublicLocalityItem[]
  total: number
}

export interface PublicRouteStopItem {
  id: number
  locality_id: number
  locality_name: string
  stop_order: number
}

export interface PublicTripItem {
  id: number
  cooperativa_id: number
  cooperativa_name: string
  cooperativa_logo_url: string | null
  route_id: number
  route_name: string
  origin_id: number
  origin_name: string
  destination_id: number
  destination_name: string
  distance_km: string | number
  estimated_time_minutes: number
  departure_at: string
  estimated_arrival_at: string
  local_date: string
  bus_number: number
  bus_type: PublicBusType
  bus_brand: string | null
  service_category: PublicServiceCategory
  base_price: string | number | null
  surcharge_percentage: string | number | null
  effective_price: string | number | null
  total_seats: number
  available_seats: number
  is_sold_out: boolean
}

export interface PublicTripListResponse {
  items: PublicTripItem[]
  total: number
}

export interface PublicTripDetailResponse extends PublicTripItem {
  stops: PublicRouteStopItem[]
}

export interface PublicTripSeatItem {
  seat_number: number
  floor: number
  status: PublicSeatStatus
}

export interface PublicTripSeatMapResponse {
  trip_id: number
  bus_type: PublicBusType
  first_floor_seat_count: number | null
  total_seats: number
  available_seats: number
  unavailable_seats: number
  reserved_seats: number
  sold_seats: number
  seats: PublicTripSeatItem[]
}

export interface PublicTripSearchParams {
  origin_id: number
  destination_id: number
  date: string
}

export async function getPublicCooperatives(): Promise<PublicCooperativeListResponse> {
  return apiClient<PublicCooperativeListResponse>('/catalogo/cooperativas', 'GET')
}

export async function getPublicCooperativeFrequencies(
  cooperativaId: number,
): Promise<PublicFrequencyListResponse> {
  return apiClient<PublicFrequencyListResponse>(
    `/catalogo/cooperativas/${cooperativaId}/frecuencias`,
    'GET',
  )
}

export async function getPublicLocalities(search = ''): Promise<PublicLocalityListResponse> {
  const params: Record<string, string> = {}
  if (search.trim()) {
    params.search = search.trim()
  }
  return apiClient<PublicLocalityListResponse>('/catalogo/localidades', 'GET', {
    params: Object.keys(params).length > 0 ? params : undefined,
  })
}

export async function searchPublicTrips(
  params: PublicTripSearchParams,
): Promise<PublicTripListResponse> {
  return apiClient<PublicTripListResponse>('/catalogo/turnos', 'GET', {
    params: {
      origin_id: params.origin_id,
      destination_id: params.destination_id,
      date: params.date,
    },
  })
}

export async function getPublicTripDetail(tripId: number): Promise<PublicTripDetailResponse> {
  return apiClient<PublicTripDetailResponse>(`/catalogo/turnos/${tripId}`, 'GET')
}

export async function getPublicTripSeatMap(tripId: number): Promise<PublicTripSeatMapResponse> {
  return apiClient<PublicTripSeatMapResponse>(`/catalogo/turnos/${tripId}/asientos`, 'GET')
}
