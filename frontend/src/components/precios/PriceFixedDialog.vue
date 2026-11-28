<script setup lang="ts">
import { watch } from 'vue'
import { AlertCircle, Coins, Info, Loader2, X } from '@lucide/vue'
import { Button } from '@/components/ui/button'
import { usePriceForm } from '@/composables/usePriceForm'
import { formatUsdPrice } from '@/lib/pricing-validators'
import type { PriceFixedPayload, RoutePriceItem } from '@/services/precios.service'

const props = defineProps<{
  isOpen: boolean
  route: RoutePriceItem | null
  isSubmitting?: boolean
  submitError?: string | null
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'submit', payload: PriceFixedPayload): void
}>()

const { price, reason, errors, resetForm, handlePriceInput, validateField, validateAll, buildPayload } =
  usePriceForm()

watch(
  () => [props.isOpen, props.route] as const,
  ([open, routeItem]) => {
    if (open) {
      resetForm(routeItem)
    }
  },
  { immediate: true },
)

function onInputPrice(e: Event) {
  const target = e.target as HTMLInputElement
  handlePriceInput(target.value)
  target.value = price.value
}

function onSubmit() {
  if (!validateAll()) return
  emit('submit', buildPayload())
}
</script>

<template>
  <div
    v-if="isOpen && route"
    class="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4 overflow-y-auto"
    data-test="price-fixed-dialog"
  >
    <div
      class="relative w-full max-w-md rounded-2xl border border-border bg-card shadow-2xl overflow-hidden"
      @click.stop
    >
      <div class="flex items-center justify-between border-b border-border px-6 py-4 bg-muted/20">
        <div class="flex items-center gap-3">
          <div class="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <Coins class="w-5 h-5" />
          </div>
          <div>
            <h2 class="text-base font-bold text-foreground">
              {{ route.current_price !== null ? 'Editar precio fijo' : 'Asignar precio inicial' }}
            </h2>
            <p class="text-xs text-muted-foreground">{{ route.name }}</p>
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
          v-if="!route.is_active"
          class="rounded-xl border border-border bg-muted/40 p-3 text-xs text-muted-foreground flex items-start gap-2"
          data-test="inactive-route-price-note"
        >
          <Info class="w-4 h-4 text-primary shrink-0 mt-0.5" />
          <span>
            Esta ruta se encuentra inactiva. Actualizar su precio fijo conservará el estado inactivo sin reactivarla.
          </span>
        </div>

        <div
          v-if="submitError"
          class="rounded-xl border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive flex items-start gap-2"
          data-test="price-submit-error"
        >
          <AlertCircle class="w-4 h-4 shrink-0 mt-0.5" />
          <span>{{ submitError }}</span>
        </div>

        <div class="flex items-center justify-between rounded-xl bg-muted/30 px-4 py-2.5 text-xs">
          <span class="text-muted-foreground">Precio actual:</span>
          <span class="font-semibold text-foreground">{{ formatUsdPrice(route.current_price) }}</span>
        </div>

        <div class="space-y-1.5">
          <label for="fixed-price-input" class="block text-sm font-medium text-foreground">
            Precio fijo (USD) <span class="text-destructive">*</span>
          </label>
          <input
            id="fixed-price-input"
            :value="price"
            type="text"
            inputmode="decimal"
            placeholder="Ej. 1.90"
            class="w-full rounded-xl border border-input bg-background px-3.5 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
            data-test="fixed-price-input"
            @input="onInputPrice"
            @blur="validateField('price')"
          />
          <p class="text-xs text-muted-foreground">
            Entre $0.35 y $99.95, en múltiplos exactos de $0.05.
          </p>
          <p v-if="errors.price" class="text-xs font-medium text-destructive" data-test="fixed-price-error">
            {{ errors.price }}
          </p>
        </div>

        <div class="space-y-1.5">
          <label for="fixed-price-reason" class="block text-sm font-medium text-foreground">
            Motivo u observación (opcional)
          </label>
          <textarea
            id="fixed-price-reason"
            v-model="reason"
            rows="2"
            maxlength="150"
            placeholder="Ej. Fijación tarifaria inicial"
            class="w-full rounded-xl border border-input bg-background px-3.5 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring resize-none"
            data-test="fixed-price-reason"
            @blur="validateField('reason')"
          />
          <p v-if="errors.reason" class="text-xs font-medium text-destructive">
            {{ errors.reason }}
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
            data-test="btn-save-fixed-price"
          >
            <Loader2 v-if="isSubmitting" class="w-4 h-4 animate-spin" />
            <span>Guardar</span>
          </Button>
        </div>
      </form>
    </div>
  </div>
</template>
