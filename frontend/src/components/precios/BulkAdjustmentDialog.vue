<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { AlertCircle, AlertTriangle, Info, Loader2, Percent, X } from '@lucide/vue'
import { Button } from '@/components/ui/button'
import { useBulkAdjustment } from '@/composables/useBulkAdjustment'
import { formatUsdPrice } from '@/lib/pricing-validators'

const props = defineProps<{
  isOpen: boolean
  scope: 'GENERAL' | 'COOPERATIVA'
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'applied'): void
}>()

const {
  percentage,
  reason,
  percentageError,
  reasonError,
  submitError,
  preview,
  isPreviewLoading,
  isConfirming,
  canConfirm,
  handlePercentageInput,
  resetAdjustmentState,
  generatePreview,
  confirmAdjustment,
} = useBulkAdjustment(props.scope)

const isConfirmPromptOpen = ref(false)

watch(
  () => props.isOpen,
  () => {
    isConfirmPromptOpen.value = false
    resetAdjustmentState()
  },
)

watch(percentage, () => {
  isConfirmPromptOpen.value = false
})

const formattedPercentageHeader = computed(() => {
  if (!preview.value) return ''
  const num = Number(preview.value.percentage)
  const sign = num > 0 ? '+' : ''
  return `${sign}${num}%`
})

function onPercentageInput(e: Event) {
  const target = e.target as HTMLInputElement
  handlePercentageInput(target.value)
  target.value = percentage.value
}

function formatCalculated(val: string | number): string {
  const text = String(val)
  return text.startsWith('$') ? text : `$${text}`
}

function requestConfirmPrompt() {
  if (!canConfirm.value) return
  isConfirmPromptOpen.value = true
}

async function executeConfirmedAdjustment() {
  const res = await confirmAdjustment()
  isConfirmPromptOpen.value = false
  if (res) {
    emit('applied')
    emit('close')
  }
}
</script>

<template>
  <div
    v-if="isOpen"
    class="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4 overflow-y-auto"
    data-test="bulk-adjustment-dialog"
  >
    <div
      class="relative w-full max-w-3xl rounded-2xl border border-border bg-card shadow-2xl my-8 overflow-hidden"
      @click.stop
    >
      <div class="flex items-center justify-between border-b border-border px-6 py-4 bg-muted/20">
        <div class="flex items-center gap-3">
          <div class="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <Percent class="w-5 h-5" />
          </div>
          <div>
            <h2 class="text-base font-bold text-foreground">Ajuste porcentual masivo</h2>
            <p class="text-xs text-muted-foreground">
              {{
                scope === 'GENERAL'
                  ? 'Aplica a todas las rutas activas con precio vigente del terminal (generales y específicas de cooperativas activas) con redondeo hacia arriba a $0.05.'
                  : 'Aplica redondeo comercial obligatorio hacia arriba a múltiplos de $0.05 sobre rutas específicas activas con precio vigente.'
              }}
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
          data-test="bulk-submit-error"
        >
          <AlertCircle class="w-4 h-4 shrink-0 mt-0.5" />
          <span>{{ submitError }}</span>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div class="space-y-1.5">
            <label for="bulk-percentage-input" class="block text-sm font-medium text-foreground">
              Porcentaje de modificación (%) <span class="text-destructive">*</span>
            </label>
            <div class="flex items-center gap-2">
              <input
                id="bulk-percentage-input"
                :value="percentage"
                type="text"
                inputmode="decimal"
                placeholder="Ej. 12 o -10"
                class="w-full rounded-xl border border-input bg-background px-3.5 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                data-test="bulk-percentage-input"
                @input="onPercentageInput"
              />
              <Button
                type="button"
                variant="outline"
                class="rounded-xl shrink-0 gap-1.5 cursor-pointer"
                :disabled="isPreviewLoading || isConfirming"
                data-test="btn-generate-preview"
                @click="generatePreview"
              >
                <Loader2 v-if="isPreviewLoading" class="w-4 h-4 animate-spin" />
                <span>Previsualizar</span>
              </Button>
            </div>
            <p class="text-xs text-muted-foreground">Rango permitido: -50% a +200% (distinto de 0%).</p>
            <p
              v-if="percentageError"
              class="text-xs font-medium text-destructive"
              data-test="bulk-percentage-error"
            >
              {{ percentageError }}
            </p>
          </div>

          <div class="space-y-1.5">
            <label for="bulk-reason-input" class="block text-sm font-medium text-foreground">
              Motivo u observación (opcional)
            </label>
            <input
              id="bulk-reason-input"
              v-model="reason"
              type="text"
              maxlength="150"
              placeholder="Ej. Resolución tarifaria anual"
              class="w-full rounded-xl border border-input bg-background px-3.5 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
              data-test="bulk-reason-input"
            />
            <p v-if="reasonError" class="text-xs font-medium text-destructive">
              {{ reasonError }}
            </p>
          </div>
        </div>

        <!-- Preview Section -->
        <div v-if="preview" class="space-y-4" data-test="bulk-preview-section">
          <!-- Omitted Routes Notice -->
          <div
            v-if="
              preview.omitted_without_price_count > 0 ||
              preview.omitted_inactive_count > 0 ||
              (preview.omitted_inactive_cooperativa_count ?? 0) > 0
            "
            class="rounded-xl border border-border bg-muted/40 p-3 text-xs text-muted-foreground flex items-start gap-2"
            data-test="bulk-omitted-notice"
          >
            <Info class="w-4 h-4 text-primary shrink-0 mt-0.5" />
            <div class="flex flex-wrap items-center gap-x-2 gap-y-0.5">
              <span class="font-semibold text-foreground">Rutas omitidas del ajuste:</span>
              <span v-if="preview.omitted_without_price_count > 0">
                {{ preview.omitted_without_price_count }} sin precio vigente (requieren precio fijo inicial)
              </span>
              <span v-if="preview.omitted_inactive_count > 0">
                · {{ preview.omitted_inactive_count }} inactiva(s)
              </span>
              <span
                v-if="(preview.omitted_inactive_cooperativa_count ?? 0) > 0"
                data-test="bulk-omitted-inactive-coop"
              >
                · {{ preview.omitted_inactive_cooperativa_count }} de cooperativa(s) desactivada(s)
              </span>
            </div>
          </div>

          <!-- Out of Range Blocking Alert -->
          <div
            v-if="preview.out_of_range_count > 0"
            class="rounded-xl border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive flex items-start gap-2"
            data-test="bulk-out-of-range-alert"
          >
            <AlertTriangle class="w-4 h-4 shrink-0 mt-0.5" />
            <span>
              {{ preview.out_of_range_count }} ruta(s) quedan fuera del rango permitido ($0.35 – $99.95). Ajuste el porcentaje para poder confirmar.
            </span>
          </div>

          <!-- All Unchanged Notice -->
          <div
            v-else-if="preview.changed_count === 0"
            class="rounded-xl border border-border bg-muted/40 p-3 text-xs text-muted-foreground flex items-start gap-2"
            data-test="bulk-no-effective-changes"
          >
            <Info class="w-4 h-4 text-primary shrink-0 mt-0.5" />
            <span>
              Ninguna ruta presenta cambios efectivos después del redondeo comercial a $0.05.
            </span>
          </div>

          <!-- Preview Read-Only Table -->
          <div class="rounded-xl border border-border overflow-hidden max-h-72 overflow-y-auto">
            <table class="w-full text-sm text-left" data-test="bulk-preview-table">
              <thead>
                <tr class="border-b border-border bg-muted/30 text-xs uppercase tracking-wider text-muted-foreground">
                  <th class="px-4 py-2.5 font-semibold">Ruta</th>
                  <th class="px-4 py-2.5 font-semibold text-right">Precio Actual</th>
                  <th class="px-4 py-2.5 font-semibold text-right">
                    Calculado ({{ formattedPercentageHeader }})
                  </th>
                  <th class="px-4 py-2.5 font-semibold text-right">Precio Nuevo</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-border">
                <tr
                  v-for="row in preview.rows"
                  :key="row.route_id"
                  :class="row.status === 'FUERA_DE_RANGO' ? 'bg-destructive/10 text-destructive' : ''"
                  :data-test="`preview-row-${row.route_id}`"
                >
                  <td class="px-4 py-2.5 font-medium">
                    <div class="flex flex-wrap items-center gap-2">
                      <span>{{ row.route_name }}</span>
                      <span
                        v-if="scope === 'GENERAL'"
                        class="inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium"
                        :class="
                          (row.scope_label || 'General') === 'General'
                            ? 'bg-primary/10 text-primary border-primary/20'
                            : 'bg-secondary text-secondary-foreground border-border'
                        "
                        data-test="preview-scope-badge"
                      >
                        {{ row.scope_label || row.cooperativa_name || 'General' }}
                      </span>
                    </div>
                    <div v-if="row.error_message" class="text-xs text-destructive font-semibold">
                      {{ row.error_message }}
                    </div>
                  </td>
                  <td class="px-4 py-2.5 text-right">
                    {{ formatUsdPrice(row.current_price) }}
                  </td>
                  <td class="px-4 py-2.5 text-right text-muted-foreground">
                    {{ formatCalculated(row.calculated_price) }}
                  </td>
                  <td class="px-4 py-2.5 text-right font-bold">
                    <div class="inline-flex items-center gap-2">
                      <span>{{ formatUsdPrice(row.new_price) }}</span>
                      <span
                        v-if="row.status === 'SIN_CAMBIO'"
                        class="rounded-full border border-border bg-muted px-2 py-0.5 text-[11px] font-medium text-muted-foreground"
                        data-test="badge-unchanged"
                      >
                        Sin cambio
                      </span>
                    </div>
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
            Cancelar
          </Button>
          <Button
            type="button"
            class="rounded-xl gap-2 cursor-pointer"
            :disabled="!canConfirm"
            data-test="btn-confirm-bulk-adjustment"
            @click="requestConfirmPrompt"
          >
            <Loader2 v-if="isConfirming" class="w-4 h-4 animate-spin" />
            <span>Aplicar ajuste</span>
          </Button>
        </div>
      </div>
    </div>

    <!-- Confirmation Modal Before Applying Percentage Adjustment -->
    <div
      v-if="isConfirmPromptOpen && preview"
      class="fixed inset-0 z-60 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4"
      data-test="bulk-confirm-prompt-dialog"
      @click.stop
    >
      <div class="w-full max-w-md rounded-2xl border border-border bg-card p-6 shadow-2xl space-y-4">
        <div class="flex items-start gap-3">
          <div class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <AlertTriangle class="w-5 h-5" />
          </div>
          <div>
            <h3 class="text-base font-bold text-foreground">Confirmar ajuste porcentual</h3>
            <p class="text-sm text-muted-foreground mt-1">
              ¿Está seguro de aplicar el ajuste de
              <span class="font-semibold text-foreground">{{ formattedPercentageHeader }}</span>
              sobre
              <span class="font-semibold text-foreground">{{ preview.changed_count }} ruta(s)</span>
              {{
                scope === 'GENERAL'
                  ? 'activas del terminal (generales y específicas de cooperativas activas)?'
                  : 'específicas activas de su cooperativa?'
              }}
            </p>
          </div>
        </div>

        <div class="flex justify-end gap-2 pt-2">
          <Button
            type="button"
            variant="outline"
            class="rounded-xl cursor-pointer"
            :disabled="isConfirming"
            data-test="btn-cancel-confirm-bulk"
            @click="isConfirmPromptOpen = false"
          >
            Cancelar
          </Button>
          <Button
            type="button"
            class="rounded-xl gap-2 cursor-pointer"
            :disabled="isConfirming"
            data-test="btn-final-confirm-bulk"
            @click="executeConfirmedAdjustment"
          >
            <Loader2 v-if="isConfirming" class="w-4 h-4 animate-spin" />
            <span>Confirmar y guardar</span>
          </Button>
        </div>
      </div>
    </div>
  </div>
</template>
