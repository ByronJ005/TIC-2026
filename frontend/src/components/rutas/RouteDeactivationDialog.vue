<script setup lang="ts">
import { ref } from 'vue'
import { Button } from '@/components/ui/button'
import TurnosDialog from '@/components/turnos/TurnosDialog.vue'
import { useTurnosAction } from '@/composables/useTurnosAction'
import { getEmergencyConfirmationError, getEmergencyReasonError } from '@/lib/turnos-validators'
import type { ApiError } from '@/services/api-client'
import { useRutasStore } from '@/stores/rutas.store'
import '@/assets/css/turnos.css'

const props = defineProps<{ id: number; name: string; scope: 'general' | 'specific' | 'adopted' }>()
const emit = defineEmits<{ close: []; saved: [] }>()
const store = useRutasStore()
const { busy, error, run } = useTurnosAction()
const impact = ref<{ active_trips_count: number; active_reservations_count: number }>()
const emergency = ref(false)
const reason = ref('')
const confirmation = ref('')
const validation = ref<string | null>(null)

function submit() {
  validation.value = emergency.value
    ? getEmergencyReasonError(reason.value) || getEmergencyConfirmationError(confirmation.value)
    : null
  if (validation.value) return

  return run(async () => {
    const change = {
      general: store.toggleGeneralRouteEstado,
      specific: store.toggleSpecificRouteEstado,
      adopted: store.toggleAdoptionEstado,
    }[props.scope]
    const credentials = emergency.value
      ? {
          emergency: true as const,
          reason: reason.value.trim(),
          confirmation_text: confirmation.value.trim(),
        }
      : undefined
    try {
      await change(props.id, false, !!impact.value, credentials)
    } catch (cause) {
      const conflict = cause as ApiError | null
      if (conflict?.status === 409) {
        const detail = conflict.detail as { code?: string; report?: typeof impact.value } | null
        if (detail?.code === 'REQUIRES_CONFIRMATION' && detail.report) {
          impact.value = detail.report
          return
        }
        if (conflict.message.includes('turno en curso')) emergency.value = true
      }
      throw cause
    }
    emit('saved')
  })
}
</script>

<template>
  <TurnosDialog
    title="Desactivar ruta"
    :description="name"
    :busy="busy"
    :error="validation || error"
    @close="emit('close')"
  >
    <form id="route-deactivation-form" class="turnos-fields space-y-4" @submit.prevent="submit">
      <p class="text-sm">
        Se cancelarán los turnos futuros y se desactivarán las frecuencias activas{{
          scope === 'general' ? ' de las cooperativas que adoptaron la ruta' : ''
        }}.
      </p>
      <p v-if="impact" role="status" class="rounded-lg bg-muted p-3 text-sm">
        {{ impact.active_trips_count }} turnos futuros ·
        {{ impact.active_reservations_count }} reservas activas
      </p>
      <template v-if="emergency">
        <label>Motivo de emergencia <textarea v-model="reason" maxlength="200" rows="3" /></label>
        <label
          >Escriba CONFIRMAR <input v-model="confirmation" type="text" autocomplete="off"
        /></label>
      </template>
    </form>
    <template #actions>
      <Button form="route-deactivation-form" type="submit" variant="destructive" :disabled="busy">
        {{ emergency ? 'Desactivar de emergencia' : 'Confirmar desactivación' }}
      </Button>
    </template>
  </TurnosDialog>
</template>
