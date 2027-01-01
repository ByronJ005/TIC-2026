import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import ReservasView from '@/views/ReservasView.vue'
import { apiClient } from '@/services/api-client'
import type { PublicTripItem, PublicTripSeatMapResponse } from '@/services/catalogo.service'
import type { PublicTripFaresResponse, ReservationItem } from '@/services/reservas.service'
import { useAuthStore } from '@/stores/auth.store'
import { useReservasStore } from '@/stores/reservas.store'

vi.mock('@/services/api-client', () => ({
  API_BASE_URL: 'http://localhost:8000/api/v1',
  apiClient: vi.fn<(...args: unknown[]) => Promise<unknown>>(),
  setUnauthorizedHandler: vi.fn<() => void>(),
  setCooperativaInactivaHandler: vi.fn<() => void>(),
  setRecursoAjenoHandler: vi.fn<() => void>(),
  AUTH_TOKEN_KEY: 'auth_token',
  AUTH_USER_KEY: 'auth_user',
}))

const mockedApiClient = vi.mocked(apiClient)

const tripFixture: PublicTripItem = {
  id: 50,
  cooperativa_id: 1,
  cooperativa_name: 'Cooperativa Loja Internacional',
  cooperativa_logo_url: null,
  route_id: 10,
  route_name: 'Loja - Cuenca',
  origin_id: 1,
  origin_name: 'Loja',
  destination_id: 2,
  destination_name: 'Cuenca',
  distance_km: '210.00',
  estimated_time_minutes: 210,
  departure_at: '2026-12-20T12:00:00Z',
  estimated_arrival_at: '2026-12-20T15:30:00Z',
  local_date: '2026-12-20',
  bus_number: 14,
  bus_type: 'ESTANDAR',
  bus_brand: 'Hino',
  service_category: 'NORMAL',
  base_price: '9.55',
  surcharge_percentage: null,
  effective_price: '9.55',
  total_seats: 4,
  available_seats: 3,
  is_sold_out: false,
}

const seatMapFixture: PublicTripSeatMapResponse = {
  trip_id: 50,
  bus_type: 'ESTANDAR',
  first_floor_seat_count: null,
  total_seats: 4,
  available_seats: 3,
  unavailable_seats: 0,
  reserved_seats: 1,
  sold_seats: 0,
  seats: [
    { seat_number: 1, floor: 1, status: 'DISPONIBLE' },
    { seat_number: 2, floor: 1, status: 'DISPONIBLE' },
    { seat_number: 3, floor: 1, status: 'DISPONIBLE' },
    { seat_number: 4, floor: 1, status: 'RESERVADO' },
  ],
}

const faresFixture: PublicTripFaresResponse = {
  trip_id: 50,
  cooperativa_id: 1,
  effective_price: '9.55',
  terminal_fee_notice:
    'El valor a pagar en ventanilla corresponde únicamente al pasaje y no incluye tasas de ingreso al andén de los terminales.',
  documentation_notice:
    'Esta tarifa requiere presentar documentación de respaldo vigente en ventanilla al momento de confirmar y pagar el boleto.',
  options: [
    {
      fare_source: 'REGULAR',
      fare_id: null,
      name: 'Tarifa Regular',
      discount_percentage: '0.00',
      final_price: '9.55',
      requires_verification: false,
      conditions: null,
      legal_basis: null,
    },
    {
      fare_source: 'NATIONAL',
      fare_id: 1,
      name: 'Tercera Edad',
      discount_percentage: '50.00',
      final_price: '4.80',
      requires_verification: true,
      conditions: null,
      legal_basis: 'Ley Orgánica de las Personas Adultas Mayores',
    },
  ],
}

const createdReservationFixture: ReservationItem = {
  id: 901,
  code: 'BY-7K4M9P',
  trip_id: 50,
  cooperativa_id: 1,
  cooperativa_name: 'Cooperativa Loja Internacional',
  route_name: 'Loja - Cuenca',
  origin_name: 'Loja',
  destination_name: 'Cuenca',
  departure_at: '2026-12-20T12:00:00Z',
  estimated_arrival_at: '2026-12-20T15:30:00Z',
  local_date: '2026-12-20',
  bus_number: 14,
  bus_type: 'ESTANDAR',
  service_category: 'NORMAL',
  status: 'RESERVADA',
  holder_email: 'sofia@example.com',
  holder_phone: '0991234567',
  seat_count: 2,
  total_amount: '14.35',
  payment_closes_at: '2026-12-20T11:50:00Z',
  expired_at: null,
  created_at: '2026-12-15T16:00:00Z',
  requires_documentation_notice: true,
  terminal_fee_notice: faresFixture.terminal_fee_notice,
  passengers: [
    {
      id: 1,
      seat_number: 1,
      is_holder: true,
      first_name: 'Sofía',
      last_name: 'Jiménez',
      document_type: 'CEDULA',
      document_number: '1104680135',
      fare_source: 'REGULAR',
      fare_name: 'Tarifa Regular',
      discount_percentage: '0.00',
      requires_verification: false,
      fare_conditions: null,
      base_price: '9.55',
      final_price: '9.55',
    },
    {
      id: 2,
      seat_number: 2,
      is_holder: false,
      first_name: 'Elena',
      last_name: 'Jiménez',
      document_type: 'PASAPORTE',
      document_number: 'EC123456',
      fare_source: 'NATIONAL',
      fare_name: 'Tercera Edad',
      discount_percentage: '50.00',
      requires_verification: true,
      fare_conditions: null,
      base_price: '9.55',
      final_price: '4.80',
    },
  ],
}

describe('End-to-end passenger reservation flow (RF-25 & RF-26)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    mockedApiClient.mockReset()
    localStorage.clear()

    const authStore = useAuthStore()
    authStore.user = {
      id: 10,
      first_name: 'Sofía',
      last_name: 'Jiménez',
      email: 'sofia@example.com',
      document_type: 'CEDULA',
      document_number: '1104680135',
      phone: '0991234567',
      roles: ['PASAJERO'],
      cooperativa_id: null,
      cooperativa_name: null,
      is_active: true,
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
    }
  })

  it('completes step 2 -> step 3 with verification notice, creates reservation, shows receipt and history', async () => {
    mockedApiClient.mockImplementation(async (endpoint: string, method?: string) => {
      if (endpoint === '/catalogo/localidades') {
        return { items: [{ id: 1, name: 'Loja' }, { id: 2, name: 'Cuenca' }], total: 2 }
      }
      if (endpoint === '/catalogo/turnos/50/asientos') {
        return structuredClone(seatMapFixture)
      }
      if (endpoint === '/catalogo/turnos/50/tarifas') {
        return structuredClone(faresFixture)
      }
      if (endpoint === '/reservas' && method === 'POST') {
        return structuredClone(createdReservationFixture)
      }
      if (endpoint === '/reservas/mias') {
        return { items: [structuredClone(createdReservationFixture)], total: 1 }
      }
      if (endpoint.startsWith('/notificaciones')) {
        return { items: [], total: 0, unread_count: 1, has_more: false, page: 1, size: 5 }
      }
      return { items: [], total: 0 }
    })

    const wrapper = mount(ReservasView, { global: { stubs: { Teleport: true } } })
    const store = useReservasStore()

    await store.openTripSeatMap(tripFixture)
    await flushPromises()

    // Select seats 1 and 2
    const seatButtons = wrapper.findAll('[data-test="public-seat-cell"]')
    await seatButtons[0]!.trigger('click')
    await seatButtons[1]!.trigger('click')
    expect(store.selectedSeatNumbers).toEqual([1, 2])

    // Proceed to step 3
    await wrapper.find('[data-test="goto-occupants-btn"]').trigger('click')
    await flushPromises()
    expect(store.bookingStep).toBe(3)

    // Terminal fee exclusion notice is visible
    expect(wrapper.find('[data-test="terminal-fee-notice"]').text()).toContain('tasas')

    // Fill companion (seat 2) with passport and select National Fare (Tercera Edad)
    await wrapper.find('[data-test="passenger-first-name-2"]').setValue('Elena')
    await wrapper.find('[data-test="passenger-last-name-2"]').setValue('Jiménez')
    await wrapper.find('[data-test="passenger-doc-type-2"]').setValue('PASAPORTE')
    await wrapper.find('[data-test="passenger-doc-number-2"]').setValue('EC123456')
    await wrapper.find('[data-test="passenger-fare-select-2"]').setValue('NATIONAL:1')

    // Documentation notice appears for seat 2
    expect(wrapper.find('[data-test="fare-verification-notice-2"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="reservation-total-amount"]').text()).toBe('$14.35')

    // Submit reservation
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    // Receipt card displayed with RESERVADA status and code
    expect(wrapper.find('[data-test="reservation-receipt-card"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="receipt-code"]').text()).toBe('BY-7K4M9P')
    expect(wrapper.find('[data-test="receipt-status-badge"]').text()).toContain('Reservada')

    // Navigate to History tab from receipt
    await wrapper.find('[data-test="receipt-view-history-btn"]').trigger('click')
    await flushPromises()

    expect(wrapper.find('[data-test="reservation-history-tab"]').exists()).toBe(true)
    expect(wrapper.findAll('[data-test="history-reservation-card"]')).toHaveLength(1)
    expect(wrapper.find('[data-test="history-status-badge"]').text()).toContain('Reservada')
  })

  it('blocks submission when holder phone is missing or documents are duplicated', async () => {
    mockedApiClient.mockImplementation(async (endpoint: string) => {
      if (endpoint === '/catalogo/localidades') {
        return { items: [{ id: 1, name: 'Loja' }, { id: 2, name: 'Cuenca' }], total: 2 }
      }
      if (endpoint === '/catalogo/turnos/50/asientos') {
        return structuredClone(seatMapFixture)
      }
      if (endpoint === '/catalogo/turnos/50/tarifas') {
        return structuredClone(faresFixture)
      }
      return { items: [], total: 0 }
    })

    const wrapper = mount(ReservasView, { global: { stubs: { Teleport: true } } })
    const store = useReservasStore()

    await store.openTripSeatMap(tripFixture)
    await flushPromises()
    store.toggleSeatSelection(1)
    store.toggleSeatSelection(2)
    await store.goToOccupantsStep()
    await flushPromises()

    // Clear holder phone and duplicate holder cedula on seat 2
    await wrapper.find('[data-test="holder-phone-input"]').setValue('')
    await wrapper.find('[data-test="passenger-first-name-2"]').setValue('Elena')
    await wrapper.find('[data-test="passenger-last-name-2"]').setValue('Jiménez')
    await wrapper.find('[data-test="passenger-doc-number-2"]').setValue('1104680135')

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.find('[data-test="holder-phone-error"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="reservation-global-error"]').text()).toContain('mismo documento')
    expect(mockedApiClient).not.toHaveBeenCalledWith('/reservas', 'POST', expect.anything())
  })
})
