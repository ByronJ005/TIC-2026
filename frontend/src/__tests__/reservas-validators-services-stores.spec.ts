import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { apiClient } from '@/services/api-client'
import {
  getPublicCooperativeFrequencies,
  getPublicCooperatives,
  getPublicLocalities,
  getPublicTripDetail,
  getPublicTripSeatMap,
  searchPublicTrips,
  type PublicFrequencyItem,
  type PublicTripItem,
} from '@/services/catalogo.service'
import {
  computeSuggestedDateForFrequency,
  formatDurationMinutes,
  formatTarifa,
  TARIFA_POR_CONFIRMAR_LABEL,
  validateTripSearchParams,
} from '@/lib/reservas-validators'
import { useReservasStore } from '@/stores/reservas.store'
import { useSeatMapView } from '@/composables/useSeatMapView'

vi.mock('@/services/api-client', () => ({
  apiClient: vi.fn<(...args: unknown[]) => Promise<unknown>>(),
  AUTH_TOKEN_KEY: 'auth_token',
  AUTH_USER_KEY: 'auth_user',
}))

const mockedApiClient = vi.mocked(apiClient)

const sampleTrip: PublicTripItem = {
  id: 10,
  cooperativa_id: 2,
  cooperativa_name: 'Cooperativa Alfa',
  cooperativa_logo_url: null,
  route_id: 5,
  route_name: 'Loja - Cuenca',
  origin_id: 1,
  origin_name: 'Loja',
  destination_id: 2,
  destination_name: 'Cuenca',
  distance_km: '210.00',
  estimated_time_minutes: 210,
  departure_at: '2026-12-15T12:00:00Z',
  estimated_arrival_at: '2026-12-15T15:30:00Z',
  local_date: '2026-12-15',
  bus_number: 14,
  bus_type: 'ESTANDAR',
  bus_brand: 'Hino',
  service_category: 'VIP',
  base_price: '9.50',
  surcharge_percentage: '15.00',
  effective_price: '10.95',
  total_seats: 40,
  available_seats: 12,
  is_sold_out: false,
}

describe('catalogo.service', () => {
  beforeEach(() => {
    mockedApiClient.mockReset()
  })

  it('invokes all six public catalog endpoints with expected paths and params', async () => {
    mockedApiClient.mockResolvedValue({ items: [], total: 0 })

    await getPublicCooperatives()
    expect(mockedApiClient).toHaveBeenCalledWith('/catalogo/cooperativas', 'GET')

    await getPublicCooperativeFrequencies(7)
    expect(mockedApiClient).toHaveBeenCalledWith('/catalogo/cooperativas/7/frecuencias', 'GET')

    await getPublicLocalities('Loja')
    expect(mockedApiClient).toHaveBeenCalledWith('/catalogo/localidades', 'GET', {
      params: { search: 'Loja' },
    })

    await searchPublicTrips({ origin_id: 1, destination_id: 2, date: '2026-12-15' })
    expect(mockedApiClient).toHaveBeenCalledWith('/catalogo/turnos', 'GET', {
      params: { origin_id: 1, destination_id: 2, date: '2026-12-15' },
    })

    await getPublicTripDetail(10)
    expect(mockedApiClient).toHaveBeenCalledWith('/catalogo/turnos/10', 'GET')

    await getPublicTripSeatMap(10)
    expect(mockedApiClient).toHaveBeenCalledWith('/catalogo/turnos/10/asientos', 'GET')
  })
})

describe('reservas-validators', () => {
  it('validates origin, destination, and non-past date', () => {
    expect(validateTripSearchParams(null, 2, '2026-12-15', '2026-12-10')).toBeTruthy()
    expect(validateTripSearchParams(1, null, '2026-12-15', '2026-12-10')).toBeTruthy()
    expect(validateTripSearchParams(1, 1, '2026-12-15', '2026-12-10')).toContain('distintos')
    expect(validateTripSearchParams(1, 2, '2026-12-09', '2026-12-10')).toContain('anterior')
    expect(validateTripSearchParams(1, 2, '2026-12-10', '2026-12-10')).toBeNull()
  })

  it('computes suggested date for a frequency based on weekdays', () => {
    // 2026-12-10 is Thursday (ISO weekday 4)
    expect(computeSuggestedDateForFrequency([4, 5], '2026-12-01', null, '2026-12-10')).toBe(
      '2026-12-10',
    )
    // Only Saturdays (ISO weekday 6) -> 2026-12-12
    expect(computeSuggestedDateForFrequency([6], '2026-12-01', null, '2026-12-10')).toBe(
      '2026-12-12',
    )
  })

  it('formats prices, fallback label, and durations', () => {
    expect(formatTarifa('10.95')).toBe('$10.95')
    expect(formatTarifa(9.5)).toBe('$9.50')
    expect(formatTarifa(null)).toBe(TARIFA_POR_CONFIRMAR_LABEL)
    expect(formatDurationMinutes(210)).toBe('3h 30m')
    expect(formatDurationMinutes(45)).toBe('45m')
  })
})

describe('reservas.store & composables', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    mockedApiClient.mockReset()
  })

  it('jumps from a frequency, sets cooperative filter, and runs search automatically', async () => {
    mockedApiClient.mockImplementation(async (endpoint: string) => {
      if (endpoint === '/catalogo/localidades') {
        return {
          items: [
            { id: 1, name: 'Loja' },
            { id: 2, name: 'Cuenca' },
          ],
          total: 2,
        }
      }
      if (endpoint === '/catalogo/turnos') {
        return { items: [sampleTrip], total: 1 }
      }
      return { items: [], total: 0 }
    })

    const store = useReservasStore()
    store.activeTab = 'cooperativas'

    const freq: PublicFrequencyItem = {
      id: 99,
      cooperativa_id: 2,
      route_id: 5,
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

    await store.jumpFromFrequency(freq)

    expect(store.activeTab).toBe('reservar')
    expect(store.bookingStep).toBe(1)
    expect(store.originId).toBe(1)
    expect(store.destinationId).toBe(2)
    expect(store.selectedCooperativeFilterId).toBe(2)
    expect(store.hasSearched).toBe(true)
    expect(store.filteredTrips).toHaveLength(1)
  })

  it('builds floor decks in useSeatMapView and ignores sold-out trips', async () => {
    mockedApiClient.mockResolvedValue({
      trip_id: 10,
      bus_type: 'DOBLE_PISO',
      first_floor_seat_count: 2,
      total_seats: 4,
      available_seats: 2,
      unavailable_seats: 1,
      reserved_seats: 1,
      sold_seats: 0,
      seats: [
        { seat_number: 1, floor: 1, status: 'DISPONIBLE' },
        { seat_number: 2, floor: 1, status: 'BLOQUEADO' },
        { seat_number: 3, floor: 2, status: 'DISPONIBLE' },
        { seat_number: 4, floor: 2, status: 'RESERVADO' },
      ],
    })

    const store = useReservasStore()
    const { floorDecks } = useSeatMapView()

    await store.openTripSeatMap({ ...sampleTrip, is_sold_out: true })
    expect(store.bookingStep).toBe(1)

    await store.openTripSeatMap(sampleTrip)
    expect(store.bookingStep).toBe(2)
    expect(floorDecks.value).toHaveLength(2)
    expect(floorDecks.value[0]?.label).toBe('Piso 1')
    expect(floorDecks.value[1]?.label).toBe('Piso 2')
  })
})
