import { apiClient } from './api-client'
import type { FareAdjustmentType } from '@/lib/pricing-validators'

export interface CooperativaFare {
  id: number
  cooperativa_id: number
  name: string
  adjustment_type: FareAdjustmentType
  percentage: string | number
  signed_percentage: string | number
  formatted_percentage: string
  requires_verification: boolean
  conditions?: string | null
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface CooperativaFarePayload {
  name: string
  adjustment_type: FareAdjustmentType
  percentage: string | number
  requires_verification: boolean
  conditions?: string | null
}

export async function getCooperativaFares(): Promise<CooperativaFare[]> {
  return apiClient<CooperativaFare[]>('/tarifas-cooperativa', 'GET')
}

export async function createCooperativaFare(
  payload: CooperativaFarePayload,
): Promise<CooperativaFare> {
  return apiClient<CooperativaFare>('/tarifas-cooperativa', 'POST', {
    body: payload,
  })
}

export async function updateCooperativaFare(
  fareId: number,
  payload: CooperativaFarePayload,
): Promise<CooperativaFare> {
  return apiClient<CooperativaFare>(`/tarifas-cooperativa/${fareId}`, 'PUT', {
    body: payload,
  })
}

export async function updateCooperativaFareStatus(
  fareId: number,
  isActive: boolean,
): Promise<CooperativaFare> {
  return apiClient<CooperativaFare>(`/tarifas-cooperativa/${fareId}/estado`, 'PATCH', {
    body: { is_active: isActive },
  })
}
