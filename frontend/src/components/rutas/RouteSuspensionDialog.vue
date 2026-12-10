<script setup lang="ts">
import { ref } from 'vue'
import { Button } from '@/components/ui/button'
import TurnosDialog from '@/components/turnos/TurnosDialog.vue'
import { useTurnosAction } from '@/composables/useTurnosAction'
import {
  getEcuadorTodayIso,
  getEmergencyConfirmationError,
  getEmergencyReasonError,
  getTripReasonError,
} from '@/lib/turnos-validators'
import type { ApiError } from '@/services/api-client'
import type { Route } from '@/services/rutas.service'
import { useRutasStore } from '@/stores/rutas.store'
import '@/assets/css/turnos.css'

const props = defineProps<{ route: Route; general?: boolean }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const store = useRutasStore()
const { busy, error, run } = useTurnosAction()
const reason = ref('')
const estimatedEnd = ref('')
const emergency = ref(false)
const confirmation = ref('')
const validation = ref<string | null>(null)

function submit() {
  validation.value = null
  if (!props.route.is_suspended) {
    validation.value = emergency.value
      ? getEmergencyReasonError(reason.value) || getEmergencyConfirmationError(confirmation.value)
      : getTripReasonError(reason.value)
    if (validation.value) return
  }

  return run(async () => {
    const id = props.route.id
    if (props.route.is_suspended) {
      if (props.general) await store.liftGeneralRouteSuspension(id)
      else await store.liftSpecificRouteSuspension(id)
    } else {
      const payload = {
        reason: reason.value.trim(),
        estimated_end_date: estimatedEnd.value || null,
        emergency: emergency.value,
        confirmation_text: emergency.value ? confirmation.value.trim() : null,
      }
      try {
        if (props.general) await store.suspendGeneralRoute(id, payload)
        else await store.suspendSpecificRoute(id, payload)
      } catch (cause) {
        const apiError = cause as ApiError | null
        if (apiError?.status === 409 && apiError.message.includes('turno en curso'))
          emergency.value = true
        throw cause
      }
    }
    emit('saved')
  })
}
</script>

<template>
  <TurnosDialog
    :title="route.is_suspended ? 'Levantar suspensión' : 'Suspender ruta'"
    :description="route.name"
    :busy="busy"
    :error="validation || error"
    @close="emit('close')"
  >
    <form id="route-suspension-form" class="turnos-fields space-y-4" @submit.prevent="submit">
      <p v-if="route.is_suspended" class="text-sm">
        La ruta volverá a admitir nuevas programaciones. Los turnos afectados podrán resolverse
        desde su listado.
      </p>
      <template v-else>
        <p class="text-sm text-muted-foreground">
          Los turnos futuros programados quedarán pendientes de reprogramación{{
            general ? ' en todas las cooperativas que usan la ruta' : ''
          }}.
        </p>
        <label
          >{{ emergency ? 'Motivo de emergencia' : 'Motivo de la suspensión' }}
          <textarea v-model="reason" maxlength="200" required rows="3" />
        </label>
        <label
          >Fin estimado (opcional)
          <input v-model="estimatedEnd" type="date" :min="getEcuadorTodayIso()"
        /></label>
        <template v-if="emergency">
          <p class="text-sm text-destructive">
            La suspensión de emergencia interrumpirá los turnos en curso.
          </p>
          <label
            >Escriba CONFIRMAR <input v-model="confirmation" type="text" autocomplete="off"
          /></label>
        </template>
      </template>
    </form>
    <template #actions>
      <Button
        type="submit"
        form="route-suspension-form"
        :variant="emergency ? 'destructive' : 'default'"
        :disabled="busy"
      >
        {{
          route.is_suspended
            ? 'Levantar suspensión'
            : emergency
              ? 'Suspender de emergencia'
              : 'Suspender ruta'
        }}
      </Button>
    </template>
  </TurnosDialog>
</template>
