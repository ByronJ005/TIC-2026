<script setup lang="ts">
import { computed, ref } from 'vue'
import { Button } from '@/components/ui/button'
import TurnosDialog from './TurnosDialog.vue'
import { useTurnosAction } from '@/composables/useTurnosAction'
import {
  getTripReasonError,
  toEcuadorDateTimeLocalInput,
  type AffectedTripAction,
  type AffectedTripBatchAction,
} from '@/lib/turnos-validators'
import type { BusItem } from '@/services/buses.service'
import type { AffectedTripBatchResolveResponse, TripItem } from '@/services/turnos.service'
import { useTurnosStore } from '@/stores/turnos.store'

const props = defineProps<{
  trips: TripItem[]
  batch?: boolean
  suspensionEnd?: string | null
  routeSuspended?: boolean
  mode: AffectedTripAction | AffectedTripBatchAction
  buses?: BusItem[]
}>()
const emit = defineEmits<{ close: []; saved: []; finished: [] }>()
const store = useTurnosStore()
const { busy, error, run } = useTurnosAction()
const reason = ref('')
const busId = ref<number | ''>('')
const offset = ref(1)
const departure = ref(toEcuadorDateTimeLocalInput(props.trips[0]?.departure_at))
const acknowledge = ref(false)
const validation = ref<string | null>(null)
const summary = ref<AffectedTripBatchResolveResponse | null>(null)
const titles = {
  CAMBIAR_HORARIO: 'Cambiar fecha y hora',
  REANUDAR: 'Reanudar turno',
  CANCELAR: 'Cancelar turnos',
  DESPLAZAR_DIAS: 'Desplazar turnos por días',
  REEMPLAZAR_BUS: 'Reemplazar bus',
}
const reasonRequired = computed(
  () =>
    props.mode === 'CANCELAR' ||
    (['CAMBIAR_HORARIO', 'DESPLAZAR_DIAS'].includes(props.mode) &&
      props.trips.some((trip) => trip.active_reservations_count > 0)),
)
const requiresBus = computed(
  () =>
    props.mode === 'CAMBIAR_HORARIO' &&
    (props.trips[0]?.affected_cause === 'BAJA_BUS' || !props.trips[0]?.bus_id),
)
const candidates = computed(() => {
  const trip = props.trips[0]
  const requiredCapacity = Math.max(trip?.bus_seat_count ?? 0, trip?.original_bus_seat_count ?? 0)
  return (
    props.buses?.filter(
      (bus) =>
        bus.status !== 'INACTIVO' &&
        bus.seat_count >= requiredCapacity &&
        bus.active_seats_count >= (trip?.active_reservations_count ?? 0),
    ) ?? []
  )
})

function submit() {
  const trip = props.trips[0]
  if (!trip || props.mode === 'REEMPLAZAR_BUS') return
  validation.value = getTripReasonError(reason.value, reasonRequired.value)
  if (props.mode === 'CAMBIAR_HORARIO') {
    if (!departure.value) validation.value = 'Ingrese la nueva fecha y hora'
    else if (
      props.routeSuspended &&
      (!props.suspensionEnd || departure.value.slice(0, 10) < props.suspensionEnd)
    ) {
      validation.value = props.suspensionEnd
        ? `La salida debe ser igual o posterior al ${props.suspensionEnd}`
        : 'Levante la suspensión antes de cambiar el horario'
    } else if (requiresBus.value && !busId.value) {
      validation.value = 'Seleccione un bus para el nuevo horario'
    }
  }
  if (props.mode === 'DESPLAZAR_DIAS' && (!Number.isInteger(offset.value) || offset.value < 1)) {
    validation.value = 'Ingrese un número entero positivo de días'
  }
  if (validation.value) return

  return run(async () => {
    const text = reason.value.trim() || null
    if (props.batch && (props.mode === 'DESPLAZAR_DIAS' || props.mode === 'CANCELAR')) {
      summary.value = await store.resolveMultipleAffectedTrips({
        action: props.mode,
        trip_ids: props.trips.map(({ id }) => id),
        days_offset: props.mode === 'DESPLAZAR_DIAS' ? offset.value : null,
        reason: text,
      })
      emit('saved')
    } else if (props.mode !== 'DESPLAZAR_DIAS' && props.mode !== 'REEMPLAZAR_BUS') {
      await store.resolveSingleAffectedTrip(trip.id, {
        action: props.mode,
        departure_at: props.mode === 'CAMBIAR_HORARIO' ? departure.value : null,
        bus_id: props.mode === 'CAMBIAR_HORARIO' ? busId.value || null : null,
        reason: text,
        acknowledge_continuity_warning: acknowledge.value,
      })
      emit('finished')
    }
  })
}
</script>
<template>
  <TurnosDialog
    :title="titles[mode]"
    :busy="busy"
    :error="validation || error"
    @close="emit('close')"
  >
    <div v-if="summary" role="status" class="space-y-3 text-sm">
      <p class="font-medium">
        {{ summary.resolved_count }} resueltos · {{ summary.rejected_count }} rechazados
      </p>
      <ul class="max-h-64 space-y-1 overflow-auto">
        <li
          v-for="result in summary.results.filter((item) => !item.resolved)"
          :key="result.trip_id"
        >
          Turno {{ result.trip_id }} · {{ result.message }}
        </li>
      </ul>
    </div>
    <form
      v-else
      id="affected-form"
      class="turnos-fields space-y-4"
      novalidate
      @submit.prevent="submit"
    >
      <p class="text-sm text-muted-foreground">
        {{
          batch
            ? `${trips.length} turnos seleccionados`
            : `Turno ${trips[0]?.id} · ${trips[0]?.route_name}`
        }}
      </p>
      <label v-if="mode === 'CAMBIAR_HORARIO'"
        >Nueva salida (hora de Ecuador) <input v-model="departure" type="datetime-local"
      /></label>
      <label v-if="requiresBus"
        >Bus para el nuevo horario
        <select v-model="busId">
          <option value="">
            {{ candidates.length ? 'Seleccione un bus' : 'Sin buses con capacidad suficiente' }}
          </option>
          <option v-for="bus in candidates" :key="bus.id" :value="bus.id">
            Bus {{ bus.bus_number }} · {{ bus.plate }} · {{ bus.seat_count }} asientos
          </option>
        </select>
      </label>
      <label v-if="mode === 'DESPLAZAR_DIAS'"
        >Días a desplazar <input v-model.number="offset" type="number" min="1"
      /></label>
      <p v-if="mode === 'CAMBIAR_HORARIO' && routeSuspended" class="text-sm text-muted-foreground">
        {{
          suspensionEnd
            ? `La salida debe ser igual o posterior al ${suspensionEnd}.`
            : 'Levante la suspensión antes de cambiar el horario.'
        }}
      </p>
      <label
        >Motivo {{ reasonRequired ? '' : '(opcional)' }}
        <textarea v-model="reason" maxlength="200" rows="2" />
      </label>
      <label v-if="mode === 'CAMBIAR_HORARIO' && error" class="!flex items-center gap-2">
        <input v-model="acknowledge" type="checkbox" /> Acepto la advertencia de continuidad
      </label>
    </form>
    <template #actions
      ><Button
        v-if="!summary"
        type="submit"
        form="affected-form"
        :disabled="busy"
        :variant="mode === 'CANCELAR' ? 'destructive' : 'default'"
        >Confirmar</Button
      ></template
    >
  </TurnosDialog>
</template>
