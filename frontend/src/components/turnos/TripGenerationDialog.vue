<script setup lang="ts">
import { toRef } from 'vue'
import { Button } from '@/components/ui/button'
import TurnosDialog from './TurnosDialog.vue'
import { useTripGeneration } from '@/composables/useTripGeneration'
import { useTurnosAction } from '@/composables/useTurnosAction'
import { sanitizeNumericDigits } from '@/lib/bus-validators'
import { TOPE_TURNOS_POR_CORRIDA, getEcuadorTodayIso } from '@/lib/turnos-validators'
import type { BusItem } from '@/services/buses.service'
import type { FrequencyItem } from '@/services/turnos.service'
import { useTurnosStore } from '@/stores/turnos.store'

const props = defineProps<{ frequencies: FrequencyItem[]; buses: BusItem[] }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const store = useTurnosStore()
const { busy, error, run } = useTurnosAction()
const {
  daysCount,
  startDate,
  useAllActiveFrequencies,
  selectedFrequencyIds,
  activeFrequencies,
  chainAssignmentMode,
  chainBusId,
  validationError,
  lastSummary,
  estimatedCandidateSlots,
  exceedsBatchCeiling,
  validateAndBuildPayload,
} = useTripGeneration(toRef(props, 'frequencies'))
const omissionLabels: Record<string, string> = {
  HORA_PASADA: 'La hora de salida ya pasó',
  EN_CIERRE_DE_VENTA: 'La venta en línea ya cerró',
  YA_EXISTE: 'Ya existe un turno para esa salida',
  SIN_FECHAS_EFECTIVAS: 'Sin fechas dentro de la vigencia',
}

function onDaysInput(event: Event) {
  const input = event.target as HTMLInputElement
  const digits = sanitizeNumericDigits(input.value, 2)
  input.value = digits
  daysCount.value = digits ? Number(digits) : 0
}

function submit() {
  const payload = validateAndBuildPayload()
  if (!payload) return
  return run(async () => {
    lastSummary.value = await store.runGenerateTrips(payload)
    emit('saved')
  })
}
</script>

<template>
  <TurnosDialog
    title="Generar turnos"
    description="Programa salidas regulares a partir de las frecuencias activas."
    :busy="busy"
    :error="validationError || error"
    @close="emit('close')"
  >
    <form
      v-if="!lastSummary"
      id="generation-form"
      class="turnos-fields grid grid-cols-2 gap-4"
      novalidate
      @submit.prevent="submit"
    >
      <label
        >Fecha de inicio <input v-model="startDate" type="date" :min="getEcuadorTodayIso()"
      /></label>
      <label
        >Días a generar
        <input
          :value="daysCount || ''"
          type="text"
          inputmode="numeric"
          maxlength="2"
          placeholder="1–30"
          @input="onDaysInput"
      /></label>
      <label class="col-span-2 !flex items-center gap-2"
        ><input v-model="useAllActiveFrequencies" type="checkbox" /> Usar todas las frecuencias
        activas</label
      >
      <fieldset
        v-if="!useAllActiveFrequencies"
        class="col-span-2 max-h-36 space-y-2 overflow-auto rounded-lg border border-border p-3"
      >
        <legend class="text-sm font-medium">Frecuencias</legend>
        <label v-for="item in activeFrequencies" :key="item.id" class="!flex items-center gap-2">
          <input v-model="selectedFrequencyIds" :value="item.id" type="checkbox" />
          {{ item.route_name }} · {{ item.service_category }} ·
          {{ item.departure_time || item.start_time }}
        </label>
      </fieldset>
      <label class="col-span-2"
        >Asignar buses al generar
        <select v-model="chainAssignmentMode">
          <option value="">Dejar pendientes de bus</option>
          <option value="DIRECTA">Asignación directa</option>
        </select>
      </label>
      <label v-if="chainAssignmentMode === 'DIRECTA'" class="col-span-2"
        >Bus
        <select v-model="chainBusId">
          <option value="">Seleccione un bus</option>
          <option
            v-for="bus in buses.filter((item) => item.status === 'EN_SERVICIO')"
            :key="bus.id"
            :value="bus.id"
          >
            Bus {{ bus.bus_number }} · {{ bus.plate }}
          </option>
        </select>
      </label>
      <p
        class="col-span-2 text-sm"
        :class="exceedsBatchCeiling ? 'text-destructive' : 'text-muted-foreground'"
      >
        {{ estimatedCandidateSlots }} salidas estimadas. Límite de
        {{ TOPE_TURNOS_POR_CORRIDA.toLocaleString('es-EC') }} por generación.
      </p>
    </form>
    <div v-else role="status" class="space-y-3 text-sm">
      <dl class="grid grid-cols-3 gap-2">
        <div class="rounded-lg bg-muted p-3">
          <dt>Creados</dt>
          <dd class="text-xl font-semibold">{{ lastSummary.created_count }}</dd>
        </div>
        <div class="rounded-lg bg-muted p-3">
          <dt>Omitidos</dt>
          <dd class="text-xl font-semibold">{{ lastSummary.skipped_count }}</dd>
        </div>
        <div class="rounded-lg bg-muted p-3">
          <dt>Rechazados</dt>
          <dd class="text-xl font-semibold">{{ lastSummary.rejected_count }}</dd>
        </div>
      </dl>
      <p v-if="chainAssignmentMode">
        {{ lastSummary.assigned_bus_count }} con bus · {{ lastSummary.unassigned_bus_count }} sin
        bus
      </p>
      <ul v-if="lastSummary.skipped_count" class="list-disc space-y-1 pl-5">
        <li v-for="(count, reason) in lastSummary.skipped_by_reason" :key="reason">
          {{ omissionLabels[reason] ?? reason.replace(/_/g, ' ').toLowerCase() }} · {{ count }}
        </li>
      </ul>
      <ul v-if="lastSummary.rejected_count" class="list-disc space-y-1 pl-5 text-destructive">
        <li v-for="item in lastSummary.rejected_items" :key="item.frequency_id">
          Frecuencia {{ item.frequency_id }} · {{ item.message }}
        </li>
      </ul>
    </div>
    <template #actions
      ><Button v-if="!lastSummary" type="submit" form="generation-form" :disabled="busy"
        >Generar</Button
      ></template
    >
  </TurnosDialog>
</template>
