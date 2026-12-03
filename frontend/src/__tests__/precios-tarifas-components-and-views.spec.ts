import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import TerminalParametersCard from '@/components/precios/TerminalParametersCard.vue'
import RoutePriceTable from '@/components/precios/RoutePriceTable.vue'
import PriceFixedDialog from '@/components/precios/PriceFixedDialog.vue'
import PriceHistoryDialog from '@/components/precios/PriceHistoryDialog.vue'
import BulkAdjustmentDialog from '@/components/precios/BulkAdjustmentDialog.vue'
import RollbackAdjustmentDialog from '@/components/precios/RollbackAdjustmentDialog.vue'
import CooperativaFareFormDialog from '@/components/tarifas/CooperativaFareFormDialog.vue'
import CooperativaFareTable from '@/components/tarifas/CooperativaFareTable.vue'
import PreciosGeneralesView from '@/views/PreciosGeneralesView.vue'
import PreciosTarifasCooperativaView from '@/views/PreciosTarifasCooperativaView.vue'
import { useAuthStore } from '@/stores/auth.store'
import { usePreciosStore } from '@/stores/precios.store'
import * as preciosService from '@/services/precios.service'
import * as tarifasService from '@/services/tarifas.service'
import * as parametrosService from '@/services/parametros.service'

const SAMPLE_NATIONAL_FARES = [
  {
    id: 1,
    code: 'TERCERA_EDAD',
    name: 'Tercera Edad',
    discount_percentage: '50.00',
    legal_basis: 'Art. 48 LOTTTSV y Art. 46 Reglamento',
    legal_url: 'https://example.com/reglamento.pdf',
    secondary_legal_url: 'https://example.com/ley.pdf',
  },
  {
    id: 2,
    code: 'DISCAPACIDAD',
    name: 'Persona con Discapacidad',
    discount_percentage: '50.00',
    legal_basis: 'Art. 48 LOTTTSV y Art. 46 Reglamento',
  },
  {
    id: 3,
    code: 'ESTUDIANTE',
    name: 'Estudiantes',
    discount_percentage: '50.00',
    legal_basis: 'Art. 48 LOTTTSV y Art. 46 Reglamento',
  },
  {
    id: 4,
    code: 'MENOR_EDAD',
    name: 'Menores de Edad',
    discount_percentage: '50.00',
    legal_basis: 'Art. 48 LOTTTSV y Art. 46 Reglamento',
  },
]

const SAMPLE_TERMINAL_FEES = [
  {
    id: 1,
    code: 'INGRESO_GENERAL',
    name: 'Tasa Terminal de Loja',
    passenger_group: 'Pasajeros generales',
    amount: '0.10',
    legal_basis: 'Ordenanza 0017-2020, art. 42',
    notes: 'Tasa informativa cobrada directamente al pasajero.',
  },
  {
    id: 2,
    code: 'INGRESO_EXONERADO',
    name: 'Tasa Terminal de Loja',
    passenger_group: 'Pasajeros con exoneración del 50%',
    amount: '0.05',
    legal_basis: 'Ordenanza 0017-2020, art. 42',
  },
]

describe('Group 7 - Pricing & Fares Components and Views', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.restoreAllMocks()
  })

  it('7.1: renders TerminalParametersCard strictly in read-only without edit/delete buttons (CA-114)', () => {
    const wrapper = mount(TerminalParametersCard, {
      props: {
        nationalFares: SAMPLE_NATIONAL_FARES,
        terminalFees: SAMPLE_TERMINAL_FEES,
      },
    })

    expect(wrapper.text()).toContain('Tercera Edad')
    expect(wrapper.text()).toContain('Estudiantes')
    expect(wrapper.text()).toContain('Menores de Edad')
    expect(wrapper.text()).toContain('-50%')
    expect(wrapper.text()).toContain('$0.10')
    expect(wrapper.text()).toContain('$0.05')
    expect(wrapper.findAll('button')).toHaveLength(0)
    expect(wrapper.findAll('input')).toHaveLength(0)
  })

  it('7.1: renders RoutePriceTable "Sin precio" state, readOnly mode, PriceFixedDialog validation & PriceHistoryDialog order', async () => {
    const firstRoute: preciosService.RoutePriceItem = {
      id: 1,
      cooperativa_id: null,
      origin_id: 1,
      destination_id: 2,
      name: 'Loja - Catamayo',
      distance_km: '36.00',
      estimated_time_minutes: 45,
      current_price: null,
      is_active: false,
      updated_at: '2026-11-26T00:00:00Z',
    }
    const routes = [firstRoute]

    const tableEditable = mount(RoutePriceTable, { props: { routes, readOnly: false } })
    expect(tableEditable.find('[data-test="no-price-badge"]').text()).toBe('Sin precio')
    expect(tableEditable.find('[data-test="btn-set-price-1"]').exists()).toBe(true)

    const tableReadOnly = mount(RoutePriceTable, { props: { routes, readOnly: true } })
    expect(tableReadOnly.find('[data-test="btn-set-price-1"]').exists()).toBe(false)
    expect(tableReadOnly.find('[data-test="btn-history-1"]').exists()).toBe(true)

    const dialog = mount(PriceFixedDialog, {
      props: { isOpen: true, route: firstRoute },
    })
    expect(dialog.find('[data-test="inactive-route-price-note"]').exists()).toBe(true)

    await dialog.find('[data-test="fixed-price-input"]').setValue('0.67')
    await dialog.find('form').trigger('submit.prevent')
    expect(dialog.find('[data-test="fixed-price-error"]').text()).toContain('múltiplo de $0.05')

    await dialog.find('[data-test="fixed-price-input"]').setValue('1.90')
    await dialog.find('form').trigger('submit.prevent')
    expect(dialog.emitted('submit')?.[0]?.[0]).toEqual({ price: '1.90', reason: null })

    const historyDialog = mount(PriceHistoryDialog, {
      props: {
        isOpen: true,
        historyData: {
          route_id: 1,
          route_name: 'Loja - Catamayo',
          current_price: '1.90',
          items: [
            {
              id: 3,
              route_id: 1,
              previous_price: '1.90',
              new_price: '1.50',
              change_type: 'REVERSION',
              reason: 'Reversión masiva',
              changed_by_name: 'Admin General',
              created_at: '2026-11-27T09:00:00Z',
            },
            {
              id: 2,
              route_id: 1,
              previous_price: '1.50',
              new_price: '1.90',
              change_type: 'PORCENTAJE',
              percentage: '25',
              reason: 'Ajuste anual',
              changed_by_name: 'Admin General',
              created_at: '2026-11-26T12:00:00Z',
            },
            {
              id: 1,
              route_id: 1,
              previous_price: null,
              new_price: '1.50',
              change_type: 'FIJO',
              reason: 'Inicial',
              changed_by_name: 'Admin General',
              created_at: '2026-11-25T10:00:00Z',
            },
          ],
        },
      },
    })
    const rows = historyDialog.findAll('[data-test="history-row"]')
    expect(rows).toHaveLength(3)
    expect(rows[0]?.text()).toContain('Reversión')
    expect(rows[1]?.text()).toContain('$1.90')
    expect(rows[2]?.text()).toContain('Inicial')
    expect(historyDialog.find('[data-test="history-modality-header"]').classes()).toContain(
      'text-center',
    )
    expect(historyDialog.find('[data-test="history-modality-cell"]').classes()).toContain(
      'text-center',
    )
  })

  it('7.2 & 9.3: renders BulkAdjustmentDialog preview columns, scope badges, omitted inactive coop notice, out-of-range block & unchanged badge (CA-108, CA-109, CA-110, CA-112)', async () => {
    const store = usePreciosStore()
    vi.spyOn(store, 'requestAdjustmentPreview').mockResolvedValueOnce({
      percentage: '100.00',
      operation_id: 'op-err',
      version: 'v-err',
      rows: [
        {
          route_id: 10,
          route_name: 'Loja - Malacatos',
          scope_label: 'General',
          current_price: '60.00',
          calculated_price: '120.00',
          new_price: '120.00',
          status: 'FUERA_DE_RANGO',
          error_message: 'El precio debe estar entre $0.35 y $99.95',
        },
        {
          route_id: 11,
          route_name: 'Loja - Catamayo',
          scope_label: 'Coop Loja',
          cooperativa_id: 1,
          cooperativa_name: 'Coop Loja',
          current_price: '1.00',
          calculated_price: '1.00',
          new_price: '1.00',
          status: 'SIN_CAMBIO',
        },
      ],
      omitted_routes: [
        { route_id: 12, route_name: 'Loja - Zamora', omission_reason: 'SIN_PRECIO' },
        {
          route_id: 13,
          route_name: 'Loja - Cariamanga',
          omission_reason: 'COOPERATIVA_INACTIVA',
          cooperativa_name: 'Coop Inactiva',
        },
      ],
      omitted_without_price_count: 1,
      omitted_inactive_count: 0,
      omitted_inactive_cooperativa_count: 1,
      changed_count: 0,
      unchanged_count: 1,
      out_of_range_count: 1,
      can_confirm: false,
    })

    const dialog = mount(BulkAdjustmentDialog, {
      props: { isOpen: true, scope: 'GENERAL' },
    })

    // CA-110: 0% rejected locally with new 1% to +200% range message
    await dialog.find('[data-test="bulk-percentage-input"]').setValue('0')
    await dialog.find('[data-test="btn-generate-preview"]').trigger('click')
    expect(dialog.find('[data-test="bulk-percentage-error"]').text()).toContain('1% y +200%')

    // CA-109 & CA-112: Out of range (> $99.95) disables confirmation button, shows scope badges & omitted inactive coop notice
    await dialog.find('[data-test="bulk-percentage-input"]').setValue('100')
    await dialog.find('[data-test="btn-generate-preview"]').trigger('click')
    await flushPromises()

    expect(dialog.find('[data-test="bulk-omitted-notice"]').text()).toContain('1 sin precio vigente')
    expect(dialog.find('[data-test="bulk-omitted-inactive-coop"]').text()).toContain(
      '1 de cooperativa(s) desactivada(s)',
    )
    const scopeBadges = dialog.findAll('[data-test="preview-scope-badge"]').map((b) => b.text())
    expect(scopeBadges).toEqual(['General', 'Coop Loja'])
    expect(dialog.find('[data-test="bulk-out-of-range-alert"]').exists()).toBe(true)
    expect(dialog.find('[data-test="badge-unchanged"]').text()).toBe('Sin cambio')
    const confirmBtn = dialog.find('[data-test="btn-confirm-bulk-adjustment"]')
    expect((confirmBtn.element as HTMLButtonElement).disabled).toBe(true)
  })

  it('CA-114.1: renders RollbackAdjustmentDialog partial preview omitting modified routes and confirms rollback', async () => {
    const store = usePreciosStore()
    vi.spyOn(store, 'requestRollbackPreview').mockResolvedValueOnce({
      target_operation_id: 'op-20',
      revert_operation_id: 'rev-uuid-1',
      version: 'v-rb-1',
      original_percentage: '20.00',
      original_created_at: '2026-12-01T10:00:00Z',
      original_reason: 'Ajuste general',
      rows: [
        {
          route_id: 1,
          route_name: 'Loja - Catamayo',
          scope_label: 'General',
          current_price: '1.80',
          adjusted_price: '1.80',
          restored_price: '1.50',
          status: 'RESTAURA',
        },
        {
          route_id: 2,
          route_name: 'Loja - Zamora',
          scope_label: 'General',
          current_price: '2.65',
          adjusted_price: '2.40',
          restored_price: '2.00',
          status: 'OMITIDA_MODIFICADA',
          omission_message: 'Actualizada después del ajuste masivo; se mantiene su precio vigente',
        },
      ],
      restorable_count: 1,
      omitted_modified_count: 1,
      omitted_inactive_count: 0,
      can_confirm: true,
    })
    const confirmSpy = vi.spyOn(store, 'applyRollbackConfirm').mockResolvedValueOnce({
      target_operation_id: 'op-20',
      revert_operation_id: 'rev-uuid-1',
      restored_count: 1,
      omitted_count: 1,
      message: 'Ajuste masivo revertido en 1 ruta(s)',
    })

    const rbDialog = mount(RollbackAdjustmentDialog, {
      props: { isOpen: true, scope: 'GENERAL' },
    })
    await flushPromises()

    expect(rbDialog.find('[data-test="rollback-omitted-notice"]').text()).toContain(
      '1 actualizada(s) después del ajuste masivo',
    )
    expect(rbDialog.find('[data-test="badge-restaura"]').text()).toBe('Restaurar')
    expect(rbDialog.find('[data-test="badge-omitida"]').text()).toBe('Omitida')

    await rbDialog.find('[data-test="btn-confirm-rollback"]').trigger('click')
    expect(rbDialog.find('[data-test="rollback-confirm-prompt-dialog"]').exists()).toBe(true)

    await rbDialog.find('[data-test="btn-final-confirm-rollback"]').trigger('click')
    await flushPromises()
    expect(confirmSpy).toHaveBeenCalledTimes(1)
    expect(rbDialog.emitted('reverted')).toBeTruthy()
  })

  it('7.3: validates CooperativaFareFormDialog and CooperativaFareTable (CA-115 to CA-120)', async () => {
    const form = mount(CooperativaFareFormDialog, {
      props: { isOpen: true, fare: null },
    })

    await form.find('[data-test="fare-name-input"]').setValue('Convenio Universitario')
    await form.find('[data-test="fare-type-select"]').setValue('DESCUENTO')
    await form.find('[data-test="fare-percentage-input"]').setValue('105')
    await form.find('form').trigger('submit.prevent')
    expect(form.find('[data-test="fare-percentage-error"]').text()).toContain('entre 1% y 100%')

    await form.find('[data-test="fare-percentage-input"]').setValue('15')
    await form.find('[data-test="fare-verification-checkbox"]').setValue(true)
    expect(form.find('[data-test="fare-signed-preview"]').text()).toBe('-15%')
    await form.find('form').trigger('submit.prevent')
    expect(form.emitted('submit')?.[0]?.[0]).toEqual({
      name: 'Convenio Universitario',
      adjustment_type: 'DESCUENTO',
      percentage: '15',
      requires_verification: true,
      conditions: null,
    })

    const table = mount(CooperativaFareTable, {
      props: {
        fares: [
          {
            id: 5,
            cooperativa_id: 1,
            name: 'Convenio Universitario',
            adjustment_type: 'DESCUENTO',
            percentage: '15.00',
            signed_percentage: '-15.00',
            formatted_percentage: '-15%',
            requires_verification: true,
            conditions: 'Carné vigente',
            is_active: true,
            created_at: '2026-11-26T00:00:00Z',
            updated_at: '2026-11-26T00:00:00Z',
          },
        ],
      },
    })
    expect(table.find('[data-test="fare-formatted-percentage"]').text()).toBe('-15%')
    expect(table.find('[data-test="badge-requires-verification"]').exists()).toBe(true)
  })

  it('7.4: renders PreciosGeneralesView with supervision section and blocks bulk adjustment when 0 priced routes (CA-110)', async () => {
    vi.spyOn(preciosService, 'getGeneralRoutePrices').mockResolvedValue([
      {
        id: 1,
        cooperativa_id: null,
        origin_id: 1,
        destination_id: 2,
        name: 'Loja - Catamayo',
        distance_km: '36.00',
        estimated_time_minutes: 45,
        current_price: null,
        is_active: true,
        updated_at: '2026-11-26T00:00:00Z',
      },
    ])
    vi.spyOn(preciosService, 'getSpecificRoutesPricesSupervision').mockResolvedValue([
      {
        cooperativa_id: 1,
        cooperativa_name: 'Coop Loja',
        cooperativa_is_active: false,
        routes: [
          {
            id: 99,
            cooperativa_id: 1,
            origin_id: 1,
            destination_id: 3,
            name: 'Loja - Vilcabamba',
            distance_km: '42.00',
            estimated_time_minutes: 55,
            current_price: '2.50',
            is_active: true,
            updated_at: '2026-11-26T00:00:00Z',
          },
        ],
      },
    ])
    vi.spyOn(parametrosService, 'getTerminalParameters').mockResolvedValue({
      national_fares: SAMPLE_NATIONAL_FARES,
      terminal_fees: SAMPLE_TERMINAL_FEES,
    })
    vi.spyOn(preciosService, 'getGeneralLastReversibleAdjustment').mockResolvedValue({
      has_reversible: true,
      operation_id: 'op-last',
      percentage: '10.00',
      affected_routes: 2,
    })

    const view = mount(PreciosGeneralesView)
    await flushPromises()

    expect(view.find('[data-test="btn-open-rollback-general"]').exists()).toBe(true)
    expect(view.find('[data-test="specific-routes-supervision-section"]').text()).toContain(
      'Coop Loja',
    )
    // Supervision rows must NOT have edit price buttons
    expect(view.find('[data-test="btn-set-price-99"]').exists()).toBe(false)

    // CA-110 & CA-112: General route has no price and specific route belongs to deactivated coop -> 0 eligible routes
    await view.find('[data-test="btn-open-bulk-general"]').trigger('click')
    expect(view.find('[data-test="error-banner"]').text()).toContain(
      'No existen rutas con precio vigente',
    )
  })

  it('7.5: renders PreciosTarifasCooperativaView tabs when active and ONLY deactivated banner when inactive (CA-112, CA-114, CA-121)', async () => {
    const authStore = useAuthStore()
    authStore.user = {
      id: 2,
      document_type: 'CEDULA',
      document_number: '1104609829',
      first_name: 'Admin',
      last_name: 'Coop',
      email: 'coop@test.ec',
      roles: ['ADMIN_COOPERATIVA', 'PASAJERO'],
      cooperativa_id: 1,
      is_active: true,
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
    }

    // Active cooperative scenario
    vi.spyOn(preciosService, 'getCooperativaPricingContext').mockResolvedValueOnce({
      cooperativa_id: 1,
      cooperativa_name: 'Coop Loja',
      cooperativa_is_active: true,
    })
    vi.spyOn(preciosService, 'getAdoptedGeneralRoutePrices').mockResolvedValueOnce([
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
        adoption_id: 10,
        adoption_is_active: true,
        updated_at: '2026-11-26T00:00:00Z',
      },
    ])
    vi.spyOn(preciosService, 'getCooperativaSpecificRoutePrices').mockResolvedValueOnce([
      {
        id: 2,
        cooperativa_id: 1,
        origin_id: 1,
        destination_id: 3,
        name: 'Loja - Vilcabamba',
        distance_km: '42.00',
        estimated_time_minutes: 55,
        current_price: '2.50',
        is_active: true,
        updated_at: '2026-11-26T00:00:00Z',
      },
    ])
    vi.spyOn(parametrosService, 'getTerminalParameters').mockResolvedValue({
      national_fares: SAMPLE_NATIONAL_FARES,
      terminal_fees: SAMPLE_TERMINAL_FEES,
    })
    vi.spyOn(preciosService, 'getCooperativaLastReversibleAdjustment').mockResolvedValueOnce({
      has_reversible: false,
    })
    vi.spyOn(tarifasService, 'getCooperativaFares').mockResolvedValueOnce([])

    const activeView = mount(PreciosTarifasCooperativaView)
    await flushPromises()

    // CA-112: Adopted general route has no edit button; own specific route has edit button
    expect(activeView.find('[data-test="btn-set-price-1"]').exists()).toBe(false)
    expect(activeView.find('[data-test="btn-set-price-2"]').exists()).toBe(true)
    expect(activeView.find('[data-test="tab-precios-rutas"]').classes()).toContain('bg-primary')
    expect(activeView.find('[data-test="tab-tarifas"]').classes()).not.toContain('bg-primary')

    // Switch to Tarifas tab (CA-114) and verify active tab color switches
    await activeView.find('[data-test="tab-tarifas"]').trigger('click')
    expect(activeView.find('[data-test="tab-tarifas"]').classes()).toContain('bg-primary')
    expect(activeView.find('[data-test="tab-precios-rutas"]').classes()).not.toContain(
      'bg-primary',
    )
    expect(activeView.find('[data-test="terminal-parameters-card"]').exists()).toBe(true)
    expect(activeView.find('[data-test="btn-new-coop-fare"]').exists()).toBe(true)

    // CA-121: Deactivated cooperative shows ONLY Cooperativa desactivada message
    vi.spyOn(preciosService, 'getCooperativaPricingContext').mockResolvedValueOnce({
      cooperativa_id: 1,
      cooperativa_name: 'Coop Loja',
      cooperativa_is_active: false,
    })
    const inactiveView = mount(PreciosTarifasCooperativaView)
    await flushPromises()

    expect(inactiveView.find('[data-test="coop-inactive-notice"]').exists()).toBe(true)
    expect(inactiveView.find('[data-test="coop-inactive-notice"]').text()).toContain(
      'Cooperativa desactivada',
    )
    expect(inactiveView.find('[data-test="tab-precios-rutas"]').exists()).toBe(false)
    expect(inactiveView.find('[data-test="panel-precios-rutas"]').exists()).toBe(false)
  })

  it('10.1: requires explicit confirmation modal before applying bulk adjustment in GENERAL and COOPERATIVA scopes', async () => {
    const store = usePreciosStore()
    vi.spyOn(store, 'requestAdjustmentPreview').mockResolvedValue({
      percentage: '10.00',
      operation_id: 'op-confirm-10',
      version: 'v-confirm-10',
      rows: [
        {
          route_id: 20,
          route_name: 'Loja - Vilcabamba',
          scope_label: 'Coop Loja',
          current_price: '2.00',
          calculated_price: '2.20',
          new_price: '2.20',
          status: 'CAMBIA',
        },
      ],
      omitted_routes: [],
      omitted_without_price_count: 0,
      omitted_inactive_count: 0,
      omitted_inactive_cooperativa_count: 0,
      changed_count: 1,
      unchanged_count: 0,
      out_of_range_count: 0,
      can_confirm: true,
    })
    const applySpy = vi.spyOn(store, 'applyAdjustmentConfirm').mockResolvedValue({
      operation_id: 'op-confirm-10',
      percentage: '10.00',
      applied_count: 1,
      unchanged_count: 0,
      message: 'Precios actualizados exitosamente en 1 ruta(s)',
    })

    for (const scope of ['GENERAL', 'COOPERATIVA'] as const) {
      applySpy.mockClear()
      const dialog = mount(BulkAdjustmentDialog, {
        props: { isOpen: true, scope },
      })

      await dialog.find('[data-test="bulk-percentage-input"]').setValue('10')
      await dialog.find('[data-test="btn-generate-preview"]').trigger('click')
      await flushPromises()

      // Clicking primary button opens confirmation modal without applying yet
      await dialog.find('[data-test="btn-confirm-bulk-adjustment"]').trigger('click')
      expect(dialog.find('[data-test="bulk-confirm-prompt-dialog"]').exists()).toBe(true)
      expect(applySpy).not.toHaveBeenCalled()

      // Confirming inside prompt executes adjustment
      await dialog.find('[data-test="btn-final-confirm-bulk"]').trigger('click')
      await flushPromises()
      expect(applySpy).toHaveBeenCalledTimes(1)
      expect(dialog.emitted('applied')).toBeTruthy()
    }
  })
})
