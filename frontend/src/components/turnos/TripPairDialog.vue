<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Button } from '@/components/ui/button'
import TurnosDialog from './TurnosDialog.vue'
import { useTurnosAction } from '@/composables/useTurnosAction'
import { useTripPairCandidates } from '@/composables/useTripPairCandidates'
import { formatEcuadorDateTime } from '@/lib/turnos-validators'
import type { TripItem } from '@/services/turnos.service'
import { useTurnosStore } from '@/stores/turnos.store'

const props = defineProps<{ trip: TripItem }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const store = useTurnosStore()
const { busy, error, run } = useTurnosAction()
const { items, load } = useTripPairCandidates()
const returnId = ref<number | ''>('')
const candidates = computed(() =>
  items.value.filter(
    (item) =>
      item.id !== props.trip.id &&
      item.id !== props.trip.paired_trip_id &&
      !item.paired_trip_id &&
      item.origin_id === props.trip.destination_id &&
      item.destination_id === props.trip.origin_id &&
      (!item.bus_id || !props.trip.bus_id || item.bus_id === props.trip.bus_id) &&
      Date.parse(item.departure_at) >= Date.parse(props.trip.estimated_arrival_at),
  ),
)
onMounted(() => {
  if (!props.trip.paired_trip_id) void run(load)
})
function submit() {
  return run(async () => {
    if (props.trip.paired_trip_id) await store.unpairTrips(props.trip.id)
    else if (returnId.value) await store.pairTrips(props.trip.id, returnId.value)
    else return
    emit('saved')
  })
}
</script>
<template>
  <TurnosDialog
    :title="trip.paired_trip_id ? 'Desvincular turno de retorno' : 'Vincular turno de retorno'"
    :busy="busy"
    :error="error"
    @close="emit('close')"
  >
    <form id="pair-form" class="turnos-fields" @submit.prevent="submit">
      <p v-if="trip.paired_trip_id" class="text-sm">
        Se retirará el vínculo entre los turnos {{ trip.id }} y {{ trip.paired_trip_id }}.
      </p>
      <label v-else
        >Turno de retorno
        <select v-model="returnId" required>
          <option value="">
            {{ candidates.length ? 'Seleccione el turno de retorno' : 'Sin retornos disponibles' }}
          </option>
          <option v-for="item in candidates" :key="item.id" :value="item.id">
            {{ item.route_name }} · {{ formatEcuadorDateTime(item.departure_at) }}
          </option>
        </select>
      </label>
    </form>
    <template #actions
      ><Button
        type="submit"
        form="pair-form"
        :disabled="busy || (!returnId && !trip.paired_trip_id)"
        >{{ trip.paired_trip_id ? 'Desvincular' : 'Vincular' }}</Button
      ></template
    >
  </TurnosDialog>
</template>
