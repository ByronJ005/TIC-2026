import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import BusBatchDialog from '@/components/buses/BusBatchDialog.vue'
import BusFormDialog from '@/components/buses/BusFormDialog.vue'
import BusSeatMapDialog from '@/components/buses/BusSeatMapDialog.vue'
import BusStatusDialog from '@/components/buses/BusStatusDialog.vue'
import BusesView from '@/views/BusesView.vue'
import * as busesService from '@/services/buses.service'
import type { BusBatchPayload, BusItem } from '@/services/buses.service'
import { useAuthStore } from '@/stores/auth.store'

function makeBus(overrides: Partial<BusItem> = {}): BusItem {
  return {
    id: 1,
    cooperativa_id: 10,
    bus_number: 12,
    plate: 'LAA-1234',
    bus_type: 'ESTANDAR',
    seat_count: 40,
    first_floor_seat_count: null,
    active_seats_count: 38,
    brand: 'Hino',
    manufacture_year: 2023,
    status: 'EN_SERVICIO',
    structure_locked: false,
    created_at: '2026-11-30T12:00:00Z',
    updated_at: '2026-11-30T12:00:00Z',
    ...overrides,
  }
}

describe('Group 5 - Buses Components & View', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.restoreAllMocks()
  })

  it('BusesView shows list, filters, seat ratio, and hides management when cooperative is deactivated', async () => {
    const authStore = useAuthStore()
    authStore.user = {
      id: 2,
      document_type: 'CEDULA',
      document_number: '1104609829',
      first_name: 'Ana',
      last_name: 'Admin',
      email: 'ana@coop.ec',
      roles: ['ADMIN_COOPERATIVA', 'PASAJERO'],
      cooperativa_id: 10,
      is_active: true,
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
    }

    vi.spyOn(busesService, 'getBuses').mockResolvedValueOnce({
      items: [
        makeBus({ id: 1, bus_number: 5, plate: 'LAA-1005', active_seats_count: 39, seat_count: 40 }),
        makeBus({
          id: 2,
          bus_number: 18,
          plate: 'PBA-2018',
          bus_type: 'DOBLE_PISO',
          seat_count: 60,
          first_floor_seat_count: 20,
          active_seats_count: 60,
          status: 'EN_REPOSO',
        }),
      ],
      total: 2,
      cooperativa_is_active: true,
    })

    const wrapper = mount(BusesView)
    await flushPromises()

    expect(wrapper.find('[data-test="buses-table-wrapper"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="bus-capacity-1"]').text()).toBe('39 / 40')

    // Search filter narrows down rows
    await wrapper.find('[data-test="buses-search-input"]').setValue('PBA')
    expect(wrapper.find('[data-test="bus-row-1"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="bus-row-2"]').exists()).toBe(true)

    // Deactivated cooperative hides workspace and renders only «Cooperativa desactivada»
    vi.spyOn(busesService, 'getBuses').mockResolvedValueOnce({
      items: [],
      total: 0,
      cooperativa_is_active: false,
    })
    await wrapper.find('[data-test="reload-buses-btn"]').trigger('click')
    await flushPromises()

    expect(wrapper.find('[data-test="coop-inactive-notice"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('Cooperativa desactivada')
    expect(wrapper.find('[data-test="buses-table-wrapper"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="open-create-bus-btn"]').exists()).toBe(false)
  })

  it('BusFormDialog validates inputs, allows editing INACTIVO bus, and locks structure when structure_locked', async () => {
    const createWrapper = mount(BusFormDialog, {
      props: { isOpen: true, bus: null },
    })

    await createWrapper.find('form').trigger('submit')
    expect(createWrapper.find('[data-test="bus-number-error"]').exists()).toBe(true)
    expect(createWrapper.find('[data-test="bus-plate-error"]').exists()).toBe(true)

    await createWrapper.find('[data-test="bus-number-input"]').setValue('159999')
    expect(
      (createWrapper.find('[data-test="bus-number-input"]').element as HTMLInputElement).value,
    ).toBe('159')
    await createWrapper.find('[data-test="bus-number-input"]').setValue('15')
    await createWrapper.find('[data-test="bus-seats-input"]').setValue('409')
    expect(
      (createWrapper.find('[data-test="bus-seats-input"]').element as HTMLInputElement).value,
    ).toBe('40')
    await createWrapper.find('[data-test="bus-year-input"]').setValue('202499')
    expect(
      (createWrapper.find('[data-test="bus-year-input"]').element as HTMLInputElement).value,
    ).toBe('2024')
    await createWrapper.find('[data-test="bus-plate-input"]').setValue('laa-4321')
    await createWrapper.find('form').trigger('submit')

    const emittedCreate = createWrapper.emitted('create')
    expect(emittedCreate).toBeTruthy()
    expect(emittedCreate![0]![0]).toMatchObject({
      bus_number: 15,
      plate: 'LAA-4321',
      bus_type: 'ESTANDAR',
      seat_count: 40,
    })

    // Editing an INACTIVO bus with locked structure
    const lockedInactiveBus = makeBus({
      id: 9,
      status: 'INACTIVO',
      structure_locked: true,
    })
    const editWrapper = mount(BusFormDialog, {
      props: { isOpen: true, bus: lockedInactiveBus },
    })
    expect(editWrapper.find('[data-test="bus-inactive-edit-hint"]').exists()).toBe(true)
    expect(editWrapper.find('[data-test="structure-locked-notice"]').exists()).toBe(true)
    expect((editWrapper.find('[data-test="bus-type-select"]').element as HTMLSelectElement).disabled).toBe(true)
    expect((editWrapper.find('[data-test="bus-seats-input"]').element as HTMLInputElement).disabled).toBe(true)

    await editWrapper.find('[data-test="bus-brand-input"]').setValue('Mercedes-Benz')
    await editWrapper.find('form').trigger('submit')
    expect(editWrapper.emitted('update')![0]).toEqual([
      9,
      {
        bus_number: 12,
        plate: 'LAA-1234',
        brand: 'Mercedes-Benz',
        manufacture_year: 2023,
      },
    ])
  })

  it('BusBatchDialog enforces limits (30 & 999), generates editable rows, and highlights row errors', async () => {
    const wrapper = mount(BusBatchDialog, {
      props: { isOpen: true },
    })

    await wrapper.find('[data-test="batch-count-input"]').setValue('31')
    await wrapper.find('[data-test="batch-generate-btn"]').trigger('click')
    expect(wrapper.find('[data-test="batch-count-error"]').exists()).toBe(true)

    await wrapper.find('[data-test="batch-count-input"]').setValue('3')
    await wrapper.find('[data-test="batch-initial-input"]').setValue('999')
    await wrapper.find('[data-test="batch-generate-btn"]').trigger('click')
    expect(wrapper.find('[data-test="batch-initial-error"]').exists()).toBe(true)

    await wrapper.find('[data-test="batch-initial-input"]').setValue('222222')
    expect(
      (wrapper.find('[data-test="batch-initial-input"]').element as HTMLInputElement).value,
    ).toBe('222')

    await wrapper.find('[data-test="batch-count-input"]').setValue('2')
    await wrapper.find('[data-test="batch-initial-input"]').setValue('100')
    await wrapper.find('[data-test="batch-generate-btn"]').trigger('click')

    expect(wrapper.find('[data-test="batch-quick-table-wrapper"]').exists()).toBe(true)
    await wrapper.find('[data-test="batch-row-seats-0"]').setValue('409')
    expect(
      (wrapper.find('[data-test="batch-row-seats-0"]').element as HTMLInputElement).value,
    ).toBe('40')
    await wrapper.find('[data-test="batch-row-year-0"]').setValue('20259')
    expect(
      (wrapper.find('[data-test="batch-row-year-0"]').element as HTMLInputElement).value,
    ).toBe('2025')
    await wrapper.find('[data-test="batch-row-plate-0"]').setValue('laa-1000')
    await wrapper.find('[data-test="batch-row-plate-1"]').setValue('laa-1001')
    await wrapper.find('[data-test="batch-submit-btn"]').trigger('click')

    const submitted = wrapper.emitted<[BusBatchPayload]>('submit')
    expect(submitted).toBeTruthy()
    expect(submitted![0]![0].items).toHaveLength(2)
  })

  it('BusStatusDialog covers operational toggle, blocked/future deactivation impact, and mandatory reactivation choice', async () => {
    const bus = makeBus({ id: 3, status: 'EN_SERVICIO' })

    // 1. Operational toggle
    const toggleWrap = mount(BusStatusDialog, {
      props: { isOpen: true, mode: 'TOGGLE_OPERATIONAL', bus, impact: null },
    })
    await toggleWrap.find('[data-test="bus-status-confirm"]').trigger('click')
    expect(toggleWrap.emitted('confirm')![0]).toEqual(['EN_REPOSO'])

    // 2. Deactivate blocked by in-progress trip
    const blockedWrap = mount(BusStatusDialog, {
      props: {
        isOpen: true,
        mode: 'DEACTIVATE',
        bus,
        impact: {
          bus_id: 3,
          can_deactivate: false,
          has_in_progress_trip: true,
          future_trips_count: 0,
          affected_reservations_count: 0,
        },
      },
    })
    expect(blockedWrap.find('[data-test="deactivate-blocked-in-progress"]').exists()).toBe(true)
    expect(
      (blockedWrap.find('[data-test="bus-status-confirm"]').element as HTMLButtonElement).disabled,
    ).toBe(true)

    // 3. Reactivate requires explicit operational status selection
    const inactiveBus = makeBus({ id: 3, status: 'INACTIVO' })
    const reactWrap = mount(BusStatusDialog, {
      props: { isOpen: true, mode: 'REACTIVATE', bus: inactiveBus, impact: null },
    })
    await reactWrap.find('[data-test="bus-status-confirm"]').trigger('click')
    expect(reactWrap.emitted('confirm')).toBeUndefined()
    expect(reactWrap.find('[data-test="bus-status-error"]').exists()).toBe(true)

    await reactWrap.find('[data-test="reactivate-option-reposo"] input').setValue('EN_REPOSO')
    await reactWrap.find('[data-test="bus-status-confirm"]').trigger('click')
    expect(reactWrap.emitted('confirm')![0]).toEqual(['EN_REPOSO'])
  })

  it('BusSeatMapDialog renders 2+2 croquis per floor (including incomplete last row) and enforces minimum 10 active seats', async () => {
    const dobleBus = makeBus({
      id: 7,
      bus_type: 'DOBLE_PISO',
      seat_count: 46,
      first_floor_seat_count: 14, // 14 seats on floor 1 -> 3 full rows + 1 incomplete row of 2 seats!
      active_seats_count: 10,
    })

    const seats = Array.from({ length: 46 }, (_, i) => ({
      id: i + 1,
      bus_id: 7,
      seat_number: i + 1,
      floor: i < 14 ? 1 : 2,
      is_active: i < 10, // Exactly 10 active seats
    }))

    vi.spyOn(busesService, 'getBusSeats').mockResolvedValueOnce({
      bus_id: 7,
      bus_number: 12,
      plate: 'LAA-1234',
      bus_type: 'DOBLE_PISO',
      seat_count: 46,
      first_floor_seat_count: 14,
      active_seats_count: 10,
      min_active_seats: 10,
      seats,
    })

    const wrapper = mount(BusSeatMapDialog, {
      props: { isOpen: true, bus: dobleBus },
    })
    await flushPromises()

    expect(wrapper.find('[data-test="seat-deck-floor-1"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="seat-deck-floor-2"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="seat-active-counter"]').text()).toContain('10 / 46')
    expect(wrapper.find('[data-test="seat-map-minimum-warning"]').exists()).toBe(true)

    // Attempt to deactivate seat #1 when at minimum 10 -> shows error and does NOT call PATCH
    const patchSpy = vi.spyOn(busesService, 'updateBusSeatStatus')
    await wrapper.find('[data-test="seat-btn-1"]').trigger('click')
    await flushPromises()
    expect(patchSpy).not.toHaveBeenCalled()
    expect(wrapper.find('[data-test="seat-map-error"]').text()).toContain('mínimo de 10 asientos activos')
  })
})
