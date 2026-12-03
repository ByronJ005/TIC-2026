import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { ref } from 'vue'
import {
  ERROR_ADJUSTMENT_PERCENTAGE_INVALID,
  ERROR_FARE_DISCOUNT_OUT_OF_RANGE,
  ERROR_FARE_NAME_EMPTY,
  ERROR_FARE_SURCHARGE_OUT_OF_RANGE,
  ERROR_PRICE_NOT_MULTIPLE_OF_STEP,
  ERROR_PRICE_OUT_OF_RANGE,
  formatSignedFarePreview,
  getAdjustmentPercentageError,
  getFareNameError,
  getFarePercentageError,
  getFixedPriceError,
  roundUpToFiveCents,
} from '@/lib/pricing-validators'
import * as apiClientModule from '@/services/api-client'
import {
  confirmGeneralAdjustment,
  confirmGeneralRollback,
  getGeneralLastReversibleAdjustment,
  getGeneralRoutePrices,
  previewGeneralAdjustment,
  previewGeneralRollback,
  setGeneralRouteFixedPrice,
  type RoutePriceItem,
} from '@/services/precios.service'
import {
  createCooperativaFare,
  getCooperativaFares,
  updateCooperativaFareStatus,
} from '@/services/tarifas.service'
import { getTerminalParameters } from '@/services/parametros.service'
import { usePreciosStore } from '@/stores/precios.store'
import { useTarifasStore } from '@/stores/tarifas.store'
import { usePriceForm } from '@/composables/usePriceForm'
import { useBulkAdjustment } from '@/composables/useBulkAdjustment'
import { useRoutePrices } from '@/composables/useRoutePrices'
import { useCooperativaFares } from '@/composables/useCooperativaFares'

describe('Group 6.1 - Integer-cents Pricing & Fare Validators', () => {
  it('validates fixed route prices (range $0.35-$99.95 and multiples of $0.05)', () => {
    expect(getFixedPriceError('0.35')).toBeNull()
    expect(getFixedPriceError('0.75')).toBeNull()
    expect(getFixedPriceError('1.90')).toBeNull()
    expect(getFixedPriceError('99.95')).toBeNull()

    expect(getFixedPriceError('0.30')).toBe(ERROR_PRICE_OUT_OF_RANGE)
    expect(getFixedPriceError('0.15')).toBe(ERROR_PRICE_OUT_OF_RANGE)
    expect(getFixedPriceError('100.00')).toBe(ERROR_PRICE_OUT_OF_RANGE)

    expect(getFixedPriceError('0.67')).toBe(ERROR_PRICE_NOT_MULTIPLE_OF_STEP)
    expect(getFixedPriceError('2.99')).toBe(ERROR_PRICE_NOT_MULTIPLE_OF_STEP)
    expect(getFixedPriceError('1.904')).toBe(ERROR_PRICE_NOT_MULTIPLE_OF_STEP)
  })

  it('rounds upward commercially to multiples of $0.05 without float drift', () => {
    expect(roundUpToFiveCents('1.848')).toBe('1.85')
    expect(roundUpToFiveCents('1.904')).toBe('1.95')
    expect(roundUpToFiveCents('1.40')).toBe('1.40')
    expect(roundUpToFiveCents('0.35')).toBe('0.35')
  })

  it('validates bulk adjustment percentage range (1% to +200%)', () => {
    expect(getAdjustmentPercentageError('1')).toBeNull()
    expect(getAdjustmentPercentageError('12.5')).toBeNull()
    expect(getAdjustmentPercentageError('200')).toBeNull()

    expect(getAdjustmentPercentageError('0')).toBe(ERROR_ADJUSTMENT_PERCENTAGE_INVALID)
    expect(getAdjustmentPercentageError('0.99')).toBe(ERROR_ADJUSTMENT_PERCENTAGE_INVALID)
    expect(getAdjustmentPercentageError('-10')).toBe(ERROR_ADJUSTMENT_PERCENTAGE_INVALID)
    expect(getAdjustmentPercentageError('-50')).toBe(ERROR_ADJUSTMENT_PERCENTAGE_INVALID)
    expect(getAdjustmentPercentageError('200.01')).toBe(ERROR_ADJUSTMENT_PERCENTAGE_INVALID)
  })

  it('validates cooperative fare names, ranges by type, and automatic sign preview', () => {
    expect(getFareNameError('   ')).toBe(ERROR_FARE_NAME_EMPTY)
    expect(getFareNameError('Servicio VIP')).toBeNull()

    expect(getFarePercentageError('DESCUENTO', '15')).toBeNull()
    expect(getFarePercentageError('DESCUENTO', '100')).toBeNull()
    expect(getFarePercentageError('DESCUENTO', '101')).toBe(ERROR_FARE_DISCOUNT_OUT_OF_RANGE)

    expect(getFarePercentageError('RECARGO', '25')).toBeNull()
    expect(getFarePercentageError('RECARGO', '200')).toBeNull()
    expect(getFarePercentageError('RECARGO', '201')).toBe(ERROR_FARE_SURCHARGE_OUT_OF_RANGE)

    expect(formatSignedFarePreview('DESCUENTO', '15')).toBe('-15%')
    expect(formatSignedFarePreview('RECARGO', '25')).toBe('+25%')
  })
})

describe('Group 6.2 & 6.3 - Pricing/Fares Services, Stores and Composables', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.restoreAllMocks()
  })

  it('calls exact endpoints and methods in precios, tarifas, and parametros services', async () => {
    const spy = vi.spyOn(apiClientModule, 'apiClient').mockResolvedValue([] as never)

    await getGeneralRoutePrices({ is_active: true, has_price: true })
    expect(spy).toHaveBeenCalledWith('/precios-generales/rutas', 'GET', {
      params: { is_active: true, has_price: true },
    })

    await setGeneralRouteFixedPrice(7, { price: '1.90', reason: 'Inicial' })
    expect(spy).toHaveBeenCalledWith('/precios-generales/rutas/7/precio', 'PUT', {
      body: { price: '1.90', reason: 'Inicial' },
    })

    await previewGeneralAdjustment({ percentage: '12' })
    expect(spy).toHaveBeenCalledWith('/precios-generales/ajuste/vista-previa', 'POST', {
      body: { percentage: '12' },
    })

    await confirmGeneralAdjustment({
      percentage: '12',
      operation_id: 'op-1',
      version: 'ver-1',
    })
    expect(spy).toHaveBeenCalledWith('/precios-generales/ajuste/confirmar', 'POST', {
      body: { percentage: '12', operation_id: 'op-1', version: 'ver-1' },
    })

    await getGeneralLastReversibleAdjustment()
    expect(spy).toHaveBeenCalledWith('/precios-generales/ajuste/ultimo-reversible', 'GET')

    await previewGeneralRollback()
    expect(spy).toHaveBeenCalledWith('/precios-generales/ajuste/reversion/vista-previa', 'POST')

    await confirmGeneralRollback({
      target_operation_id: 'op-1',
      revert_operation_id: 'rev-1',
      version: 'v-rev',
    })
    expect(spy).toHaveBeenCalledWith('/precios-generales/ajuste/reversion/confirmar', 'POST', {
      body: { target_operation_id: 'op-1', revert_operation_id: 'rev-1', version: 'v-rev' },
    })

    await getCooperativaFares()
    expect(spy).toHaveBeenCalledWith('/tarifas-cooperativa', 'GET')

    await createCooperativaFare({
      name: 'VIP',
      adjustment_type: 'RECARGO',
      percentage: '25',
      requires_verification: false,
    })
    expect(spy).toHaveBeenCalledWith('/tarifas-cooperativa', 'POST', {
      body: {
        name: 'VIP',
        adjustment_type: 'RECARGO',
        percentage: '25',
        requires_verification: false,
      },
    })

    await updateCooperativaFareStatus(3, false)
    expect(spy).toHaveBeenCalledWith('/tarifas-cooperativa/3/estado', 'PATCH', {
      body: { is_active: false },
    })

    await getTerminalParameters()
    expect(spy).toHaveBeenCalledWith('/parametros-tarifarios', 'GET')
  })

  it('discards operation_id and version when percentage changes or state resets in useBulkAdjustment', async () => {
    const store = usePreciosStore()
    vi.spyOn(store, 'requestAdjustmentPreview').mockResolvedValue({
      percentage: '12.00',
      operation_id: 'op-uuid-1',
      version: 'sha256-v1',
      rows: [
        {
          route_id: 1,
          route_name: 'Loja - Catamayo',
          current_price: '1.25',
          calculated_price: '1.40',
          new_price: '1.40',
          status: 'CAMBIA',
        },
      ],
      omitted_routes: [],
      omitted_without_price_count: 0,
      omitted_inactive_count: 0,
      changed_count: 1,
      unchanged_count: 0,
      out_of_range_count: 0,
      can_confirm: true,
    })

    const bulk = useBulkAdjustment('GENERAL')
    bulk.handlePercentageInput('12')
    const ok = await bulk.generatePreview()
    expect(ok).toBe(true)
    expect(bulk.preview.value?.operation_id).toBe('op-uuid-1')
    expect(bulk.canConfirm.value).toBe(true)

    // Changing percentage discards stale preview (operation_id & version)
    bulk.handlePercentageInput('15')
    await Promise.resolve()
    expect(bulk.preview.value).toBeNull()
    expect(bulk.canConfirm.value).toBe(false)

    // Resetting modal state also clears everything
    bulk.resetAdjustmentState()
    expect(bulk.percentage.value).toBe('')
    expect(bulk.preview.value).toBeNull()
  })

  it('handles 409 stale preview error by clearing preview token in useBulkAdjustment', async () => {
    const store = usePreciosStore()
    vi.spyOn(store, 'requestAdjustmentPreview').mockResolvedValue({
      percentage: '10.00',
      operation_id: 'op-stale',
      version: 'v-stale',
      rows: [
        {
          route_id: 1,
          route_name: 'Loja - Zamora',
          current_price: '2.00',
          calculated_price: '2.20',
          new_price: '2.20',
          status: 'CAMBIA',
        },
      ],
      omitted_routes: [],
      omitted_without_price_count: 0,
      omitted_inactive_count: 0,
      changed_count: 1,
      unchanged_count: 0,
      out_of_range_count: 0,
      can_confirm: true,
    })
    vi.spyOn(store, 'applyAdjustmentConfirm').mockRejectedValue({
      status: 409,
      message: 'Vista previa desactualizada',
    })

    const bulk = useBulkAdjustment('GENERAL')
    bulk.handlePercentageInput('10')
    await bulk.generatePreview()
    const res = await bulk.confirmAdjustment()
    expect(res).toBeNull()
    expect(bulk.preview.value).toBeNull()
    expect(bulk.submitError.value).toContain('Vista previa desactualizada')
  })

  it('manages usePriceForm, useRoutePrices, useCooperativaFares and tarifas.store', async () => {
    const priceForm = usePriceForm()
    priceForm.handlePriceInput('1.90abc')
    expect(priceForm.price.value).toBe('1.90')
    expect(priceForm.validateAll()).toBe(true)
    expect(priceForm.buildPayload()).toEqual({ price: '1.90', reason: null })

    const sampleRoutes = ref<RoutePriceItem[]>([
      {
        id: 1,
        cooperativa_id: null,
        origin_id: 1,
        destination_id: 2,
        name: 'Loja - Catamayo',
        distance_km: '36.00',
        estimated_time_minutes: 45,
        current_price: '1.25',
        is_active: true,
        updated_at: '2026-11-26T00:00:00Z',
      },
      {
        id: 2,
        cooperativa_id: null,
        origin_id: 1,
        destination_id: 3,
        name: 'Loja - Vilcabamba',
        distance_km: '42.00',
        estimated_time_minutes: 55,
        current_price: null,
        is_active: true,
        updated_at: '2026-11-26T00:00:00Z',
      },
    ])
    const routePrices = useRoutePrices(sampleRoutes)
    expect(routePrices.eligibleForBulkCount.value).toBe(1)
    routePrices.priceFilter.value = 'without_price'
    expect(routePrices.filteredRoutes.value).toHaveLength(1)
    expect(routePrices.filteredRoutes.value[0]?.id).toBe(2)

    const coopFare = useCooperativaFares()
    coopFare.name.value = '  Convenio   UNL '
    coopFare.adjustmentType.value = 'DESCUENTO'
    coopFare.handlePercentageInput('15')
    coopFare.requiresVerification.value = true
    expect(coopFare.signedPreviewLabel.value).toBe('-15%')
    expect(coopFare.validateAll()).toBe(true)
    expect(coopFare.buildPayload().name).toBe('Convenio UNL')

    const tarifasStore = useTarifasStore()
    vi.spyOn(apiClientModule, 'apiClient').mockResolvedValueOnce({
      id: 10,
      cooperativa_id: 1,
      name: 'Convenio UNL',
      adjustment_type: 'DESCUENTO',
      percentage: '15.00',
      signed_percentage: '-15.00',
      formatted_percentage: '-15%',
      requires_verification: true,
      conditions: null,
      is_active: true,
      created_at: '2026-11-26T00:00:00Z',
      updated_at: '2026-11-26T00:00:00Z',
    } as never)
    await tarifasStore.createFare(coopFare.buildPayload())
    expect(tarifasStore.fares).toHaveLength(1)
    expect(tarifasStore.feedbackMessage).toBe('Tarifa registrada exitosamente')
  })
})
