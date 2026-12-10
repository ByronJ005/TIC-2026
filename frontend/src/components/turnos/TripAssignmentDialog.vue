<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { Button } from '@/components/ui/button'
import TurnosDialog from './TurnosDialog.vue'
import { useTripAssignment } from '@/composables/useTripAssignment'
import { useTurnosAction } from '@/composables/useTurnosAction'
import type { BusItem } from '@/services/buses.service'
import type { TripBatchAssignmentResponse, TripItem } from '@/services/turnos.service'
import { useTurnosStore } from '@/stores/turnos.store'

const props = defineProps<{
  mode: 'manual' | 'replace' | 'affected' | 'direct'
  trips: TripItem[]
  buses?: BusItem[]
}>()
const emit = defineEmits<{ close: []; saved: []; finished: [] }>()
const titles = {
  manual: 'Asignar bus',
  replace: 'Reemplazar bus',
  affected: 'Reemplazar bus',
  direct: 'Asignación directa en lote',
}
const store = useTurnosStore()
const { eligibleBuses, suggestCancel, eligibleError, isLoadingEligible, loadEligibleBuses } =
  useTripAssignment()
const { busy, error, run } = useTurnosAction()
const busId = ref<number | ''>('')
const acknowledge = ref(false)
const summary = ref<TripBatchAssignmentResponse | null>(null)
const isReplacement = computed(() => props.mode === 'replace' || props.mode === 'affected')
const isSingle = computed(() => props.mode === 'manual' || isReplacement.value)
const candidates = computed(() =>
  isSingle.value
    ? eligibleBuses.value.map((bus) => ({
        id: bus.bus_id,
        number: bus.bus_number,
        plate: bus.plate,
        seats: bus.seat_count,
      }))
    : (props.buses ?? [])
        .filter((bus) => {
          const allExtra =
            props.trips.length > 0 && props.trips.every((trip) => trip.trip_type === 'EXTRA')
          if (allExtra) return bus.status === 'EN_REPOSO'
          return bus.status === 'EN_SERVICIO'
        })
        .map((bus) => ({
          id: bus.id,
          number: bus.bus_number,
          plate: bus.plate,
          seats: bus.seat_count,
        })),
)
const warnings = computed(
  () => eligibleBuses.value.find((bus) => bus.bus_id === busId.value)?.continuity_warnings ?? [],
)

watch(busId, () => {
  acknowledge.value = false
})
onMounted(() => {
  const trip = props.trips[0]
  if (isSingle.value && trip) void loadEligibleBuses(trip.id, isReplacement.value)
})

function submit() {
  const trip = props.trips[0]
  if (!trip || !busId.value || (warnings.value.length && !acknowledge.value)) return
  return run(async () => {
    const payload = {
      bus_id: Number(busId.value),
      acknowledge_continuity_warning: acknowledge.value,
    }
    const trip_ids = props.trips.map(({ id }) => id)
    if (props.mode === 'direct')
      summary.value = await store.assignBusDirectBatch({ ...payload, trip_ids })
    else if (props.mode === 'replace') await store.replaceBusOnTrip(trip.id, payload)
    else if (props.mode === 'affected')
      await store.resolveSingleAffectedTrip(trip.id, { ...payload, action: 'REEMPLAZAR_BUS' })
    else await store.assignBusToTrip(trip.id, payload)
    if (summary.value) emit('saved')
    else emit('finished')
  })
}
</script>

<template>
  <TurnosDialog
    :title="titles[mode]"
    :busy="busy"
    :error="eligibleError || error"
    @close="emit('close')"
  >
    <div v-if="summary" role="status" class="space-y-3 text-sm">
      <p class="font-medium">
        {{ summary.assigned_count }} asignados · {{ summary.unassigned_count }} sin asignar
      </p>
      <ul class="max-h-64 divide-y divide-border overflow-auto">
        <li v-for="result in summary.results" :key="result.trip_id" class="py-2">
          Turno {{ result.trip_id }} ·
          {{ result.assigned ? `Bus ${result.bus_number} · ${result.bus_plate}` : result.message }}
          <p
            v-for="warning in result.continuity_warnings"
            :key="warning"
            class="text-muted-foreground"
          >
            {{ warning }}
          </p>
        </li>
      </ul>
    </div>
    <form v-else id="assignment-form" class="turnos-fields space-y-4" @submit.prevent="submit">
      <p class="text-sm text-muted-foreground">
        {{
          trips.length === 1
            ? `Turno ${trips[0]?.id} · ${trips[0]?.route_name}`
            : `${trips.length} turnos seleccionados`
        }}
      </p>
      <p v-if="isLoadingEligible" role="status" class="text-sm">Consultando buses elegibles…</p>
      <p v-else-if="!candidates.length" class="text-sm text-muted-foreground">
        {{
          suggestCancel
            ? 'No hay buses de reemplazo elegibles. Puede cancelar el turno si no es posible atenderlo.'
            : 'No hay buses elegibles.'
        }}
      </p>
      <label v-else
        >Bus
        <select v-model="busId" required>
          <option value="">Seleccione un bus</option>
          <option v-for="bus in candidates" :key="bus.id" :value="bus.id">
            Bus {{ bus.number }} · {{ bus.plate }} · {{ bus.seats }} asientos
          </option>
        </select>
      </label>
      <div
        v-if="warnings.length"
        class="space-y-2 rounded-lg bg-accent p-3 text-sm text-accent-foreground"
      >
        <p class="font-semibold">Advertencia de continuidad</p>
        <p v-for="warning in warnings" :key="warning">{{ warning }}</p>
      </div>
      <label v-if="warnings.length || mode === 'direct'" class="!flex items-center gap-2">
        <input v-model="acknowledge" type="checkbox" />
        {{
          mode === 'direct'
            ? 'Permitir asignaciones con advertencia de continuidad'
            : 'Aceptar advertencia y continuar'
        }}
      </label>
    </form>
    <template #actions>
      <Button
        v-if="!summary"
        type="submit"
        form="assignment-form"
        :disabled="busy || isLoadingEligible || !busId || (!!warnings.length && !acknowledge)"
      >
        {{ isReplacement ? 'Reemplazar' : 'Asignar' }}
      </Button>
    </template>
  </TurnosDialog>
</template>
