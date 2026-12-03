import { apiClient } from './api-client'

export type AdjustmentRowStatus = 'CAMBIA' | 'SIN_CAMBIO' | 'FUERA_DE_RANGO'
export type OmissionReason = 'SIN_PRECIO' | 'INACTIVA' | 'COOPERATIVA_INACTIVA'

export interface RoutePriceItem {
  id: number
  cooperativa_id: number | null
  origin_id: number
  destination_id: number
  origin_name?: string | null
  destination_name?: string | null
  name: string
  distance_km: string | number
  estimated_time_minutes: number
  current_price: string | number | null
  is_active: boolean
  adoption_id?: number | null
  adoption_is_active?: boolean | null
  updated_at: string
}

export interface CooperativaSpecificPricesGroup {
  cooperativa_id: number
  cooperativa_name: string
  cooperativa_is_active: boolean
  routes: RoutePriceItem[]
}

export interface CooperativaPricingContext {
  cooperativa_id: number
  cooperativa_name: string
  cooperativa_is_active: boolean
}

export interface PriceFixedPayload {
  price: string | number
  reason?: string | null
}

export interface AdjustmentPreviewPayload {
  percentage: string | number
  reason?: string | null
}

export interface AdjustmentPreviewRow {
  route_id: number
  route_name: string
  scope_label?: string
  cooperativa_id?: number | null
  cooperativa_name?: string | null
  origin_name?: string | null
  destination_name?: string | null
  current_price: string | number
  calculated_price: string | number
  new_price: string | number
  status: AdjustmentRowStatus
  error_message?: string | null
}

export interface OmittedRouteInfo {
  route_id: number
  route_name: string
  omission_reason: OmissionReason
  cooperativa_name?: string | null
}

export interface AdjustmentPreviewResponse {
  percentage: string | number
  operation_id: string
  version: string
  rows: AdjustmentPreviewRow[]
  omitted_routes: OmittedRouteInfo[]
  omitted_without_price_count: number
  omitted_inactive_count: number
  omitted_inactive_cooperativa_count?: number
  changed_count: number
  unchanged_count: number
  out_of_range_count: number
  can_confirm: boolean
}

export interface AdjustmentConfirmPayload {
  percentage: string | number
  operation_id: string
  version: string
  reason?: string | null
}

export interface AdjustmentConfirmResponse {
  operation_id: string
  percentage: string | number
  applied_count: number
  unchanged_count: number
  message: string
}

export type RollbackRowStatus =
  | 'RESTAURA'
  | 'OMITIDA_MODIFICADA'
  | 'OMITIDA_INACTIVA'
  | 'OMITIDA_COOPERATIVA_INACTIVA'

export interface LastReversibleOperation {
  has_reversible: boolean
  operation_id?: string | null
  percentage?: string | number | null
  affected_routes?: number | null
  reason?: string | null
  created_by_name?: string | null
  created_at?: string | null
}

export interface RollbackPreviewRow {
  route_id: number
  route_name: string
  scope_label?: string
  cooperativa_id?: number | null
  cooperativa_name?: string | null
  origin_name?: string | null
  destination_name?: string | null
  current_price: string | number | null
  adjusted_price: string | number
  restored_price: string | number
  status: RollbackRowStatus
  omission_message?: string | null
}

export interface RollbackPreviewResponse {
  target_operation_id: string
  revert_operation_id: string
  version: string
  original_percentage: string | number
  original_created_at: string
  original_reason?: string | null
  rows: RollbackPreviewRow[]
  restorable_count: number
  omitted_modified_count: number
  omitted_inactive_count: number
  can_confirm: boolean
}

export interface RollbackConfirmPayload {
  target_operation_id: string
  revert_operation_id: string
  version: string
  reason?: string | null
}

export interface RollbackConfirmResponse {
  target_operation_id: string
  revert_operation_id: string
  restored_count: number
  omitted_count: number
  message: string
}

export interface PriceHistoryItem {
  id: number
  route_id: number
  previous_price: string | number | null
  new_price: string | number
  change_type: 'FIJO' | 'PORCENTAJE' | 'REVERSION'
  percentage?: string | number | null
  reason?: string | null
  operation_id?: string | null
  changed_by_user_id?: number | null
  changed_by_name?: string | null
  created_at: string
}

export interface PriceHistoryResponse {
  route_id: number
  route_name: string
  current_price: string | number | null
  items: PriceHistoryItem[]
}

export interface RoutePriceFilters {
  origin_id?: number
  destination_id?: number
  is_active?: boolean
  has_price?: boolean
}

function buildFilterParams(filters: RoutePriceFilters): Record<string, string | number | boolean> {
  const params: Record<string, string | number | boolean> = {}
  if (filters.origin_id !== undefined) params.origin_id = filters.origin_id
  if (filters.destination_id !== undefined) params.destination_id = filters.destination_id
  if (filters.is_active !== undefined) params.is_active = filters.is_active
  if (filters.has_price !== undefined) params.has_price = filters.has_price
  return params
}

// -------------------------------------------------------------
// ADMIN_GENERAL - Precios Generales
// -------------------------------------------------------------
export async function getGeneralRoutePrices(
  filters: RoutePriceFilters = {},
): Promise<RoutePriceItem[]> {
  return apiClient<RoutePriceItem[]>('/precios-generales/rutas', 'GET', {
    params: buildFilterParams(filters),
  })
}

export async function setGeneralRouteFixedPrice(
  routeId: number,
  payload: PriceFixedPayload,
): Promise<RoutePriceItem> {
  return apiClient<RoutePriceItem>(`/precios-generales/rutas/${routeId}/precio`, 'PUT', {
    body: payload,
  })
}

export async function previewGeneralAdjustment(
  payload: AdjustmentPreviewPayload,
): Promise<AdjustmentPreviewResponse> {
  return apiClient<AdjustmentPreviewResponse>('/precios-generales/ajuste/vista-previa', 'POST', {
    body: payload,
  })
}

export async function confirmGeneralAdjustment(
  payload: AdjustmentConfirmPayload,
): Promise<AdjustmentConfirmResponse> {
  return apiClient<AdjustmentConfirmResponse>('/precios-generales/ajuste/confirmar', 'POST', {
    body: payload,
  })
}

export async function getGeneralLastReversibleAdjustment(): Promise<LastReversibleOperation> {
  return apiClient<LastReversibleOperation>('/precios-generales/ajuste/ultimo-reversible', 'GET')
}

export async function previewGeneralRollback(): Promise<RollbackPreviewResponse> {
  return apiClient<RollbackPreviewResponse>(
    '/precios-generales/ajuste/reversion/vista-previa',
    'POST',
  )
}

export async function confirmGeneralRollback(
  payload: RollbackConfirmPayload,
): Promise<RollbackConfirmResponse> {
  return apiClient<RollbackConfirmResponse>(
    '/precios-generales/ajuste/reversion/confirmar',
    'POST',
    {
      body: payload,
    },
  )
}

export async function getGeneralRoutePriceHistory(routeId: number): Promise<PriceHistoryResponse> {
  return apiClient<PriceHistoryResponse>(`/precios-generales/rutas/${routeId}/historial`, 'GET')
}

export async function getSpecificRoutesPricesSupervision(): Promise<
  CooperativaSpecificPricesGroup[]
> {
  return apiClient<CooperativaSpecificPricesGroup[]>('/precios-generales/especificas', 'GET')
}

export async function getSpecificRoutePriceHistorySupervision(
  routeId: number,
): Promise<PriceHistoryResponse> {
  return apiClient<PriceHistoryResponse>(
    `/precios-generales/especificas/${routeId}/historial`,
    'GET',
  )
}

// -------------------------------------------------------------
// ADMIN_COOPERATIVA - Precios de Cooperativa
// -------------------------------------------------------------
export async function getCooperativaPricingContext(): Promise<CooperativaPricingContext> {
  return apiClient<CooperativaPricingContext>('/precios-cooperativa/contexto', 'GET')
}

export async function getAdoptedGeneralRoutePrices(): Promise<RoutePriceItem[]> {
  return apiClient<RoutePriceItem[]>('/precios-cooperativa/generales', 'GET')
}

export async function getAdoptedGeneralRoutePriceHistory(
  routeId: number,
): Promise<PriceHistoryResponse> {
  return apiClient<PriceHistoryResponse>(
    `/precios-cooperativa/generales/${routeId}/historial`,
    'GET',
  )
}

export async function getCooperativaSpecificRoutePrices(
  filters: RoutePriceFilters = {},
): Promise<RoutePriceItem[]> {
  return apiClient<RoutePriceItem[]>('/precios-cooperativa/rutas', 'GET', {
    params: buildFilterParams(filters),
  })
}

export async function getCooperativaSpecificRoutePriceHistory(
  routeId: number,
): Promise<PriceHistoryResponse> {
  return apiClient<PriceHistoryResponse>(`/precios-cooperativa/rutas/${routeId}/historial`, 'GET')
}

export async function setCooperativaSpecificRouteFixedPrice(
  routeId: number,
  payload: PriceFixedPayload,
): Promise<RoutePriceItem> {
  return apiClient<RoutePriceItem>(`/precios-cooperativa/rutas/${routeId}/precio`, 'PUT', {
    body: payload,
  })
}

export async function previewCooperativaAdjustment(
  payload: AdjustmentPreviewPayload,
): Promise<AdjustmentPreviewResponse> {
  return apiClient<AdjustmentPreviewResponse>('/precios-cooperativa/ajuste/vista-previa', 'POST', {
    body: payload,
  })
}

export async function confirmCooperativaAdjustment(
  payload: AdjustmentConfirmPayload,
): Promise<AdjustmentConfirmResponse> {
  return apiClient<AdjustmentConfirmResponse>('/precios-cooperativa/ajuste/confirmar', 'POST', {
    body: payload,
  })
}

export async function getCooperativaLastReversibleAdjustment(): Promise<LastReversibleOperation> {
  return apiClient<LastReversibleOperation>('/precios-cooperativa/ajuste/ultimo-reversible', 'GET')
}

export async function previewCooperativaRollback(): Promise<RollbackPreviewResponse> {
  return apiClient<RollbackPreviewResponse>(
    '/precios-cooperativa/ajuste/reversion/vista-previa',
    'POST',
  )
}

export async function confirmCooperativaRollback(
  payload: RollbackConfirmPayload,
): Promise<RollbackConfirmResponse> {
  return apiClient<RollbackConfirmResponse>(
    '/precios-cooperativa/ajuste/reversion/confirmar',
    'POST',
    {
      body: payload,
    },
  )
}
