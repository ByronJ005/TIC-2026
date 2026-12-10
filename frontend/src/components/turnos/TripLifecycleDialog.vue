<script setup lang="ts">
import { ref } from 'vue'
import { Button } from '@/components/ui/button'
import TurnosDialog from './TurnosDialog.vue'
import { useTurnosAction } from '@/composables/useTurnosAction'
import { getTripReasonError } from '@/lib/turnos-validators'
import type { TripBatchCancelResponse } from '@/services/turnos.service'
import { useTurnosStore } from '@/stores/turnos.store'

const props = defineProps<{
  ids: number[]
  mode: 'cancelar' | 'interrumpir' | 'desasignar'
  batch?: boolean
}>()
const emit = defineEmits<{ close: []; saved: []; finished: [] }>()
const store = useTurnosStore()
const { busy, error, run } = useTurnosAction()
const reason = ref('')
const validation = ref<string | null>(null)
const summary = ref<TripBatchCancelResponse | null>(null)
const titles = {
  cancelar: props.batch ? 'Cancelar turnos' : 'Cancelar turno',
  interrumpir: 'Interrumpir turno',
  desasignar: 'Desasignar bus',
}

function submit() {
  const id = props.ids[0]
  if (id === undefined) return
  validation.value = props.mode === 'desasignar' ? null : getTripReasonError(reason.value)
  if (validation.value) return
  return run(async () => {
    const payload = { reason: reason.value.trim() }
    if (props.mode === 'interrumpir') await store.markTripInterrupted(id, payload)
    else if (props.mode === 'desasignar') await store.unassignBusFromTrip(id)
    else if (!props.batch) await store.cancelSingleTrip(id, payload)
    else {
      summary.value = await store.cancelMultipleTrips({ ...payload, trip_ids: props.ids })
      emit('saved')
      return
    }
    emit('finished')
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
    <div v-if="summary" role="status" class="space-y-2 text-sm">
      <p>{{ summary.cancelled_count }} cancelados · {{ summary.rejected_count }} rechazados</p>
      <ul class="space-y-1">
        <li
          v-for="item in summary.results.filter((result) => !result.cancelled)"
          :key="item.trip_id"
        >
          Turno {{ item.trip_id }} · {{ item.message }}
        </li>
      </ul>
    </div>
    <form
      v-else
      id="lifecycle-form"
      novalidate
      class="turnos-fields space-y-3"
      @submit.prevent="submit"
    >
      <p class="text-sm text-muted-foreground">
        {{ ids.length === 1 ? `Turno ${ids[0]}` : `${ids.length} turnos seleccionados` }}
      </p>
      <p v-if="mode === 'desasignar'" class="text-sm">
        El turno volverá a quedar pendiente de bus y se retirará su inventario de asientos.
      </p>
      <p v-if="mode === 'interrumpir'" class="text-sm">
        El turno quedará interrumpido y la ubicación del bus pasará a ser desconocida.
      </p>
      <label v-if="mode !== 'desasignar'"
        >Motivo <textarea v-model="reason" maxlength="200" rows="3" />
      </label>
    </form>
    <template #actions
      ><Button
        v-if="!summary"
        type="submit"
        form="lifecycle-form"
        variant="destructive"
        :disabled="busy"
        >{{ titles[mode] }}</Button
      ></template
    >
  </TurnosDialog>
</template>
