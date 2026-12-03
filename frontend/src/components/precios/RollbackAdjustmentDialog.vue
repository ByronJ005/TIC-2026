<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { AlertCircle, AlertTriangle, Info, Loader2, RotateCcw, X } from '@lucide/vue'
import { Button } from '@/components/ui/button'
import { formatUsdPrice, getPriceReasonError } from '@/lib/pricing-validators'
import type { ApiError } from '@/services/api-client'
import type { RollbackPreviewResponse } from '@/services/precios.service'
import { usePreciosStore } from '@/stores/precios.store'

const props = defineProps<{
  isOpen: boolean
  scope: 'GENERAL' | 'COOPERATIVA'
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'reverted'): void
}>()

const store = usePreciosStore()

const preview = ref<RollbackPreviewResponse | null>(null)
const reason = ref('')
const reasonError = ref<string | null>(null)
const submitError = ref<string | null>(null)
const isPreviewLoading = ref(false)
const isConfirming = ref(false)
const isConfirmPromptOpen = ref(false)

const canConfirm = computed(
  () =>
    Boolean(preview.value?.can_confirm) &&
    !isPreviewLoading.value &&
    !isConfirming.value,
)

const formattedOriginalPercentage = computed(() => {
  if (!preview.value) return ''
  const num = Number(preview.value.original_percentage)
  const sign = num > 0 ? '+' : ''
  return `${sign}${num}%`
})

const totalOmittedCount = computed(() => {
  if (!preview.value) return 0
  return preview.value.omitted_modified_count + preview.value.omitted_inactive_count
})

watch(
  () => props.isOpen,
  async (open) => {
    isConfirmPromptOpen.value = false
    reason.value = ''
    reasonError.value = null
    submitError.value = null
    preview.value = null
    if (open) {
      await loadPreview()
    }
  },
  { immediate: true },
)

async function loadPreview() {
  isPreviewLoading.value = true
  submitError.value = null
  try {
    preview.value = await store.requestRollbackPreview(props.scope)
  } catch (err: unknown) {
    preview.value = null
    const apiErr = err as ApiError | undefined
    submitError.value =
      apiErr?.message || 'No se pudo generar la vista previa de reversión del ajuste masivo'
  } finally {
    isPreviewLoading.value = false
  }
}

function requestConfirmPrompt() {
  reasonError.value = getPriceReasonError(reason.value)
  if (reasonError.value || !canConfirm.value) return
  isConfirmPromptOpen.value = true
}

async function executeConfirmedRollback() {
  if (!preview.value || !preview.value.can_confirm) return
  reasonError.value = getPriceReasonError(reason.value)
  if (reasonError.value) return

  isConfirming.value = true
  submitError.value = null
  try {
    await store.applyRollbackConfirm(props.scope, {
      target_operation_id: preview.value.target_operation_id,
      revert_operation_id: preview.value.revert_operation_id,
      version: preview.value.version,
      reason: reason.value.trim() || null,
    })
    isConfirmPromptOpen.value = false
    emit('reverted')
    emit('close')
  } catch (err: unknown) {
    isConfirmPromptOpen.value = false
    const apiErr = err as ApiError | undefined
    submitError.value =
      apiErr?.message || 'No se pudo completar la reversión del ajuste porcentual masivo'
    if (apiErr?.status === 409) {
      await loadPreview()
    }
  } finally {
    isConfirming.value = false
  }
}
</script>

<template>
  <div
    v-if="isOpen"
    class="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4 overflow-y-auto"
    data-test="rollback-adjustment-dialog"
  >
    <div
      class="relative w-full max-w-3xl rounded-2xl border border-border bg-card shadow-2xl my-8 overflow-hidden"
      @click.stop
    >
      <div class="flex items-center justify-between border-b border-border px-6 py-4 bg-muted/20">
        <div class="flex items-center gap-3">
          <div class="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <RotateCcw class="w-5 h-5" />
          </div>
          <div>
            <h2 class="text-base font-bold text-foreground">Cancelar último ajuste masivo</h2>
            <p class="text-xs text-muted-foreground">
              Restaura el precio anterior en las rutas elegibles y omite aquellas modificadas posteriormente.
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

      <div class="p-6 space-y-5">
        <div
          v-if="submitError"
          class="rounded-xl border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive flex items-start gap-2"
          data-test="rollback-submit-error"
        >
          <AlertCircle class="w-4 h-4 shrink-0 mt-0.5" />
          <span>{{ submitError }}</span>
        </div>

        <div
          v-if="isPreviewLoading"
          class="py-10 flex items-center justify-center gap-2 text-sm text-muted-foreground"
        >
          <Loader2 class="w-5 h-5 animate-spin text-primary" />
          <span>Evaluando rutas del último ajuste masivo...</span>
        </div>

        <div v-else-if="preview" class="space-y-4" data-test="rollback-preview-section">
          <div class="rounded-xl border border-border bg-muted/30 p-3.5 text-xs space-y-1">
            <div class="flex flex-wrap items-center gap-2 text-foreground font-semibold">
              <span>Último ajuste aplicado: {{ formattedOriginalPercentage }}</span>
              <span class="text-muted-foreground font-normal">
                · {{ preview.restorable_count }} ruta(s) se restaurarán
              </span>
            </div>
            <p v-if="preview.original_reason" class="text-muted-foreground">
              Motivo original: {{ preview.original_reason }}
            </p>
          </div>

          <div
            v-if="totalOmittedCount > 0"
            class="rounded-xl border border-border bg-muted/40 p-3 text-xs text-muted-foreground flex items-start gap-2"
            data-test="rollback-omitted-notice"
          >
            <Info class="w-4 h-4 text-primary shrink-0 mt-0.5" />
            <div>
              <span class="font-semibold text-foreground">
                {{ totalOmittedCount }} ruta(s) omitida(s) de la reversión:
              </span>
              <span v-if="preview.omitted_modified_count > 0">
                {{ preview.omitted_modified_count }} actualizada(s) después del ajuste masivo
              </span>
              <span v-if="preview.omitted_inactive_count > 0">
                · {{ preview.omitted_inactive_count }} inactiva(s) o de cooperativa desactivada
              </span>
            </div>
          </div>

          <div
            v-if="!preview.can_confirm"
            class="rounded-xl border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive flex items-start gap-2"
            data-test="rollback-no-eligible-alert"
          >
            <AlertTriangle class="w-4 h-4 shrink-0 mt-0.5" />
            <span>
              Todas las rutas afectadas por este ajuste fueron modificadas o desactivadas posteriormente; no existen precios elegibles para revertir.
            </span>
          </div>

          <div class="space-y-1.5">
            <label for="rollback-reason-input" class="block text-sm font-medium text-foreground">
              Motivo de la reversión (opcional)
            </label>
            <input
              id="rollback-reason-input"
              v-model="reason"
              type="text"
              maxlength="150"
              placeholder="Ej. Corrección de porcentaje ingresado"
              class="w-full rounded-xl border border-input bg-background px-3.5 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
              data-test="rollback-reason-input"
            />
            <p v-if="reasonError" class="text-xs font-medium text-destructive">
              {{ reasonError }}
            </p>
          </div>

          <div class="rounded-xl border border-border overflow-hidden max-h-72 overflow-y-auto">
            <table class="w-full text-sm text-left" data-test="rollback-preview-table">
              <thead>
                <tr class="border-b border-border bg-muted/30 text-xs uppercase tracking-wider text-muted-foreground">
                  <th class="px-4 py-2.5 font-semibold">Ruta</th>
                  <th class="px-4 py-2.5 font-semibold text-right">Precio Actual</th>
                  <th class="px-4 py-2.5 font-semibold text-right">Precio Anterior</th>
                  <th class="px-4 py-2.5 font-semibold text-center">Acción</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-border">
                <tr
                  v-for="row in preview.rows"
                  :key="row.route_id"
                  :class="row.status !== 'RESTAURA' ? 'bg-muted/30 text-muted-foreground' : ''"
                  :data-test="`rollback-row-${row.route_id}`"
                >
                  <td class="px-4 py-2.5 font-medium">
                    <div class="flex flex-wrap items-center gap-2">
                      <span class="text-foreground">{{ row.route_name }}</span>
                      <span
                        v-if="scope === 'GENERAL'"
                        class="inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium"
                        :class="
                          (row.scope_label || 'General') === 'General'
                            ? 'bg-primary/10 text-primary border-primary/20'
                            : 'bg-secondary text-secondary-foreground border-border'
                        "
                      >
                        {{ row.scope_label || row.cooperativa_name || 'General' }}
                      </span>
                    </div>
                    <div v-if="row.omission_message" class="text-xs text-muted-foreground mt-0.5">
                      {{ row.omission_message }}
                    </div>
                  </td>
                  <td class="px-4 py-2.5 text-right">
                    {{ formatUsdPrice(row.current_price) }}
                  </td>
                  <td class="px-4 py-2.5 text-right font-semibold">
                    {{ formatUsdPrice(row.restored_price) }}
                  </td>
                  <td class="px-4 py-2.5 text-center">
                    <span
                      v-if="row.status === 'RESTAURA'"
                      class="rounded-full border border-primary/20 bg-primary/10 px-2.5 py-0.5 text-xs font-medium text-primary"
                      data-test="badge-restaura"
                    >
                      Restaurar
                    </span>
                    <span
                      v-else
                      class="rounded-full border border-border bg-muted px-2.5 py-0.5 text-xs font-medium text-muted-foreground"
                      data-test="badge-omitida"
                    >
                      Omitida
                    </span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="flex items-center justify-end gap-2 pt-2 border-t border-border">
          <Button
            type="button"
            variant="outline"
            class="rounded-xl cursor-pointer"
            :disabled="isConfirming"
            @click="emit('close')"
          >
            Cerrar
          </Button>
          <Button
            type="button"
            class="rounded-xl gap-2 cursor-pointer"
            :disabled="!canConfirm"
            data-test="btn-confirm-rollback"
            @click="requestConfirmPrompt"
          >
            <Loader2 v-if="isConfirming" class="w-4 h-4 animate-spin" />
            <span>Volver a precio anterior</span>
          </Button>
        </div>
      </div>
    </div>

    <div
      v-if="isConfirmPromptOpen && preview"
      class="fixed inset-0 z-60 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4"
      data-test="rollback-confirm-prompt-dialog"
      @click.stop
    >
      <div class="w-full max-w-md rounded-2xl border border-border bg-card p-6 shadow-2xl space-y-4">
        <div class="flex items-start gap-3">
          <div class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <AlertTriangle class="w-5 h-5" />
          </div>
          <div>
            <h3 class="text-base font-bold text-foreground">Confirmar reversión masiva</h3>
            <p class="text-sm text-muted-foreground mt-1">
              ¿Está seguro de revertir el ajuste de
              <span class="font-semibold text-foreground">{{ formattedOriginalPercentage }}</span>
              restaurando el precio anterior en
              <span class="font-semibold text-foreground">{{ preview.restorable_count }} ruta(s)</span>?
            </p>
          </div>
        </div>

        <div class="flex justify-end gap-2 pt-2">
          <Button
            type="button"
            variant="outline"
            class="rounded-xl cursor-pointer"
            :disabled="isConfirming"
            @click="isConfirmPromptOpen = false"
          >
            Cancelar
          </Button>
          <Button
            type="button"
            class="rounded-xl gap-2 cursor-pointer"
            :disabled="isConfirming"
            data-test="btn-final-confirm-rollback"
            @click="executeConfirmedRollback"
          >
            <Loader2 v-if="isConfirming" class="w-4 h-4 animate-spin" />
            <span>Confirmar reversión</span>
          </Button>
        </div>
      </div>
    </div>
  </div>
</template>
