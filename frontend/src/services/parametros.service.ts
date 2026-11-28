import { apiClient } from './api-client'

export interface NationalFare {
  id: number
  code: string
  name: string
  discount_percentage: string | number
  legal_basis: string
  legal_url?: string | null
  secondary_legal_url?: string | null
}

export interface TerminalFee {
  id: number
  code: string
  name: string
  passenger_group: string
  amount: string | number
  legal_basis: string
  legal_url?: string | null
  notes?: string | null
}

export interface TerminalParametersResponse {
  national_fares: NationalFare[]
  terminal_fees: TerminalFee[]
}

export async function getTerminalParameters(): Promise<TerminalParametersResponse> {
  return apiClient<TerminalParametersResponse>('/parametros-tarifarios', 'GET')
}
