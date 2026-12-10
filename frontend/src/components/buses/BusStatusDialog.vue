<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Loader2,
  PauseCircle,
  PlayCircle,
  Power,
  X,
} from '@lucide/vue'
import { Button } from '@/components/ui/button'
import {
  ERROR_REACTIVATE_REQUIRES_OPERATIONAL_STATUS,
  type BusStatus,
  type OperationalBusStatus,
} from '@/lib/bus-validators'
import type { BusDeactivationImpactResponse, BusItem } from '@/services/buses.service'
import type { BusEmergencyDeactivationPayload } from '@/services/buses.service'
import { getEmergencyConfirmationError, getEmergencyReasonError } from '@/lib/turnos-validators'
import '@/assets/css/turnos.css'

export type BusStatusDialogMode = 'TOGGLE_OPERATIONAL' | 'DEACTIVATE' | 'REACTIVATE'

const props = defineProps<{
  isOpen: boolean
  mode: BusStatusDialogMode
  bus: BusItem | null
  impact: BusDeactivationImpactResponse | null
  isLoadingImpact?: boolean
  isSubmitting?: boolean
  submitError?: string | null
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'confirm', targetStatus: BusStatus): void
  (e: 'emergency', payload: BusEmergencyDeactivationPayload): void
}>()

const selectedReactivateStatus = ref<OperationalBusStatus | ''>('')
const localValidationError = ref<string | null>(null)
const emergencyOpen = ref(false)
const emergencyReason = ref('')
const confirmation = ref('')

watch(
  () => [props.isOpen, props.mode, props.bus] as const,
  ([open]) => {
    if (open) {
      selectedReactivateStatus.value = ''
      localValidationError.value = null
      emergencyOpen.value = false
      emergencyReason.value = ''
      confirmation.value = ''
    }
  },
  { immediate: true },
)

const nextOperationalStatus = computed<OperationalBusStatus>(() =>
  props.bus?.status === 'EN_SERVICIO' ? 'EN_REPOSO' : 'EN_SERVICIO',
)

const isConfirmDisabled = computed(() => {
  if (props.isSubmitting || props.isLoadingImpact) return true
  if (props.mode === 'DEACTIVATE' && props.impact && !props.impact.can_deactivate) return true
  return false
})

function onConfirm() {
  localValidationError.value = null
  if (!props.bus) return

  if (props.mode === 'TOGGLE_OPERATIONAL') {
    emit('confirm', nextOperationalStatus.value)
    return
  }

  if (props.mode === 'DEACTIVATE') {
    if (props.impact && !props.impact.can_deactivate) return
    emit('confirm', 'INACTIVO')
    return
  }

  if (!selectedReactivateStatus.value) {
    localValidationError.value = ERROR_REACTIVATE_REQUIRES_OPERATIONAL_STATUS
    return
  }
  emit('confirm', selectedReactivateStatus.value)
}

function onEmergency() {
  localValidationError.value = getEmergencyReasonError(emergencyReason.value)
    || getEmergencyConfirmationError(confirmation.value)
  if (!localValidationError.value) {
    emit('emergency', { reason: emergencyReason.value.trim(), confirmation_text: confirmation.value.trim() })
  }
}
</script>

<template>
  <div
    v-if="isOpen && bus"
    class="fixed inset-0 z-50 flex items-center justify-center bg-foreground/40 dark:bg-background/80 backdrop-blur-xs p-4"
    role="dialog"
    aria-modal="true"
    data-test="bus-status-dialog"
  >
    <div
      class="relative w-full max-w-md rounded-2xl border border-border bg-card text-card-foreground shadow-xl overflow-hidden"
      @click.stop
    >
      <div class="flex items-center justify-between border-b border-border px-6 py-4 bg-muted/30">
        <div class="flex items-center gap-3">
          <div
            class="flex h-10 w-10 items-center justify-center rounded-xl"
            :class="
              mode === 'DEACTIVATE'
                ? 'bg-destructive/10 text-destructive'
                : 'bg-primary/10 text-primary'
            "
          >
            <Power v-if="mode === 'DEACTIVATE'" class="w-5 h-5" />
            <CheckCircle2 v-else-if="mode === 'REACTIVATE'" class="w-5 h-5" />
            <PauseCircle v-else-if="nextOperationalStatus === 'EN_REPOSO'" class="w-5 h-5" />
            <PlayCircle v-else class="w-5 h-5" />
          </div>
          <div>
            <h2 class="text-base font-bold text-foreground">
              <template v-if="mode === 'DEACTIVATE'">Desactivar bus #{{ bus.bus_number }}</template>
              <template v-else-if="mode === 'REACTIVATE'">Reactivar bus #{{ bus.bus_number }}</template>
              <template v-else>Cambiar estado operativo</template>
            </h2>
            <p class="text-xs font-mono text-muted-foreground">{{ bus.plate }}</p>
          </div>
        </div>

        <button
          type="button"
          class="rounded-xl p-2 text-muted-foreground hover:bg-muted hover:text-foreground transition-colors cursor-pointer"
          title="Cerrar"
          @click="emit('close')"
        >
          <X class="w-5 h-5" />
        </button>
      </div>

      <div class="p-6 space-y-4">
        <div
          v-if="submitError || localValidationError"
          class="rounded-xl border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive flex items-start gap-2"
          data-test="bus-status-error"
        >
          <AlertCircle class="w-4 h-4 shrink-0 mt-0.5" />
          <span>{{ submitError || localValidationError }}</span>
        </div>

        <!-- Flow 1: Toggle EN_SERVICIO <-> EN_REPOSO -->
        <div v-if="mode === 'TOGGLE_OPERATIONAL'" class="space-y-2 text-sm text-muted-foreground">
          <p v-if="nextOperationalStatus === 'EN_REPOSO'">
            El bus <strong class="text-foreground">#{{ bus.bus_number }}</strong> pasará a estado
            <strong class="text-foreground">En reposo</strong> (retén). Esto únicamente lo excluye de nuevas programaciones regulares sin afectar ni bloquear los turnos que ya tenga asignados.
          </p>
          <p v-else>
            El bus <strong class="text-foreground">#{{ bus.bus_number }}</strong> volverá a estado
            <strong class="text-foreground">En servicio</strong> como parte de la flota titular para nuevas programaciones de turnos.
          </p>
        </div>

        <!-- Flow 2: Deactivate (INACTIVO) with impact report -->
        <div v-else-if="mode === 'DEACTIVATE'" class="space-y-3 text-sm">
          <div v-if="isLoadingImpact" class="flex items-center gap-2 text-muted-foreground py-3">
            <Loader2 class="w-4 h-4 animate-spin text-primary" />
            <span>Consultando turnos y reservas asociados...</span>
          </div>

          <div
            v-else-if="impact?.has_in_progress_trip"
            class="rounded-xl border border-destructive/30 bg-destructive/10 p-3.5 text-xs text-destructive flex items-start gap-2.5"
            data-test="deactivate-blocked-in-progress"
          >
            <AlertTriangle class="w-4 h-4 shrink-0 mt-0.5" />
            <span>
              El bus tiene un <strong>turno en curso</strong>. La baja de emergencia interrumpirá ese turno.
            </span>
          </div>

          <div v-if="impact?.has_in_progress_trip" class="turnos-fields space-y-3">
            <Button v-if="!emergencyOpen" variant="outline" type="button" @click="emergencyOpen = true">Baja de emergencia</Button>
            <template v-else>
              <label>Motivo de emergencia <textarea v-model="emergencyReason" maxlength="200" rows="2" /></label>
              <label>Escriba CONFIRMAR <input v-model="confirmation" type="text" autocomplete="off" /></label>
            </template>
          </div>

          <template v-else-if="!isLoadingImpact">
            <p class="text-muted-foreground">
              ¿Confirma dar de baja lógica al bus <strong class="text-foreground">#{{ bus.bus_number }} ({{ bus.plate }})</strong>? Se conservará toda su información histórica y configuración de asientos.
            </p>

            <div
              v-if="
                impact &&
                (impact.future_trips_count > 0 || impact.affected_reservations_count > 0)
              "
              class="rounded-xl border border-accent bg-accent/15 p-3.5 text-xs text-foreground space-y-1"
              data-test="deactivate-future-impact"
            >
              <div class="flex items-center gap-2 font-semibold">
                <AlertTriangle class="w-4 h-4 text-primary shrink-0" />
                <span>Turnos futuros afectados</span>
              </div>
              <p class="text-muted-foreground">
                Se afectarán <strong class="text-foreground tabular-nums">{{ impact.future_trips_count }}</strong> turnos futuros y
                <strong class="text-foreground tabular-nums">{{ impact.affected_reservations_count }}</strong> reservas vigentes, que deberán aplazarse o cancelarse en «Turnos afectados».
              </p>
            </div>
          </template>
        </div>

        <!-- Flow 3: Reactivate choosing target operational status -->
        <div v-else-if="mode === 'REACTIVATE'" class="space-y-3">
          <p class="text-sm text-muted-foreground">
            Seleccione obligatoriamente el nuevo estado operativo con el que se reactivará el bus
            <strong class="text-foreground">#{{ bus.bus_number }}</strong>:
          </p>

          <div class="grid grid-cols-1 gap-2.5">
            <label
              class="flex items-start gap-3 rounded-xl border p-3.5 cursor-pointer transition-colors"
              :class="
                selectedReactivateStatus === 'EN_SERVICIO'
                  ? 'border-primary bg-primary/10'
                  : 'border-border bg-background hover:bg-muted/40'
              "
              data-test="reactivate-option-servicio"
            >
              <input
                v-model="selectedReactivateStatus"
                type="radio"
                name="reactivate-status"
                value="EN_SERVICIO"
                class="mt-1 accent-primary"
              />
              <div>
                <span class="block text-sm font-semibold text-foreground">En servicio</span>
                <span class="block text-xs text-muted-foreground">
                  Flota titular elegible para la programación regular de turnos.
                </span>
              </div>
            </label>

            <label
              class="flex items-start gap-3 rounded-xl border p-3.5 cursor-pointer transition-colors"
              :class="
                selectedReactivateStatus === 'EN_REPOSO'
                  ? 'border-primary bg-primary/10'
                  : 'border-border bg-background hover:bg-muted/40'
              "
              data-test="reactivate-option-reposo"
            >
              <input
                v-model="selectedReactivateStatus"
                type="radio"
                name="reactivate-status"
                value="EN_REPOSO"
                class="mt-1 accent-primary"
              />
              <div>
                <span class="block text-sm font-semibold text-foreground">En reposo</span>
                <span class="block text-xs text-muted-foreground">
                  Unidad en retén disponible para cubrir contingencias o turnos aplazados.
                </span>
              </div>
            </label>
          </div>
        </div>
      </div>

      <div class="flex items-center justify-end gap-3 border-t border-border px-6 py-4 bg-muted/20">
        <Button
          type="button"
          variant="outline"
          class="rounded-xl cursor-pointer"
          :disabled="isSubmitting"
          @click="emit('close')"
        >
          Cancelar
        </Button>
        <Button
          v-if="emergencyOpen"
          type="button"
          variant="destructive"
          :disabled="isSubmitting"
          @click="onEmergency"
        >Confirmar baja de emergencia</Button>
        <Button
          v-else
          type="button"
          :variant="mode === 'DEACTIVATE' ? 'destructive' : 'default'"
          class="rounded-xl gap-2 cursor-pointer"
          :disabled="isConfirmDisabled"
          data-test="bus-status-confirm"
          @click="onConfirm"
        >
          <Loader2 v-if="isSubmitting" class="w-4 h-4 animate-spin" />
          <span>Confirmar</span>
        </Button>
      </div>
    </div>
  </div>
</template>
