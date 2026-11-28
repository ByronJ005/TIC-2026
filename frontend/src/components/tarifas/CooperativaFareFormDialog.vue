<script setup lang="ts">
import { watch } from 'vue'
import { AlertCircle, CircleDollarSign, Loader2, X } from '@lucide/vue'
import { Button } from '@/components/ui/button'
import { useCooperativaFares } from '@/composables/useCooperativaFares'
import type { CooperativaFare, CooperativaFarePayload } from '@/services/tarifas.service'

const props = defineProps<{
  isOpen: boolean
  fare: CooperativaFare | null
  isSubmitting?: boolean
  submitError?: string | null
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'submit', payload: CooperativaFarePayload): void
}>()

const {
  name,
  adjustmentType,
  percentage,
  requiresVerification,
  conditions,
  errors,
  signedPreviewLabel,
  resetForm,
  handlePercentageInput,
  validateField,
  validateAll,
  buildPayload,
} = useCooperativaFares()

watch(
  () => [props.isOpen, props.fare] as const,
  ([open, existing]) => {
    if (open) {
      resetForm(existing)
    }
  },
  { immediate: true },
)

function onPercentageInput(e: Event) {
  const target = e.target as HTMLInputElement
  handlePercentageInput(target.value)
  target.value = percentage.value
}

function onSubmit() {
  if (!validateAll()) return
  emit('submit', buildPayload())
}
</script>

<template>
  <div
    v-if="isOpen"
    class="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4 overflow-y-auto"
    data-test="coop-fare-form-dialog"
  >
    <div
      class="relative w-full max-w-lg rounded-2xl border border-border bg-card shadow-2xl my-8 overflow-hidden"
      @click.stop
    >
      <div class="flex items-center justify-between border-b border-border px-6 py-4 bg-muted/20">
        <div class="flex items-center gap-3">
          <div class="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <CircleDollarSign class="w-5 h-5" />
          </div>
          <div>
            <h2 class="text-base font-bold text-foreground">
              {{ fare ? 'Editar tarifa específica' : 'Nueva tarifa específica' }}
            </h2>
            <p class="text-xs text-muted-foreground">
              Configure descuentos por convenio/perfil o recargos por servicio especial.
            </p>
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

      <form class="p-6 space-y-4" @submit.prevent="onSubmit">
        <div
          v-if="submitError"
          class="rounded-xl border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive flex items-start gap-2"
          data-test="fare-submit-error"
        >
          <AlertCircle class="w-4 h-4 shrink-0 mt-0.5" />
          <span>{{ submitError }}</span>
        </div>

        <div class="space-y-1.5">
          <label for="fare-name-input" class="block text-sm font-medium text-foreground">
            Nombre de la tarifa <span class="text-destructive">*</span>
          </label>
          <input
            id="fare-name-input"
            v-model="name"
            type="text"
            maxlength="80"
            placeholder="Ej. Convenio Universitario o Servicio VIP"
            class="w-full rounded-xl border border-input bg-background px-3.5 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
            data-test="fare-name-input"
            @blur="validateField('name')"
          />
          <p v-if="errors.name" class="text-xs font-medium text-destructive" data-test="fare-name-error">
            {{ errors.name }}
          </p>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div class="space-y-1.5">
            <label for="fare-type-select" class="block text-sm font-medium text-foreground">
              Tipo de ajuste <span class="text-destructive">*</span>
            </label>
            <select
              id="fare-type-select"
              v-model="adjustmentType"
              class="w-full rounded-xl border border-input bg-background px-3.5 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
              data-test="fare-type-select"
            >
              <option value="DESCUENTO">Descuento (-)</option>
              <option value="RECARGO">Recargo (+)</option>
            </select>
          </div>

          <div class="space-y-1.5">
            <label for="fare-percentage-input" class="block text-sm font-medium text-foreground">
              Porcentaje (%) <span class="text-destructive">*</span>
            </label>
            <div class="flex items-center gap-2">
              <input
                id="fare-percentage-input"
                :value="percentage"
                type="text"
                inputmode="decimal"
                :placeholder="adjustmentType === 'DESCUENTO' ? '1 a 100' : '1 a 200'"
                class="w-full rounded-xl border border-input bg-background px-3.5 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                data-test="fare-percentage-input"
                @input="onPercentageInput"
                @blur="validateField('percentage')"
              />
              <span
                class="inline-flex items-center justify-center rounded-xl border border-border bg-secondary px-3 py-2 text-xs font-bold text-secondary-foreground min-w-16"
                data-test="fare-signed-preview"
              >
                {{ signedPreviewLabel }}
              </span>
            </div>
            <p
              v-if="errors.percentage"
              class="text-xs font-medium text-destructive"
              data-test="fare-percentage-error"
            >
              {{ errors.percentage }}
            </p>
          </div>
        </div>

        <label
          for="fare-verification-checkbox"
          class="flex items-center gap-3 rounded-xl border border-border bg-muted/20 p-3.5 cursor-pointer"
        >
          <input
            id="fare-verification-checkbox"
            v-model="requiresVerification"
            type="checkbox"
            class="h-4 w-4 rounded border-input text-primary focus:ring-ring"
            data-test="fare-verification-checkbox"
          />
          <div>
            <div class="text-sm font-medium text-foreground">Requiere verificación</div>
            <div class="text-xs text-muted-foreground">
              El pasajero deberá presentar respaldo o carné vigente en ventanilla o módulos futuros.
            </div>
          </div>
        </label>

        <div class="space-y-1.5">
          <label for="fare-conditions-input" class="block text-sm font-medium text-foreground">
            Condiciones de aplicación (opcional)
          </label>
          <textarea
            id="fare-conditions-input"
            v-model="conditions"
            rows="2"
            maxlength="200"
            placeholder="Ej. Presentar carné estudiantil vigente"
            class="w-full rounded-xl border border-input bg-background px-3.5 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring resize-none"
            data-test="fare-conditions-input"
            @blur="validateField('conditions')"
          />
          <p v-if="errors.conditions" class="text-xs font-medium text-destructive">
            {{ errors.conditions }}
          </p>
        </div>

        <div class="flex items-center justify-end gap-2 pt-2">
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
            type="submit"
            class="rounded-xl gap-2 cursor-pointer"
            :disabled="isSubmitting"
            data-test="btn-save-fare"
          >
            <Loader2 v-if="isSubmitting" class="w-4 h-4 animate-spin" />
            <span>Guardar</span>
          </Button>
        </div>
      </form>
    </div>
  </div>
</template>
