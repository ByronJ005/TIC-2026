import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import ReservasView from '@/views/ReservasView.vue'
import TripDetailModal from '@/components/reservas/TripDetailModal.vue'
import { apiClient } from '@/services/api-client'
import router from '@/router'
import type {
  PublicCooperativeItem,
  PublicFrequencyItem,
  PublicTripDetailResponse,
  PublicTripItem,
  PublicTripSeatMapResponse,
} from '@/services/catalogo.service'
import { useReservasStore } from '@/stores/reservas.store'

vi.mock('@/services/api-client', () => ({
  API_BASE_URL: 'http://localhost:8000/api/v1',
  apiClient: vi.fn<(...args: unknown[]) => Promise<unknown>>(),
  AUTH_TOKEN_KEY: 'auth_token',
  AUTH_USER_KEY: 'auth_user',
}))

const mockedApiClient = vi.mocked(apiClient)

const coopsFixture: PublicCooperativeItem[] = [
  {
    id: 1,
    name: 'Cooperativa Alfa',
    address: 'Av. Principal 100',
    phone: '072570001',
    logo_url: '/static/logos/alfa.png',
  },
  {
    id: 2,
    name: 'Cooperativa Beta',
    address: null,
    phone: null,
    logo_url: null,
  },
]

const freqFixture: PublicFrequencyItem = {
  id: 50,
  cooperativa_id: 1,
  route_id: 10,
  route_name: 'Loja - Cuenca',
  origin_id: 1,
  origin_name: 'Loja',
  destination_id: 2,
  destination_name: 'Cuenca',
  mode: 'HORA_FIJA',
  departure_time: '07:00',
  start_time: null,
  end_time: null,
  interval_minutes: null,
  weekdays: [1, 2, 3, 4, 5, 6, 7],
  valid_from: '2026-01-01',
  valid_until: null,
  service_category: 'NORMAL',
}

const tripAvailable: PublicTripItem = {
  id: 101,
  cooperativa_id: 1,
  cooperativa_name: 'Cooperativa Alfa',
  cooperativa_logo_url: '/static/logos/alfa.png',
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
  bus_type: 'DOBLE_PISO',
  bus_brand: 'Hino',
  service_category: 'VIP',
  base_price: '9.50',
  surcharge_percentage: '15.00',
  effective_price: '10.95',
  total_seats: 4,
  available_seats: 1,
  is_sold_out: false,
}

const tripSoldOut: PublicTripItem = {
  ...tripAvailable,
  id: 102,
  cooperativa_id: 2,
  cooperativa_name: 'Cooperativa Beta',
  bus_number: 7,
  service_category: 'NORMAL',
  base_price: null,
  surcharge_percentage: null,
  effective_price: null,
  available_seats: 0,
  is_sold_out: true,
}

const seatMapFixture: PublicTripSeatMapResponse = {
  trip_id: 101,
  bus_type: 'DOBLE_PISO',
  first_floor_seat_count: 2,
  total_seats: 4,
  available_seats: 1,
  unavailable_seats: 1,
  reserved_seats: 1,
  sold_seats: 1,
  seats: [
    { seat_number: 1, floor: 1, status: 'DISPONIBLE' },
    { seat_number: 2, floor: 1, status: 'RESERVADO' },
    { seat_number: 3, floor: 2, status: 'VENDIDO' },
    { seat_number: 4, floor: 2, status: 'BLOQUEADO' },
  ],
}

describe('ReservasView, router & components', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    mockedApiClient.mockReset()
    localStorage.clear()
  })

  it('allows PASAJERO and SECRETARIA_COOPERATIVA to access /dashboard/reservas', async () => {
    const reservasRoute = router.getRoutes().find((r) => r.name === 'reservas')
    expect(reservasRoute).toBeDefined()
    expect(reservasRoute?.meta.requiresRoles).toEqual(['SECRETARIA_COOPERATIVA', 'PASAJERO'])
  })

  it('renders tabs Reservar, Historial (pending) and Cooperativas with logo and fallback', async () => {
    mockedApiClient.mockImplementation(async (endpoint: string) => {
      if (endpoint === '/catalogo/localidades') {
        return { items: [{ id: 1, name: 'Loja' }, { id: 2, name: 'Cuenca' }], total: 2 }
      }
      if (endpoint === '/catalogo/cooperativas') {
        return { items: coopsFixture, total: 2 }
      }
      if (endpoint === '/catalogo/cooperativas/1/frecuencias') {
        return { cooperativa: coopsFixture[0], items: [freqFixture], total: 1 }
      }
      if (endpoint === '/catalogo/cooperativas/2/frecuencias') {
        return { cooperativa: coopsFixture[1], items: [], total: 0 }
      }
      if (endpoint === '/catalogo/turnos') {
        return { items: [tripAvailable, tripSoldOut], total: 2 }
      }
      return { items: [], total: 0 }
    })

    const wrapper = mount(ReservasView, {
      global: { stubs: { Teleport: true } },
    })
    await flushPromises()

    expect(wrapper.find('[data-test="search-initial-state"]').exists()).toBe(true)

    // Switch to Historial
    await wrapper.find('[data-test="reservas-tab-historial"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-test="reservation-history-tab"]').exists()).toBe(true)

    // Switch to Cooperativas
    await wrapper.find('[data-test="reservas-tab-cooperativas"]').trigger('click')
    await flushPromises()

    expect(wrapper.findAll('[data-test="public-cooperative-card"]')).toHaveLength(2)
    expect(wrapper.find('[data-test="cooperative-logo-img"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="cooperative-logo-fallback"]').exists()).toBe(true)

    // Open cooperative without frequencies
    await wrapper.findAll('[data-test="public-cooperative-card"]')[1]!.trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-test="frequencies-empty-state"]').exists()).toBe(true)

    // Open cooperative with frequencies and click Reservar
    await wrapper.findAll('[data-test="public-cooperative-card"]')[0]!.trigger('click')
    await flushPromises()
    expect(wrapper.findAll('[data-test="frequency-item"]')).toHaveLength(1)

    await wrapper.find('[data-test="frequency-reserve-btn"]').trigger('click')
    await flushPromises()

    // Jumped to Reservar with cooperative 1 filter active
    expect(wrapper.findAll('[data-test="trip-result-card"]')).toHaveLength(1)

    // Clear filter -> both trips visible, including Agotado
    await wrapper.find('[data-test="coop-filter-all"]').trigger('click')
    expect(wrapper.findAll('[data-test="trip-result-card"]')).toHaveLength(2)
    expect(wrapper.find('[data-test="trip-sold-out-badge"]').text()).toContain('Agotado')
    const selectBtns = wrapper.findAll('[data-test="trip-select-seats-btn"]')
    expect(selectBtns[0]!.attributes('disabled')).toBeUndefined()
    expect(selectBtns[1]!.attributes('disabled')).toBeDefined()
  })

  it('shows validation error when origin equals destination and empty state when no trips match', async () => {
    mockedApiClient.mockImplementation(async (endpoint: string) => {
      if (endpoint === '/catalogo/localidades') {
        return { items: [{ id: 1, name: 'Loja' }, { id: 2, name: 'Cuenca' }], total: 2 }
      }
      if (endpoint === '/catalogo/turnos') {
        return { items: [], total: 0 }
      }
      return { items: [], total: 0 }
    })

    const wrapper = mount(ReservasView, { global: { stubs: { Teleport: true } } })
    await flushPromises()
    const store = useReservasStore()

    store.originId = 1
    store.destinationId = 1
    store.travelDate = '2026-12-20'
    await wrapper.find('[data-test="trip-search-form"]').trigger('submit')
    expect(wrapper.find('[data-test="search-error-banner"]').text()).toContain('distintos')

    store.destinationId = 2
    await wrapper.find('[data-test="trip-search-form"]').trigger('submit')
    await flushPromises()
    expect(wrapper.find('[data-test="search-empty-state"]').exists()).toBe(true)
  })

  it('renders TripDetailModal with intermediate stops and direct route message', () => {
    const withStops: PublicTripDetailResponse = {
      ...tripAvailable,
      stops: [{ id: 1, locality_id: 3, locality_name: 'Saraguro', stop_order: 1 }],
    }
    const wrapperStops = mount(TripDetailModal, {
      props: { trip: withStops, isLoading: false, errorMessage: null },
      global: { stubs: { Teleport: true } },
    })
    expect(wrapperStops.find('[data-test="intermediate-stops-list"]').text()).toContain('Saraguro')
    expect(wrapperStops.find('[data-test="detail-select-seats-btn"]').attributes('disabled')).toBeUndefined()

    const directSoldOut: PublicTripDetailResponse = {
      ...tripSoldOut,
      stops: [],
    }
    const wrapperDirect = mount(TripDetailModal, {
      props: { trip: directSoldOut, isLoading: false, errorMessage: null },
      global: { stubs: { Teleport: true } },
    })
    expect(wrapperDirect.find('[data-test="direct-route-message"]').text()).toContain(
      'Ruta directa (sin paradas intermedias)',
    )
    expect(wrapperDirect.find('[data-test="detail-select-seats-btn"]').attributes('disabled')).toBeDefined()
  })

  it('renders interactive seat map for 2 floors with selection summary and returns to Salidas', async () => {
    mockedApiClient.mockImplementation(async (endpoint: string) => {
      if (endpoint === '/catalogo/localidades') {
        return { items: [{ id: 1, name: 'Loja' }, { id: 2, name: 'Cuenca' }], total: 2 }
      }
      if (endpoint === '/catalogo/turnos/101/asientos') {
        return seatMapFixture
      }
      return { items: [], total: 0 }
    })

    const wrapper = mount(ReservasView, { global: { stubs: { Teleport: true } } })
    const store = useReservasStore()
    await store.openTripSeatMap(tripAvailable)
    await flushPromises()

    expect(wrapper.findAll('[data-test="seat-floor-deck"]')).toHaveLength(2)
    expect(wrapper.findAll('[data-test="public-seat-cell"]')).toHaveLength(4)
    expect(wrapper.find('[data-test="no-seat-hold-notice"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="goto-occupants-btn"]').attributes('disabled')).toBeDefined()

    // Clicking an available seat selects it and enables step 3 CTA
    await wrapper.find('[data-test="public-seat-cell"]').trigger('click')
    expect(store.selectedSeatNumbers).toEqual([1])
    expect(wrapper.find('[data-test="goto-occupants-btn"]').attributes('disabled')).toBeUndefined()

    // Back to Salidas
    await wrapper.find('[data-test="back-to-salidas-btn"]').trigger('click')
    expect(store.bookingStep).toBe(1)
  })
})
