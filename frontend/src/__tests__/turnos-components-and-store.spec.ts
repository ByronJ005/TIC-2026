import { beforeEach, describe, expect, it, vi } from 'vitest'
import { DOMWrapper, flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import BusStatusDialog from '@/components/buses/BusStatusDialog.vue'
import RouteDeactivationDialog from '@/components/rutas/RouteDeactivationDialog.vue'
import RouteSuspensionDialog from '@/components/rutas/RouteSuspensionDialog.vue'
import AffectedTripDialog from '@/components/turnos/AffectedTripDialog.vue'
import FrequencyDialog from '@/components/turnos/FrequencyDialog.vue'
import TripAssignmentDialog from '@/components/turnos/TripAssignmentDialog.vue'
import TripGenerationDialog from '@/components/turnos/TripGenerationDialog.vue'
import TripLifecycleDialog from '@/components/turnos/TripLifecycleDialog.vue'
import TripSeatsDialog from '@/components/turnos/TripSeatsDialog.vue'
import { useFrequencyForm } from '@/composables/useFrequencies'
import { useTripGeneration } from '@/composables/useTripGeneration'
import { getEcuadorTodayIso } from '@/lib/turnos-validators'
import type { BusItem } from '@/services/buses.service'
import * as api from '@/services/turnos.service'
import type { Route } from '@/services/rutas.service'
import { useRutasStore } from '@/stores/rutas.store'
import { useTurnosStore } from '@/stores/turnos.store'
import TurnosView from '@/views/TurnosView.vue'

const route: Route = {
  id: 1,
  cooperativa_id: 1,
  origin_id: 1,
  destination_id: 2,
  name: 'Loja – Cuenca',
  distance_km: 210,
  estimated_time_minutes: 240,
  current_price: '10.00',
  is_active: true,
  created_at: '',
  updated_at: '',
}
const frequency: api.FrequencyItem = {
  id: 10,
  cooperativa_id: 1,
  route_id: 1,
  route_name: route.name,
  origin_name: 'Loja',
  destination_name: 'Cuenca',
  mode: 'HORA_FIJA',
  departure_time: '08:00:00',
  start_time: null,
  end_time: null,
  interval_minutes: null,
  weekdays: [1, 2, 3, 4, 5, 6, 7],
  valid_from: getEcuadorTodayIso(),
  valid_until: null,
  service_category: 'NORMAL',
  surcharge_fare_id: null,
  surcharge_fare_name: null,
  surcharge_percentage: null,
  is_active: true,
  status: 'ACTIVA',
  estimated_daily_departures: 1,
  route_locked: true,
  created_at: '',
  updated_at: '',
}
const trip = {
  id: 32,
  route_name: route.name,
  effective_status: 'PROGRAMADO',
  bus_id: 5,
  departure_at: '2099-01-01T13:00:00Z',
  active_reservations_count: 0,
} as api.TripItem
const bus: BusItem = {
  id: 5,
  cooperativa_id: 1,
  bus_number: 5,
  plate: 'LAA-1234',
  bus_type: 'ESTANDAR',
  seat_count: 40,
  first_floor_seat_count: null,
  active_seats_count: 39,
  brand: null,
  manufacture_year: null,
  structure_locked: true,
  status: 'EN_SERVICIO',
  created_at: '',
  updated_at: '',
}
const dialog = new DOMWrapper(document.body)
const attachTo = document.body

describe('Gestión de turnos', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.restoreAllMocks()
  })

  it('carga las frecuencias en modo de solo lectura y normaliza las horas de la API', async () => {
    vi.spyOn(api, 'getFrequencies').mockResolvedValue({
      items: [frequency],
      total: 1,
      cooperativa_is_active: false,
    })
    const store = useTurnosStore()
    await store.fetchFrequencies()
    expect(store.isCooperativeInactive).toBe(true)
    expect(store.frequencies).toEqual([frequency])
    const form = useFrequencyForm()
    form.populateFromFrequency(frequency)
    expect(form.validateAndBuildPayload(false)?.departure_time).toBe('08:00')
  })

  it('muestra las frecuencias y los turnos, y oculta la escritura con cooperativa desactivada', async () => {
    vi.spyOn(api, 'getFrequencies').mockResolvedValue({
      items: [frequency],
      total: 1,
      cooperativa_is_active: false,
    })
    const listTrips = vi.spyOn(api, 'getTrips').mockResolvedValue({
      items: [{ ...trip, service_category: 'NORMAL', trip_type: 'REGULAR' }],
      total: 1,
      cooperativa_is_active: false,
    })
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/dashboard/turnos', name: 'turnos', component: TurnosView },
        {
          path: '/dashboard/turnos/afectados',
          name: 'turnos-afectados',
          component: { template: '<div />' },
        },
      ],
    })
    await router.push({ name: 'turnos' })
    const wrapper = mount(TurnosView, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('modo de solo lectura')
    expect(wrapper.text()).toContain('Loja – Cuenca')
    expect(wrapper.text()).not.toContain('Nueva frecuencia')
    await wrapper
      .get('[role=tab][aria-selected=false]')
      .trigger('mousedown', { button: 0, ctrlKey: false })
    expect(wrapper.text()).toContain('Programado')
    expect(wrapper.text()).not.toContain('Nuevo turno extra')
    expect(listTrips).toHaveBeenCalledWith(
      expect.objectContaining({ date_from: getEcuadorTodayIso() }),
    )
    wrapper.unmount()
  })

  it('mantiene bloqueada la ruta de una frecuencia con historial y permite editar su horario', async () => {
    const save = vi.spyOn(api, 'updateFrequency').mockResolvedValue(frequency)
    const wrapper = mount(FrequencyDialog, {
      props: { frequency, routes: [route], fares: [] },
      attachTo,
    })
    await flushPromises()
    expect(dialog.get('select').attributes('disabled')).toBeDefined()
    await dialog.get('input[type=time]').setValue('10:30')
    await dialog.get('form').trigger('submit')
    expect(save).toHaveBeenCalledWith(
      frequency.id,
      expect.objectContaining({ route_id: route.id, departure_time: '10:30' }),
    )
    wrapper.unmount()
  })

  it('estima las salidas según los días y vigencia efectivos', () => {
    const form = useTripGeneration(
      ref([{ ...frequency, valid_from: '2099-01-01', valid_until: '2099-01-03' }]),
    )
    form.startDate.value = '2099-01-01'
    form.daysCount.value = 30
    expect(form.estimatedCandidateSlots.value).toBe(3)
  })

  it('rechaza un rango superior a 30 días y muestra un resultado parcial', async () => {
    const generate = vi.spyOn(api, 'generateTrips').mockResolvedValue({
      generation_batch_id: 'lote',
      created_count: 1,
      created_trip_ids: [32],
      skipped_count: 2,
      skipped_by_reason: { YA_EXISTE: 2 },
      skipped_items: [],
      rejected_count: 1,
      rejected_items: [
        {
          frequency_id: 21,
          route_id: 1,
          reason_code: 'RUTA_INACTIVA',
          message: 'La ruta está inactiva',
        },
      ],
      assigned_bus_count: 0,
      unassigned_bus_count: 0,
    })
    const wrapper = mount(TripGenerationDialog, {
      props: { frequencies: [frequency], buses: [] },
      attachTo,
    })
    await flushPromises()
    await dialog.get('input[inputmode=numeric]').setValue('31')
    await dialog.get('form').trigger('submit')
    expect(dialog.get('[role=alert]').text()).toContain('entre 1 y 30')
    expect(generate).not.toHaveBeenCalled()
    await dialog.get('input[inputmode=numeric]').setValue('15')
    await dialog.get('form').trigger('submit')
    await flushPromises()
    expect(dialog.get('[role=status]').text()).toContain('La ruta está inactiva')
    expect(dialog.text()).toContain('Ya existe un turno para esa salida')
    wrapper.unmount()
  })

  it('oculta recargo en NORMAL, exige recargo en VIP y muestra nota de rutas elegibles', async () => {
    const create = vi.spyOn(api, 'createFrequency').mockResolvedValue(frequency)
    const wrapper = mount(FrequencyDialog, {
      props: {
        frequency: null,
        routes: [route],
        fares: [
          {
            id: 9,
            cooperativa_id: 2,
            name: 'Recargo VIP',
            adjustment_type: 'RECARGO',
            percentage: 15,
            signed_percentage: 15,
            formatted_percentage: '+15%',
            requires_verification: false,
            is_active: true,
            created_at: '2026-12-01T00:00:00Z',
            updated_at: '2026-12-01T00:00:00Z',
          },
        ],
      },
      attachTo,
    })
    await flushPromises()
    expect(dialog.text()).toContain(
      'Solo se cargan las rutas adoptadas y específicas activas con precio configurado.',
    )
    // En NORMAL no aparece el selector de Recargo
    expect(dialog.findAll('select').length).toBe(3)
    // Cambiar a VIP muestra el selector de Recargo y lo exige
    const selects = dialog.findAll('select')
    await selects[0]!.setValue(String(route.id))
    await selects[2]!.setValue('VIP')
    expect(dialog.findAll('select').length).toBe(4)
    await dialog.get('form').trigger('submit')
    expect(dialog.get('[role=alert]').text()).toContain('VIP requiere seleccionar')
    expect(create).not.toHaveBeenCalled()
    await dialog.findAll('select')[3]!.setValue('9')
    await dialog.get('form').trigger('submit')
    await flushPromises()
    expect(create).toHaveBeenCalledWith(
      expect.objectContaining({ service_category: 'VIP', surcharge_fare_id: 9 }),
    )
    wrapper.unmount()
  })

  it('exige un motivo de 5 a 200 caracteres antes de cancelar', async () => {
    const cancel = vi.spyOn(api, 'cancelTrip').mockResolvedValue(trip)
    const wrapper = mount(TripLifecycleDialog, {
      props: { ids: [trip.id], mode: 'cancelar' },
      attachTo,
    })
    await flushPromises()
    await dialog.get('textarea').setValue('1234')
    await dialog.get('form').trigger('submit')
    expect(dialog.get('[role=alert]').text()).toContain('5 y 200')
    expect(cancel).not.toHaveBeenCalled()
    await dialog.get('textarea').setValue('Cambio operativo')
    await dialog.get('form').trigger('submit')
    expect(cancel).toHaveBeenCalledWith(trip.id, { reason: 'Cambio operativo' })
    wrapper.unmount()
  })

  it('carga los reemplazos elegibles y exige reconocer el aviso de continuidad', async () => {
    const load = vi.spyOn(api, 'getEligibleBuses').mockResolvedValue({
      items: [
        {
          bus_id: 5,
          bus_number: 5,
          plate: 'LAA-1234',
          bus_type: 'ESTANDAR',
          seat_count: 40,
          active_seats_count: 39,
          status: 'EN_SERVICIO',
          logical_location_id: 2,
          logical_location_unknown: false,
          has_continuity_warning: true,
          continuity_warnings: ['El bus está en otra localidad'],
        },
      ],
      suggest_cancel: false,
    })
    const replace = vi.spyOn(api, 'replaceTripBus').mockResolvedValue(trip)
    const wrapper = mount(TripAssignmentDialog, {
      props: { trips: [trip], mode: 'replace' },
      attachTo,
    })
    await flushPromises()
    expect(load).toHaveBeenCalledWith(trip.id, true)
    await dialog.get('select').setValue('5')
    expect(dialog.text()).toContain('El bus está en otra localidad')
    expect(dialog.get('button[type=submit]').attributes('disabled')).toBeDefined()
    await dialog.get('input[type=checkbox]').setValue(true)
    await dialog.get('form').trigger('submit')
    expect(replace).toHaveBeenCalledWith(trip.id, {
      bus_id: 5,
      acknowledge_continuity_warning: true,
    })
    wrapper.unmount()
  })

  it('impide bajar de 10 asientos sin bloquear y envía el motivo como texto', async () => {
    const seats: api.TripSeatItem[] = Array.from({ length: 11 }, (_, index) => ({
      id: index + 1,
      trip_id: trip.id,
      seat_number: index + 1,
      floor: 1,
      status: 'DISPONIBLE',
      block_reason: null,
      block_origin: null,
      blocked_by_user_id: null,
      blocked_at: null,
    }))
    vi.spyOn(api, 'getTripSeats').mockResolvedValue({
      trip_id: trip.id,
      bus_id: 5,
      bus_type: 'ESTANDAR',
      first_floor_seat_count: null,
      total_seats: 11,
      available_seats: 11,
      blocked_seats: 0,
      reserved_seats: 0,
      sold_seats: 0,
      seats,
    })
    const block = vi.spyOn(api, 'blockTripSeat').mockResolvedValue({
      ...seats[0]!,
      status: 'BLOQUEADO',
      block_origin: 'MANUAL',
      block_reason: 'Revisión',
    })
    const wrapper = mount(TripSeatsDialog, { props: { trip }, attachTo })
    await flushPromises()
    await dialog.get('[aria-label="Asiento 1, Disponible"]').trigger('click')
    await dialog.get('textarea').setValue('Revisión')
    await dialog.get('form').trigger('submit')
    await flushPromises()
    expect(block).toHaveBeenCalledWith(trip.id, 1, 'Revisión')
    await dialog.get('[aria-label="Asiento 2, Disponible"]').trigger('click')
    expect(dialog.get('button[type=submit]').attributes('disabled')).toBeDefined()
    expect(dialog.text()).toContain('al menos 10 asientos')
    wrapper.unmount()
  })

  it('exige CONFIRMAR antes de dar de baja un bus en curso', async () => {
    const wrapper = mount(BusStatusDialog, {
      props: {
        bus,
        isOpen: true,
        mode: 'DEACTIVATE',
        impact: {
          bus_id: bus.id,
          can_deactivate: false,
          has_in_progress_trip: true,
          future_trips_count: 1,
          affected_reservations_count: 0,
        },
      },
    })
    const button = (label: string) =>
      wrapper.findAll('button').find((item) => item.text() === label)!
    await button('Baja de emergencia').trigger('click')
    await wrapper.get('textarea').setValue('Avería en carretera')
    await button('Confirmar baja de emergencia').trigger('click')
    expect(wrapper.emitted('emergency')).toBeUndefined()
    await wrapper.get('input').setValue('CONFIRMAR')
    await button('Confirmar baja de emergencia').trigger('click')
    expect(wrapper.emitted('emergency')?.[0]).toEqual([
      { reason: 'Avería en carretera', confirmation_text: 'CONFIRMAR' },
    ])
    wrapper.unmount()
  })

  it('solicita una fecha igual o posterior al fin estimado para reprogramar una ruta suspendida', async () => {
    const resolve = vi.spyOn(api, 'resolveAffectedTrip').mockResolvedValue(trip)
    const wrapper = mount(AffectedTripDialog, {
      props: {
        trips: [trip],
        routeSuspended: true,
        suspensionEnd: '2099-01-03',
        mode: 'CAMBIAR_HORARIO',
      },
      attachTo,
    })
    await flushPromises()
    await dialog.get('input').setValue('2099-01-02T11:00')
    await dialog.get('form').trigger('submit')
    expect(dialog.get('[role=alert]').text()).toContain('igual o posterior al 2099-01-03')
    expect(resolve).not.toHaveBeenCalled()
    await dialog.get('input').setValue('2099-01-03T11:00')
    await dialog.get('form').trigger('submit')
    expect(resolve).toHaveBeenCalledWith(
      trip.id,
      expect.objectContaining({ departure_at: '2099-01-03T11:00' }),
    )
    wrapper.unmount()
  })

  it('suspende y levanta la suspensión a través del store de rutas', async () => {
    const store = useRutasStore()
    const detail = { ...route, stops: [], has_associations: true }
    const suspend = vi.spyOn(store, 'suspendGeneralRoute').mockResolvedValue(detail)
    const lift = vi.spyOn(store, 'liftSpecificRouteSuspension').mockResolvedValue(detail)
    const suspension = mount(RouteSuspensionDialog, { props: { route, general: true }, attachTo })
    await flushPromises()
    await dialog.get('textarea').setValue('Trabajos en la vía')
    await dialog.get('form').trigger('submit')
    expect(suspend).toHaveBeenCalledWith(
      route.id,
      expect.objectContaining({ reason: 'Trabajos en la vía' }),
    )
    suspension.unmount()
    const lifting = mount(RouteSuspensionDialog, {
      props: { route: { ...route, is_suspended: true } },
      attachTo,
    })
    await flushPromises()
    await dialog.get('form').trigger('submit')
    expect(lift).toHaveBeenCalledWith(route.id)
    lifting.unmount()
  })

  it('muestra los conteos de impacto antes de confirmar la desactivación de una ruta adoptada', async () => {
    const change = vi
      .spyOn(useRutasStore(), 'toggleAdoptionEstado')
      .mockRejectedValueOnce({
        status: 409,
        message: 'Confirme la desactivación',
        detail: {
          code: 'REQUIRES_CONFIRMATION',
          report: { active_trips_count: 2, active_reservations_count: 1 },
        },
      })
      .mockResolvedValueOnce(undefined)
    const wrapper = mount(RouteDeactivationDialog, {
      props: { id: 5, name: route.name, scope: 'adopted' },
      attachTo,
    })
    await flushPromises()
    await dialog.get('form').trigger('submit')
    await flushPromises()
    expect(change).toHaveBeenNthCalledWith(1, 5, false, false, undefined)
    expect(dialog.get('[role=status]').text()).toContain('2 turnos futuros · 1 reservas activas')
    expect(wrapper.emitted('saved')).toBeUndefined()
    await dialog.get('form').trigger('submit')
    await flushPromises()
    expect(change).toHaveBeenNthCalledWith(2, 5, false, true, undefined)
    expect(wrapper.emitted('saved')).toBeTruthy()
    wrapper.unmount()
  })
})
