import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { ref } from 'vue'
import {
  buildFloorDeckRows,
  ERROR_BATCH_SEQUENCE_OVERFLOW,
  ERROR_BATCH_SIZE_OUT_OF_RANGE,
  ERROR_BRAND_TOO_LONG,
  ERROR_BUS_NUMBER_BATCH_DUPLICATED,
  ERROR_BUS_NUMBER_INVALID,
  ERROR_DOBLE_PISO_SEATS_OUT_OF_RANGE,
  ERROR_ESTANDAR_SEATS_OUT_OF_RANGE,
  ERROR_FIRST_FLOOR_OUT_OF_RANGE,
  ERROR_FIRST_FLOOR_REQUIRED,
  ERROR_MIN_ACTIVE_SEATS,
  ERROR_PLATE_BATCH_DUPLICATED,
  ERROR_PLATE_INVALID_FORMAT,
  getBatchLimitsError,
  getBrandError,
  getBusNumberError,
  getFirstFloorError,
  getManufactureYearError,
  getPlateError,
  getSeatCountError,
  normalizePlate,
  sanitizeNumericDigits,
} from '@/lib/bus-validators'
import * as apiClientModule from '@/services/api-client'
import {
  createBus,
  createBusesBatch,
  getBusDeactivationImpact,
  getBuses,
  getBusSeats,
  updateBus,
  updateBusSeatStatus,
  updateBusStatus,
  type BusItem,
} from '@/services/buses.service'
import { useBusesStore } from '@/stores/buses.store'
import { useBuses, useBusForm } from '@/composables/useBuses'
import { useBusBatch } from '@/composables/useBusBatch'
import { useBusSeats } from '@/composables/useBusSeats'

const sampleBus = (overrides: Partial<BusItem> = {}): BusItem => ({
  id: 1,
  cooperativa_id: 10,
  bus_number: 12,
  plate: 'LAA-1234',
  bus_type: 'ESTANDAR',
  seat_count: 40,
  first_floor_seat_count: null,
  active_seats_count: 40,
  brand: 'Hino',
  manufacture_year: 2023,
  status: 'EN_SERVICIO',
  structure_locked: false,
  created_at: '2026-11-30T12:00:00Z',
  updated_at: '2026-11-30T12:00:00Z',
  ...overrides,
})

describe('Group 4.2 - Bus & Seat Validators', () => {
  it('validates bus numbers, plates, brand, and manufacture year boundaries', () => {
    expect(getBusNumberError('1')).toBeNull()
    expect(getBusNumberError('999')).toBeNull()
    expect(getBusNumberError('0')).toBe(ERROR_BUS_NUMBER_INVALID)
    expect(getBusNumberError('1000')).toBe(ERROR_BUS_NUMBER_INVALID)

    expect(normalizePlate('  laa-1234 ')).toBe('LAA-1234')
    expect(getPlateError('laa-123')).toBeNull()
    expect(getPlateError('PBA-9876')).toBeNull()
    expect(getPlateError('LA-1234')).toBe(ERROR_PLATE_INVALID_FORMAT)

    expect(getBrandError('A'.repeat(50))).toBeNull()
    expect(getBrandError('A'.repeat(51))).toBe(ERROR_BRAND_TOO_LONG)

    expect(getManufactureYearError('2000', 2026)).toBeNull()
    expect(getManufactureYearError('2026', 2026)).toBeNull()
    expect(getManufactureYearError('1999', 2026)).toContain('2000')
    expect(getManufactureYearError('2027', 2026)).toContain('2026')

    expect(sanitizeNumericDigits('222222', 3)).toBe('222')
    expect(sanitizeNumericDigits('4a5b9', 2)).toBe('45')
    expect(sanitizeNumericDigits('20269', 4)).toBe('2026')
  })

  it('validates seat capacity by bus type and two-floor distribution', () => {
    expect(getSeatCountError('ESTANDAR', 39)).toBe(ERROR_ESTANDAR_SEATS_OUT_OF_RANGE)
    expect(getSeatCountError('ESTANDAR', 40)).toBeNull()
    expect(getSeatCountError('ESTANDAR', 45)).toBeNull()
    expect(getSeatCountError('ESTANDAR', 46)).toBe(ERROR_ESTANDAR_SEATS_OUT_OF_RANGE)
    expect(getFirstFloorError('ESTANDAR', 40, '')).toBeNull()

    expect(getSeatCountError('DOBLE_PISO', 42)).toBe(ERROR_DOBLE_PISO_SEATS_OUT_OF_RANGE)
    expect(getSeatCountError('DOBLE_PISO', 43)).toBeNull()
    expect(getSeatCountError('DOBLE_PISO', 64)).toBeNull()
    expect(getSeatCountError('DOBLE_PISO', 65)).toBe(ERROR_DOBLE_PISO_SEATS_OUT_OF_RANGE)
    expect(getFirstFloorError('DOBLE_PISO', 60, '')).toBe(ERROR_FIRST_FLOOR_REQUIRED)
    expect(getFirstFloorError('DOBLE_PISO', 60, 11)).toBe(ERROR_FIRST_FLOOR_OUT_OF_RANGE)
    expect(getFirstFloorError('DOBLE_PISO', 60, 17)).toBe(ERROR_FIRST_FLOOR_OUT_OF_RANGE)
    expect(getFirstFloorError('DOBLE_PISO', 60, 12)).toBeNull()
    expect(getFirstFloorError('DOBLE_PISO', 60, 16)).toBeNull()
  })

  it('validates batch limits and builds 2+2 deck rows with incomplete last row', () => {
    expect(getBatchLimitsError(30, 970)).toEqual({})
    expect(getBatchLimitsError(31, 1).count).toBe(ERROR_BATCH_SIZE_OUT_OF_RANGE)
    expect(getBatchLimitsError(5, 998).initialNumber).toBe(ERROR_BATCH_SEQUENCE_OVERFLOW)

    const seats = Array.from({ length: 6 }, (_, i) => ({ seat_number: i + 1 }))
    const rows = buildFloorDeckRows(seats)
    expect(rows).toHaveLength(2)
    expect(rows[0]!.leftSide.map((s) => s?.seat_number)).toEqual([1, 2])
    expect(rows[0]!.rightSide.map((s) => s?.seat_number)).toEqual([3, 4])
    expect(rows[1]!.leftSide.map((s) => s?.seat_number)).toEqual([5, 6])
    expect(rows[1]!.rightSide).toEqual([null, null])
  })
})

describe('Group 4.1 & 4.3 - Buses Service, Store, and Composables', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.restoreAllMocks()
  })

  it('calls exact REST endpoints, HTTP methods, and propagates 403/422 errors', async () => {
    const spy = vi.spyOn(apiClientModule, 'apiClient').mockResolvedValue({} as never)

    await getBuses({ search: 'LAA', status: 'EN_SERVICIO', bus_type: 'ESTANDAR' })
    expect(spy).toHaveBeenCalledWith('/buses', 'GET', {
      params: { search: 'LAA', status: 'EN_SERVICIO', bus_type: 'ESTANDAR' },
    })

    await createBus({ bus_number: 1, plate: 'LAA-1001', bus_type: 'ESTANDAR', seat_count: 40 })
    expect(spy).toHaveBeenCalledWith('/buses', 'POST', {
      body: { bus_number: 1, plate: 'LAA-1001', bus_type: 'ESTANDAR', seat_count: 40 },
    })

    await createBusesBatch({
      initial_bus_number: 10,
      items: [{ bus_number: 10, plate: 'LAA-1010', bus_type: 'ESTANDAR', seat_count: 40 }],
    })
    expect(spy).toHaveBeenCalledWith('/buses/lote', 'POST', expect.any(Object))

    await updateBus(5, { bus_number: 5, plate: 'LAA-5005' })
    expect(spy).toHaveBeenCalledWith('/buses/5', 'PUT', {
      body: { bus_number: 5, plate: 'LAA-5005' },
    })

    await updateBusStatus(5, { status: 'EN_REPOSO' })
    expect(spy).toHaveBeenCalledWith('/buses/5/estado', 'PATCH', {
      body: { status: 'EN_REPOSO' },
    })

    await getBusDeactivationImpact(5)
    expect(spy).toHaveBeenCalledWith('/buses/5/impacto-desactivacion', 'GET')

    await getBusSeats(5)
    expect(spy).toHaveBeenCalledWith('/buses/5/asientos', 'GET')

    await updateBusSeatStatus(5, 12, { is_active: false })
    expect(spy).toHaveBeenCalledWith('/buses/5/asientos/12', 'PATCH', {
      body: { is_active: false },
    })

    // 403 & 422 propagation
    spy.mockRejectedValueOnce({
      status: 403,
      message: 'Por el momento, su cooperativa se encuentra desactivada',
      detail: { code: 'COOPERATIVA_ASIGNADA_INACTIVA' },
    })
    await expect(
      createBus({ bus_number: 2, plate: 'LAA-1002', bus_type: 'ESTANDAR', seat_count: 40 }),
    ).rejects.toMatchObject({ status: 403 })

    spy.mockRejectedValueOnce({
      status: 422,
      message: 'El lote contiene errores de validación',
      detail: {
        message: 'El lote contiene errores de validación',
        row_errors: [{ row_index: 0, errors: { plate: 'Duplicada' } }],
      },
    })
    await expect(
      createBusesBatch({
        items: [{ bus_number: 2, plate: 'LAA-1002', bus_type: 'ESTANDAR', seat_count: 40 }],
      }),
    ).rejects.toMatchObject({ status: 422 })
  })

  it('manages store state, inactive cooperative flag, filters, form, batch sequence, and seat minimum', async () => {
    const spy = vi.spyOn(apiClientModule, 'apiClient')
    const store = useBusesStore()

    spy.mockResolvedValueOnce({
      items: [sampleBus({ id: 1, bus_number: 10, plate: 'LAA-1010' })],
      total: 1,
      cooperativa_is_active: true,
    } as never)
    await store.fetchBuses()
    expect(store.isCooperativeInactive).toBe(false)
    expect(store.buses).toHaveLength(1)

    // Deactivated cooperative response marks store inactive and clears visible buses
    spy.mockResolvedValueOnce({
      items: [sampleBus()],
      total: 1,
      cooperativa_is_active: false,
    } as never)
    await store.fetchBuses()
    expect(store.isCooperativeInactive).toBe(true)
    expect(store.buses).toHaveLength(0)

    // useBuses filtering
    const listRef = ref([
      sampleBus({ id: 1, bus_number: 10, plate: 'LAA-1010', status: 'EN_SERVICIO' }),
      sampleBus({ id: 2, bus_number: 25, plate: 'PBA-2525', status: 'EN_REPOSO', bus_type: 'DOBLE_PISO' }),
    ])
    const { searchQuery, statusFilter, filteredBuses } = useBuses(listRef)
    searchQuery.value = 'pba'
    statusFilter.value = 'EN_REPOSO'
    expect(filteredBuses.value).toHaveLength(1)
    expect(filteredBuses.value[0]!.bus_number).toBe(25)

    // useBusForm structure lock omits structure fields on update
    const form = useBusForm()
    form.resetForm(sampleBus({ structure_locked: true, bus_number: 15 }))
    expect(form.isStructureLocked.value).toBe(true)
    const updPayload = form.buildUpdatePayload()
    expect(updPayload.bus_type).toBeUndefined()
    expect(updPayload.seat_count).toBeUndefined()

    // useBusBatch sequence autocomplete + duplicate row detection + server error mapping
    const batch = useBusBatch()
    batch.batchCount.value = '3'
    batch.initialBusNumber.value = '50'
    expect(batch.generateTableRows()).toBe(true)
    expect(batch.rows.value.map((r) => r.bus_number)).toEqual(['50', '51', '52'])
    batch.rows.value[0]!.plate = 'laa-5000'
    batch.rows.value[1]!.plate = 'LAA-5000' // duplicate plate
    batch.rows.value[2]!.bus_number = '50' // duplicate number
    batch.rows.value[2]!.plate = 'LAA-5002'
    expect(batch.validateRows()).toBe(false)
    expect(batch.rowErrors.value[0]?.plate).toBe(ERROR_PLATE_BATCH_DUPLICATED)
    expect(batch.rowErrors.value[2]?.bus_number).toBe(ERROR_BUS_NUMBER_BATCH_DUPLICATED)

    batch.applyServerErrors(
      {
        message: 'Error servidor',
        row_errors: [{ row_index: 1, errors: { plate: 'Ya existe' } }],
      },
      'Fallback',
    )
    expect(batch.rowErrors.value[1]?.plate).toBe('Ya existe')

    // useBusSeats blocks deactivating when at minimum of 10 active seats
    const tenActiveSeats = Array.from({ length: 30 }, (_, idx) => ({
      id: idx + 1,
      bus_id: 1,
      seat_number: idx + 1,
      floor: 1,
      is_active: idx < 10,
    }))
    spy.mockResolvedValueOnce({
      bus_id: 1,
      bus_number: 10,
      plate: 'LAA-1010',
      bus_type: 'ESTANDAR',
      seat_count: 30,
      first_floor_seat_count: null,
      active_seats_count: 10,
      min_active_seats: 10,
      seats: tenActiveSeats,
    } as never)

    const seatsComposable = useBusSeats()
    await seatsComposable.loadSeats(1)
    expect(seatsComposable.isAtMinimumActiveSeats.value).toBe(true)
    const ok = await seatsComposable.toggleSeat(seatsComposable.seatMap.value!.seats[0]!)
    expect(ok).toBe(false)
    expect(seatsComposable.errorMessage.value).toBe(ERROR_MIN_ACTIVE_SEATS)
  })
})
