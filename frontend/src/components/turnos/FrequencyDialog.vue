<script setup lang="ts">
import { computed, watch } from 'vue'
import { Button } from '@/components/ui/button'
import TurnosDialog from './TurnosDialog.vue'
import { useFrequencyForm } from '@/composables/useFrequencies'
import { useTurnosAction } from '@/composables/useTurnosAction'
import { sanitizeNumericDigits } from '@/lib/bus-validators'
import {
  FREQUENCY_MODE_LABELS,
  SERVICE_CATEGORY_LABELS,
  WEEKDAY_OPTIONS,
} from '@/lib/turnos-validators'
import type { Route } from '@/services/rutas.service'
import type { CooperativaFare } from '@/services/tarifas.service'
import type { FrequencyItem } from '@/services/turnos.service'
import { useTurnosStore } from '@/stores/turnos.store'

const props = defineProps<{
  frequency: FrequencyItem | null
  routes: Route[]
  fares: CooperativaFare[]
}>()
const emit = defineEmits<{ close: []; saved: [] }>()
const store = useTurnosStore()
const { busy, error, run } = useTurnosAction()
const {
  routeId,
  mode,
  departureTime,
  startTime,
  endTime,
  intervalMinutes,
  weekdays,
  validFrom,
  validUntil,
  serviceCategory,
  surchargeFareId,
  validationError,
  estimatedDailyDepartures,
  populateFromFrequency,
  toggleWeekday,
  validateAndBuildPayload,
} = useFrequencyForm()

populateFromFrequency(props.frequency)

watch(serviceCategory, (next) => {
  if (next === 'NORMAL') {
    surchargeFareId.value = ''
  }
})

function onIntervalInput(event: Event) {
  const input = event.target as HTMLInputElement
  const digits = sanitizeNumericDigits(input.value, 3)
  input.value = digits
  intervalMinutes.value = digits ? Number(digits) : null
}

const currentRouteMissing = computed(
  () => props.frequency && !props.routes.some((route) => route.id === props.frequency?.route_id),
)
const currentFareMissing = computed(
  () =>
    props.frequency?.surcharge_fare_id != null &&
    !props.fares.some((fare) => fare.id === props.frequency?.surcharge_fare_id),
)

function submit() {
  const payload = validateAndBuildPayload(!props.frequency)
  if (!payload) return
  return run(async () => {
    if (props.frequency) await store.editFrequency(props.frequency.id, payload)
    else await store.addFrequency(payload)
    emit('saved')
  })
}
</script>

<template>
  <TurnosDialog
    :title="frequency ? 'Editar frecuencia' : 'Nueva frecuencia'"
    :busy="busy"
    :error="validationError || error"
    @close="emit('close')"
  >
    <form
      id="frequency-form"
      novalidate
      class="turnos-fields grid grid-cols-1 gap-4 sm:grid-cols-2"
      @submit.prevent="submit"
    >
      <label class="sm:col-span-2"
        >Ruta
        <select v-model="routeId" :disabled="frequency?.route_locked">
          <option value="">Seleccione una ruta</option>
          <option v-if="currentRouteMissing && frequency" :value="frequency.route_id">
            {{ frequency.route_name }}
          </option>
          <option v-for="route in routes" :key="route.id" :value="route.id">
            {{ route.name }}
          </option>
        </select>
        <span class="mt-1 block text-xs font-normal text-muted-foreground">
          Solo se cargan las rutas adoptadas y específicas activas con precio configurado.
        </span>
      </label>
      <label
        >Modo
        <select v-model="mode">
          <option v-for="(label, value) in FREQUENCY_MODE_LABELS" :key="value" :value="value">
            {{ label }}
          </option>
        </select>
      </label>
      <label
        >Categoría
        <select v-model="serviceCategory">
          <option v-for="(label, value) in SERVICE_CATEGORY_LABELS" :key="value" :value="value">
            {{ label }}
          </option>
        </select>
      </label>
      <label v-if="mode === 'HORA_FIJA'"
        >Hora de salida <input v-model="departureTime" type="time"
      /></label>
      <template v-else>
        <label>Primera salida <input v-model="startTime" type="time" /></label>
        <label>Fin del intervalo <input v-model="endTime" type="time" /></label>
        <label
          >Intervalo en minutos
          <input
            :value="intervalMinutes ?? ''"
            type="text"
            inputmode="numeric"
            maxlength="3"
            placeholder="10–120"
            @input="onIntervalInput"
        /></label>
        <p class="self-end pb-2 text-sm text-muted-foreground">
          {{ estimatedDailyDepartures }} salidas por día de operación
        </p>
      </template>
      <fieldset class="sm:col-span-2">
        <legend class="mb-2 text-sm font-medium">Días de operación</legend>
        <div class="flex flex-wrap gap-1.5">
          <Button
            v-for="day in WEEKDAY_OPTIONS"
            :key="day.value"
            type="button"
            size="sm"
            :aria-label="day.fullLabel"
            :aria-pressed="weekdays.includes(day.value)"
            :variant="weekdays.includes(day.value) ? 'default' : 'outline'"
            @click="toggleWeekday(day.value)"
          >
            {{ day.shortLabel }}
          </Button>
        </div>
      </fieldset>
      <label>Vigente desde <input v-model="validFrom" type="date" /></label>
      <label>Vigente hasta <input v-model="validUntil" type="date" /></label>
      <label v-if="serviceCategory === 'VIP'" class="sm:col-span-2"
        >Recargo
        <select v-model="surchargeFareId" required>
          <option value="">Seleccione un recargo</option>
          <option v-if="currentFareMissing && frequency" :value="frequency.surcharge_fare_id">
            {{ frequency.surcharge_fare_name }}
          </option>
          <option v-for="fare in fares" :key="fare.id" :value="fare.id">{{ fare.name }}</option>
        </select>
      </label>
    </form>
    <template #actions
      ><Button type="submit" form="frequency-form" :disabled="busy"
        >Guardar frecuencia</Button
      ></template
    >
  </TurnosDialog>
</template>
