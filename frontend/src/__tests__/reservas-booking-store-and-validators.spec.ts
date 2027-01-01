import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import {
  calculateTicketPrice,
  findDuplicateDocumentSeats,
  MAX_SEATS_PER_RESERVATION,
  validateHolderPhoneRequired,
} from '@/lib/reservas-validators'
import { useReservasStore } from '@/stores/reservas.store'
import type { PublicTripItem, PublicTripSeatMapResponse } from '@/services/catalogo.service'

vi.mock('@/services/catalogo.service', () => ({
  getPublicCooperatives: vi.fn<(...args: unknown[]) => Promise<unknown>>(),
  getPublicCooperativeFrequencies: vi.fn<(...args: unknown[]) => Promise<unknown>>(),
  getPublicLocalities: vi.fn<(...args: unknown[]) => Promise<unknown>>(),
  searchPublicTrips: vi.fn<(...args: unknown[]) => Promise<unknown>>(),
  getPublicTripDetail: vi.fn<(...args: unknown[]) => Promise<unknown>>(),
  getPublicTripSeatMap: vi.fn<(...args: unknown[]) => Promise<unknown>>(),
}))

vi.mock('@/services/reservas.service', () => ({
  getPublicTripFares: vi.fn<(...args: unknown[]) => Promise<unknown>>(),
  createReservation: vi.fn<(...args: unknown[]) => Promise<unknown>>(),
  getMyReservations: vi.fn<(...args: unknown[]) => Promise<unknown>>(),
  getMyReservationById: vi.fn<(...args: unknown[]) => Promise<unknown>>(),
  getSeatMapStreamUrl: vi.fn<(id: number) => string>(
    (id: number) => `http://localhost:8000/api/v1/catalogo/turnos/${id}/asientos/stream`,
  ),
}))

import * as catalogoService from '@/services/catalogo.service'
import * as reservasService from '@/services/reservas.service'

const sampleTrip: PublicTripItem = {
  id: 10,
  cooperativa_id: 1,
  cooperativa_name: 'Cooperativa Loja Internacional',
  cooperativa_logo_url: null,
  route_id: 2,
  route_name: 'Loja - Cuenca',
  origin_id: 1,
  origin_name: 'Loja',
  destination_id: 2,
  destination_name: 'Cuenca',
  distance_km: '210.00',
  estimated_time_minutes: 210,
  departure_at: '2026-12-16T12:00:00Z',
  estimated_arrival_at: '2026-12-16T15:30:00Z',
  local_date: '2026-12-16',
  bus_number: 14,
  bus_type: 'ESTANDAR',
  bus_brand: 'Hino',
  service_category: 'NORMAL',
  base_price: '9.55',
  surcharge_percentage: null,
  effective_price: '9.55',
  total_seats: 10,
  available_seats: 8,
  is_sold_out: false,
}

const sampleSeatMap: PublicTripSeatMapResponse = {
  trip_id: 10,
  bus_type: 'ESTANDAR',
  first_floor_seat_count: null,
  total_seats: 10,
  available_seats: 8,
  unavailable_seats: 1,
  reserved_seats: 1,
  sold_seats: 0,
  seats: [
    { seat_number: 1, floor: 1, status: 'DISPONIBLE' },
    { seat_number: 2, floor: 1, status: 'DISPONIBLE' },
    { seat_number: 3, floor: 1, status: 'DISPONIBLE' },
    { seat_number: 4, floor: 1, status: 'DISPONIBLE' },
    { seat_number: 5, floor: 1, status: 'DISPONIBLE' },
    { seat_number: 6, floor: 1, status: 'DISPONIBLE' },
    { seat_number: 7, floor: 1, status: 'DISPONIBLE' },
    { seat_number: 8, floor: 1, status: 'DISPONIBLE' },
    { seat_number: 9, floor: 1, status: 'RESERVADO' },
    { seat_number: 10, floor: 1, status: 'BLOQUEADO' },
  ],
}

describe('reservas booking validators', () => {
  it('calculates ticket price rounding upward to $0.05', () => {
    expect(calculateTicketPrice('9.55', 0)).toBe(9.55)
    expect(calculateTicketPrice('9.55', 50)).toBe(4.8)
    expect(calculateTicketPrice('9.55', 15)).toBe(8.15)
    expect(calculateTicketPrice('9.50', 50)).toBe(4.75)
    expect(calculateTicketPrice('10.00', 100)).toBe(0)
    expect(calculateTicketPrice(null, 50)).toBeNull()
  })

  it('validates mandatory 10-digit holder phone', () => {
    expect(validateHolderPhoneRequired('')).toContain('obligatorio')
    expect(validateHolderPhoneRequired('09912abc')).toContain('números')
    expect(validateHolderPhoneRequired('099123')).toContain('10 dígitos')
    expect(validateHolderPhoneRequired('0991234567')).toBeNull()
  })

  it('detects duplicate documents within the same reservation', () => {
    expect(
      findDuplicateDocumentSeats([
        { seat_number: 1, document_type: 'CEDULA', document_number: '1104680135' },
        { seat_number: 2, document_type: 'PASAPORTE', document_number: 'AB123456' },
      ]),
    ).toEqual([])

    expect(
      findDuplicateDocumentSeats([
        { seat_number: 1, document_type: 'CEDULA', document_number: '1104680135' },
        { seat_number: 3, document_type: 'CEDULA', document_number: ' 1104680135 ' },
      ]),
    ).toEqual([1, 3])
  })
})

describe('useReservasStore booking & live SSE updates', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  it('enforces max 6 seats per transaction and ignores non-available seats', async () => {
    vi.mocked(catalogoService.getPublicTripSeatMap).mockResolvedValue(
      structuredClone(sampleSeatMap),
    )

    const store = useReservasStore()
    await store.openTripSeatMap(sampleTrip)

    // Cannot select RESERVADO or BLOQUEADO seats
    store.toggleSeatSelection(9)
    store.toggleSeatSelection(10)
    expect(store.selectedSeatNumbers).toEqual([])

    // Select 6 available seats
    for (let s = 1; s <= MAX_SEATS_PER_RESERVATION; s += 1) {
      store.toggleSeatSelection(s)
    }
    expect(store.selectedSeatNumbers).toEqual([1, 2, 3, 4, 5, 6])
    expect(store.seatSelectionNotice).toBeNull()

    // 7th seat rejected with notice
    store.toggleSeatSelection(7)
    expect(store.selectedSeatNumbers).toEqual([1, 2, 3, 4, 5, 6])
    expect(store.seatSelectionNotice).toContain('6 asientos')

    // Deselecting works
    store.toggleSeatSelection(3)
    expect(store.selectedSeatNumbers).toEqual([1, 2, 4, 5, 6])
  })

  it('applies live SSE seat updates and removes conflicted preselected seats', async () => {
    vi.mocked(catalogoService.getPublicTripSeatMap).mockResolvedValue(
      structuredClone(sampleSeatMap),
    )

    const store = useReservasStore()
    await store.openTripSeatMap(sampleTrip)
    store.toggleSeatSelection(2)
    store.toggleSeatSelection(3)

    store.applyLiveSeatUpdates([{ seat_number: 2, status: 'RESERVADO' }])

    expect(store.selectedSeatNumbers).toEqual([3])
    expect(store.seatSelectionNotice).toContain('2')
    expect(store.seatMap?.reserved_seats).toBe(2)
    expect(store.seatMap?.available_seats).toBe(7)
  })

  it('handles 409 conflict on submit by capturing conflicting_seats and refreshing map', async () => {
    vi.mocked(catalogoService.getPublicTripSeatMap).mockResolvedValue(
      structuredClone(sampleSeatMap),
    )
    vi.mocked(reservasService.createReservation).mockRejectedValue({
      status: 409,
      message: 'Uno o más asientos seleccionados ya no están disponibles.',
      detail: {
        message: 'Uno o más asientos seleccionados ya no están disponibles.',
        conflicting_seats: [2],
      },
    })

    const store = useReservasStore()
    await store.openTripSeatMap(sampleTrip)
    store.toggleSeatSelection(2)

    const result = await store.submitReservation({
      trip_id: 10,
      holder_email: 'sofia@example.com',
      holder_phone: '0991234567',
      passengers: [
        {
          seat_number: 2,
          is_holder: true,
          first_name: 'Sofía',
          last_name: 'Jiménez',
          document_type: 'CEDULA',
          document_number: '1104680135',
          fare_source: 'REGULAR',
          fare_id: null,
        },
      ],
    })

    expect(result).toBeNull()
    expect(store.conflictingSeatNumbers).toEqual([2])
    expect(store.reservationSubmitError).toContain('no están disponibles')
    expect(catalogoService.getPublicTripSeatMap).toHaveBeenCalledTimes(2)
  })
})
