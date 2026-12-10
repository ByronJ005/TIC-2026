<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { Button } from '@/components/ui/button'
import TurnosDialog from './TurnosDialog.vue'
import { useTurnosAction } from '@/composables/useTurnosAction'
import {
  formatEcuadorDateTime,
  getTripReasonError,
  SERVICE_CATEGORY_LABELS,
  toEcuadorDateTimeLocalInput,
} from '@/lib/turnos-validators'
import type { Route } from '@/services/rutas.service'
import type { BusItem } from '@/services/buses.service'
import type { CooperativaFare } from '@/services/tarifas.service'
import type { TripItem } from '@/services/turnos.service'
import { useBusesStore } from '@/stores/buses.store'
import { useTurnosStore } from '@/stores/turnos.store'

const props = defineProps<{
  mode: 'extra' | 'editar'
  trip?: TripItem
  routes: Route[]
  fares: CooperativaFare[]
  buses?: BusItem[]
}>()
const emit = defineEmits<{ close: []; saved: [] }>()
const store = useTurnosStore()
const busesStore = useBusesStore()
const { busy, error, run } = useTurnosAction()
const routeId = ref<number | ''>('')
const departure = ref(
  props.mode === 'editar' ? toEcuadorDateTimeLocalInput(props.trip?.departure_at) : '',
)
const category = ref(props.trip?.service_category ?? 'NORMAL')
const fareId = ref<number | ''>(
  props.mode === 'editar' ? (props.trip?.surcharge_fare_id ?? '') : '',
)
watch(category, (next) => {
  if (next === 'NORMAL') {
    fareId.value = ''
  }
})
const reason = ref('')
const busId = ref<number | ''>('')
const acknowledge = ref(false)
const validation = ref<string | null>(null)
const titles = {
  extra: 'Crear turno extra',
  editar: 'Editar o reprogramar turno',
}
const departureChanged = computed(
  () => departure.value !== toEcuadorDateTimeLocalInput(props.trip?.departure_at),
)
const selectableBuses = computed(() => {
  const source = busesStore.buses.length ? busesStore.buses : (props.buses ?? [])
  return source.filter((bus) => bus.status === 'EN_REPOSO')
})

onMounted(() => {
  if (props.mode === 'extra') {
    void busesStore.fetchBuses()
  }
})

function submit() {
  validation.value = getTripReasonError(
    reason.value,
    props.mode !== 'editar' || (departureChanged.value && !!props.trip?.active_reservations_count),
  )
  if (!departure.value) validation.value = 'Ingrese la fecha y hora de salida'
  else if (props.mode === 'extra' && !routeId.value) validation.value = 'Seleccione una ruta'
  else if (category.value === 'VIP' && !fareId.value)
    validation.value = 'La categoría VIP requiere seleccionar una tarifa de recargo activa'
  if (validation.value) return

  const effectiveFareId = category.value === 'VIP' && fareId.value ? Number(fareId.value) : null
  const common = {
    service_category: category.value,
    surcharge_fare_id: effectiveFareId,
    acknowledge_continuity_warning: acknowledge.value,
  }
  const text = reason.value.trim()
  return run(async () => {
    if (props.mode === 'extra') {
      await store.addExtraTrip({
        ...common,
        route_id: Number(routeId.value),
        departure_at: departure.value,
        reason: text,
        bus_id: busId.value || null,
      })
    } else if (props.trip && props.mode === 'editar') {
      await store.editTrip(props.trip.id, {
        ...common,
        departure_at: departureChanged.value ? departure.value : undefined,
        clear_surcharge_fare: !effectiveFareId,
        reason: text || undefined,
      })
    }
    emit('saved')
  })
}
</script>

<template>
  <TurnosDialog
    :title="titles[mode]"
    :description="
      trip ? `${trip.route_name} · ${formatEcuadorDateTime(trip.departure_at)}` : undefined
    "
    :busy="busy"
    :error="validation || error"
    @close="emit('close')"
  >
    <form id="schedule-form" class="turnos-fields space-y-4" novalidate @submit.prevent="submit">
      <label v-if="mode === 'extra'"
        >Ruta
        <select v-model="routeId">
          <option value="">Seleccione una ruta</option>
          <option v-for="route in routes" :key="route.id" :value="route.id">
            {{ route.name }}
          </option>
        </select>
      </label>
      <label
        >Fecha y hora de salida (Ecuador)
        <input v-model="departure" type="datetime-local" />
      </label>
      <label
        >Categoría
        <select
          v-model="category"
          :disabled="mode === 'editar' && !!trip?.active_reservations_count"
        >
          <option v-for="(label, value) in SERVICE_CATEGORY_LABELS" :key="value" :value="value">
            {{ label }}
          </option>
        </select>
      </label>
      <label v-if="category === 'VIP'"
        >Recargo
        <select
          v-model="fareId"
          required
          :disabled="mode === 'editar' && !!trip?.active_reservations_count"
        >
          <option value="">Seleccione un recargo</option>
          <option
            v-if="
              mode === 'editar' &&
              trip?.surcharge_fare_id &&
              !fares.some((fare) => fare.id === trip?.surcharge_fare_id)
            "
            :value="trip.surcharge_fare_id"
          >
            {{ trip.surcharge_fare_name }}
          </option>
          <option v-for="fare in fares" :key="fare.id" :value="fare.id">{{ fare.name }}</option>
        </select>
      </label>
      <label v-if="mode !== 'editar'"
        >Bus (opcional)
        <select v-model="busId">
          <option value="">Asignar más adelante</option>
          <option v-for="bus in selectableBuses" :key="bus.id" :value="bus.id">
            Bus {{ bus.bus_number }} · {{ bus.plate }}
          </option>
        </select>
      </label>
      <label
        >Motivo
        <span
          v-if="mode === 'editar' && !trip?.active_reservations_count"
          class="text-xs text-muted-foreground"
          >Opcional</span
        >
        <textarea v-model="reason" maxlength="200" rows="2" />
      </label>
      <label
        v-if="error && (busId || (mode === 'editar' && trip?.bus_id && departureChanged))"
        class="!flex items-center gap-2"
      >
        <input v-model="acknowledge" type="checkbox" /> Acepto la advertencia de continuidad
      </label>
    </form>
    <template #actions
      ><Button type="submit" form="schedule-form" :disabled="busy">Guardar turno</Button></template
    >
  </TurnosDialog>
</template>
