<script setup lang="ts">
import { watch } from 'vue'
import { AlertCircle, Layers, Loader2, Sparkles, X } from '@lucide/vue'
import { Button } from '@/components/ui/button'
import { useBusBatch } from '@/composables/useBusBatch'
import {
  BATCH_COUNT_MAX_DIGITS,
  BUS_NUMBER_MAX_DIGITS,
  getMaxManufactureYear,
  normalizePlate,
  sanitizeNumericDigits,
  SEAT_COUNT_MAX_DIGITS,
  YEAR_MAX_DIGITS,
  type BusType,
} from '@/lib/bus-validators'
import type { BusBatchPayload } from '@/services/buses.service'

const props = defineProps<{
  isOpen: boolean
  isSubmitting?: boolean
  serverErrorDetail?: unknown
  serverErrorMessage?: string | null
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'submit', payload: BusBatchPayload): void
}>()

const {
  batchCount,
  initialBusNumber,
  baseBusType,
  baseSeatCount,
  baseFirstFloorCount,
  baseBrand,
  baseManufactureYear,
  baseErrors,
  rows,
  rowErrors,
  generalError,
  resetBatch,
  handleBaseTypeChange,
  generateTableRows,
  handleRowTypeChange,
  validateRows,
  applyServerErrors,
  buildBatchPayload,
} = useBusBatch()

const maxYear = getMaxManufactureYear()

watch(
  () => props.isOpen,
  (open) => {
    if (open) {
      resetBatch()
    }
  },
  { immediate: true },
)

watch(
  () => [props.serverErrorDetail, props.serverErrorMessage] as const,
  ([detail, msg]) => {
    if (detail || msg) {
      applyServerErrors(detail, msg || 'El lote contiene errores de validación')
    }
  },
)

function onBaseTypeSelect(event: Event) {
  const target = event.target as HTMLSelectElement
  handleBaseTypeChange(target.value as BusType)
}

function onRowTypeSelect(index: number, event: Event) {
  const target = event.target as HTMLSelectElement
  handleRowTypeChange(index, target.value as BusType)
}

function onRowPlateBlur(index: number) {
  const row = rows.value[index]
  if (row) {
    row.plate = normalizePlate(row.plate)
  }
}

function onDigitFieldInput(
  event: Event,
  maxDigits: number,
  assign: (cleaned: string) => void,
) {
  const target = event.target as HTMLInputElement
  const cleaned = sanitizeNumericDigits(target.value, maxDigits)
  target.value = cleaned
  assign(cleaned)
}

function onConfirmBatch() {
  if (!validateRows()) return
  emit('submit', buildBatchPayload())
}
</script>

<template>
  <div
    v-if="isOpen"
    class="fixed inset-0 z-50 flex items-center justify-center bg-foreground/40 dark:bg-background/80 backdrop-blur-xs p-4 overflow-y-auto"
    role="dialog"
    aria-modal="true"
    data-test="bus-batch-dialog"
  >
    <div
      class="relative w-full max-w-6xl rounded-2xl border border-border bg-card text-card-foreground shadow-xl my-8 overflow-hidden"
      @click.stop
    >
      <div class="flex items-center justify-between border-b border-border px-6 py-4 bg-muted/30">
        <div class="flex items-center gap-3">
          <div class="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <Layers class="w-5 h-5" />
          </div>
          <div>
            <h2 class="text-base font-bold text-foreground">Registro por lote en tabla rápida</h2>
            <p class="text-xs text-muted-foreground">
              Genere hasta 30 unidades numeradas ascendentemente, ajuste cada fila y registre todo en una transacción atómica.
            </p>
          </div>
        </div>

        <button
          type="button"
          class="rounded-xl p-2 text-muted-foreground hover:bg-muted hover:text-foreground transition-colors cursor-pointer"
          title="Cerrar"
          data-test="bus-batch-close"
          @click="emit('close')"
        >
          <X class="w-5 h-5" />
        </button>
      </div>

      <div class="p-6 space-y-5 max-h-[82vh] overflow-y-auto">
        <!-- Base parameters generator -->
        <div class="rounded-xl border border-border bg-muted/20 p-4 space-y-4">
          <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div class="space-y-1">
              <label for="batch-count-input" class="block text-xs font-semibold text-foreground">
                Cantidad de buses (1–30) *
              </label>
              <input
                id="batch-count-input"
                :value="batchCount"
                type="text"
                inputmode="numeric"
                :maxlength="BATCH_COUNT_MAX_DIGITS"
                class="w-full rounded-xl border border-input bg-background px-3 py-1.5 text-sm text-foreground tabular-nums focus:outline-none focus:ring-2 focus:ring-ring"
                data-test="batch-count-input"
                @input="onDigitFieldInput($event, BATCH_COUNT_MAX_DIGITS, (v) => (batchCount = v))"
              />
              <p v-if="baseErrors.count" class="text-xs text-destructive" data-test="batch-count-error">
                {{ baseErrors.count }}
              </p>
            </div>

            <div class="space-y-1">
              <label for="batch-initial-input" class="block text-xs font-semibold text-foreground">
                N.º de bus inicial (1–999) *
              </label>
              <input
                id="batch-initial-input"
                :value="initialBusNumber"
                type="text"
                inputmode="numeric"
                :maxlength="BUS_NUMBER_MAX_DIGITS"
                class="w-full rounded-xl border border-input bg-background px-3 py-1.5 text-sm text-foreground tabular-nums focus:outline-none focus:ring-2 focus:ring-ring"
                data-test="batch-initial-input"
                @input="
                  onDigitFieldInput($event, BUS_NUMBER_MAX_DIGITS, (v) => (initialBusNumber = v))
                "
              />
              <p
                v-if="baseErrors.initialNumber"
                class="text-xs text-destructive"
                data-test="batch-initial-error"
              >
                {{ baseErrors.initialNumber }}
              </p>
            </div>

            <div class="space-y-1">
              <label for="batch-type-select" class="block text-xs font-semibold text-foreground">
                Tipo base *
              </label>
              <select
                id="batch-type-select"
                :value="baseBusType"
                class="w-full rounded-xl border border-input bg-background px-3 py-1.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                data-test="batch-type-select"
                @change="onBaseTypeSelect"
              >
                <option value="ESTANDAR">Estándar (40–45)</option>
                <option value="DOBLE_PISO">Doble piso (43–64)</option>
              </select>
            </div>

            <div class="space-y-1">
              <label for="batch-seats-input" class="block text-xs font-semibold text-foreground">
                Asientos totales *
              </label>
              <input
                id="batch-seats-input"
                :value="baseSeatCount"
                type="text"
                inputmode="numeric"
                :maxlength="SEAT_COUNT_MAX_DIGITS"
                class="w-full rounded-xl border border-input bg-background px-3 py-1.5 text-sm text-foreground tabular-nums focus:outline-none focus:ring-2 focus:ring-ring"
                data-test="batch-seats-input"
                @input="onDigitFieldInput($event, SEAT_COUNT_MAX_DIGITS, (v) => (baseSeatCount = v))"
              />
              <p v-if="baseErrors.seatCount" class="text-xs text-destructive">
                {{ baseErrors.seatCount }}
              </p>
            </div>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-4 gap-3 items-end">
            <div v-if="baseBusType === 'DOBLE_PISO'" class="space-y-1">
              <label for="batch-first-floor-input" class="block text-xs font-semibold text-foreground">
                Asientos 1.er piso (12–16) *
              </label>
              <input
                id="batch-first-floor-input"
                :value="baseFirstFloorCount"
                type="text"
                inputmode="numeric"
                :maxlength="SEAT_COUNT_MAX_DIGITS"
                class="w-full rounded-xl border border-input bg-background px-3 py-1.5 text-sm text-foreground tabular-nums focus:outline-none focus:ring-2 focus:ring-ring"
                data-test="batch-first-floor-input"
                @input="
                  onDigitFieldInput($event, SEAT_COUNT_MAX_DIGITS, (v) => (baseFirstFloorCount = v))
                "
              />
              <p v-if="baseErrors.firstFloor" class="text-xs text-destructive">
                {{ baseErrors.firstFloor }}
              </p>
            </div>

            <div class="space-y-1">
              <label for="batch-brand-input" class="block text-xs font-semibold text-foreground">
                Marca base (opcional)
              </label>
              <input
                id="batch-brand-input"
                v-model="baseBrand"
                type="text"
                maxlength="50"
                placeholder="Ej. Hino"
                class="w-full rounded-xl border border-input bg-background px-3 py-1.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                data-test="batch-brand-input"
              />
              <p v-if="baseErrors.brand" class="text-xs text-destructive">{{ baseErrors.brand }}</p>
            </div>

            <div class="space-y-1">
              <label for="batch-year-input" class="block text-xs font-semibold text-foreground">
                Año base (opcional)
              </label>
              <input
                id="batch-year-input"
                :value="baseManufactureYear"
                type="text"
                inputmode="numeric"
                :maxlength="YEAR_MAX_DIGITS"
                :placeholder="`2000 – ${maxYear}`"
                class="w-full rounded-xl border border-input bg-background px-3 py-1.5 text-sm text-foreground tabular-nums focus:outline-none focus:ring-2 focus:ring-ring"
                data-test="batch-year-input"
                @input="
                  onDigitFieldInput($event, YEAR_MAX_DIGITS, (v) => (baseManufactureYear = v))
                "
              />
              <p v-if="baseErrors.year" class="text-xs text-destructive">{{ baseErrors.year }}</p>
            </div>

            <div class="flex justify-end sm:col-span-3 lg:col-span-1">
              <Button
                type="button"
                variant="secondary"
                class="w-full rounded-xl gap-2 cursor-pointer"
                data-test="batch-generate-btn"
                @click="generateTableRows"
              >
                <Sparkles class="w-4 h-4" />
                <span>Generar tabla rápida</span>
              </Button>
            </div>
          </div>
        </div>

        <div
          v-if="generalError"
          class="rounded-xl border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive flex items-start gap-2"
          data-test="batch-general-error"
        >
          <AlertCircle class="w-4 h-4 shrink-0 mt-0.5" />
          <span>{{ generalError }}</span>
        </div>

        <!-- Editable Quick Table -->
        <div
          v-if="rows.length > 0"
          class="rounded-xl border border-border overflow-x-auto"
          data-test="batch-quick-table-wrapper"
        >
          <table class="w-full text-left text-sm border-collapse">
            <thead class="bg-muted/50 text-xs uppercase tracking-wider text-muted-foreground border-b border-border">
              <tr>
                <th class="px-3 py-2.5 font-semibold w-12">#</th>
                <th class="px-3 py-2.5 font-semibold min-w-28">N.º Bus *</th>
                <th class="px-3 py-2.5 font-semibold min-w-36">Placa *</th>
                <th class="px-3 py-2.5 font-semibold min-w-40">Tipo *</th>
                <th class="px-3 py-2.5 font-semibold min-w-28">Asientos *</th>
                <th class="px-3 py-2.5 font-semibold min-w-28">1.er Piso</th>
                <th class="px-3 py-2.5 font-semibold min-w-36">Marca</th>
                <th class="px-3 py-2.5 font-semibold min-w-28">Año</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-border">
              <tr
                v-for="(row, idx) in rows"
                :key="idx"
                :class="rowErrors[idx] ? 'bg-destructive/5' : 'bg-card hover:bg-muted/20'"
                :data-test="`batch-row-${idx}`"
              >
                <td class="px-3 py-2 text-xs font-mono text-muted-foreground tabular-nums align-top pt-3">
                  {{ idx + 1 }}
                </td>

                <td class="px-3 py-2 align-top">
                  <input
                    :value="row.bus_number"
                    type="text"
                    inputmode="numeric"
                    :maxlength="BUS_NUMBER_MAX_DIGITS"
                    class="w-full rounded-lg border border-input bg-background px-2.5 py-1.5 text-xs text-foreground tabular-nums focus:outline-none focus:ring-2 focus:ring-ring"
                    :data-test="`batch-row-number-${idx}`"
                    @input="
                      onDigitFieldInput($event, BUS_NUMBER_MAX_DIGITS, (v) => (row.bus_number = v))
                    "
                  />
                  <p v-if="rowErrors[idx]?.bus_number" class="mt-1 text-[11px] text-destructive">
                    {{ rowErrors[idx]?.bus_number }}
                  </p>
                </td>

                <td class="px-3 py-2 align-top">
                  <input
                    v-model="row.plate"
                    type="text"
                    maxlength="8"
                    placeholder="AAA-1234"
                    class="w-full rounded-lg border border-input bg-background px-2.5 py-1.5 text-xs font-mono uppercase text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                    :data-test="`batch-row-plate-${idx}`"
                    @blur="onRowPlateBlur(idx)"
                  />
                  <p v-if="rowErrors[idx]?.plate" class="mt-1 text-[11px] text-destructive">
                    {{ rowErrors[idx]?.plate }}
                  </p>
                </td>

                <td class="px-3 py-2 align-top">
                  <select
                    :value="row.bus_type"
                    class="w-full rounded-lg border border-input bg-background px-2.5 py-1.5 text-xs text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                    :data-test="`batch-row-type-${idx}`"
                    @change="onRowTypeSelect(idx, $event)"
                  >
                    <option value="ESTANDAR">Estándar</option>
                    <option value="DOBLE_PISO">Doble piso</option>
                  </select>
                </td>

                <td class="px-3 py-2 align-top">
                  <input
                    :value="row.seat_count"
                    type="text"
                    inputmode="numeric"
                    :maxlength="SEAT_COUNT_MAX_DIGITS"
                    class="w-full rounded-lg border border-input bg-background px-2.5 py-1.5 text-xs text-foreground tabular-nums focus:outline-none focus:ring-2 focus:ring-ring"
                    :data-test="`batch-row-seats-${idx}`"
                    @input="
                      onDigitFieldInput($event, SEAT_COUNT_MAX_DIGITS, (v) => (row.seat_count = v))
                    "
                  />
                  <p v-if="rowErrors[idx]?.seat_count" class="mt-1 text-[11px] text-destructive">
                    {{ rowErrors[idx]?.seat_count }}
                  </p>
                </td>

                <td class="px-3 py-2 align-top">
                  <input
                    v-if="row.bus_type === 'DOBLE_PISO'"
                    :value="row.first_floor_seat_count"
                    type="text"
                    inputmode="numeric"
                    :maxlength="SEAT_COUNT_MAX_DIGITS"
                    class="w-full rounded-lg border border-input bg-background px-2.5 py-1.5 text-xs text-foreground tabular-nums focus:outline-none focus:ring-2 focus:ring-ring"
                    :data-test="`batch-row-first-floor-${idx}`"
                    @input="
                      onDigitFieldInput(
                        $event,
                        SEAT_COUNT_MAX_DIGITS,
                        (v) => (row.first_floor_seat_count = v),
                      )
                    "
                  />
                  <span v-else class="inline-block py-1.5 text-xs text-muted-foreground">—</span>
                  <p
                    v-if="rowErrors[idx]?.first_floor_seat_count"
                    class="mt-1 text-[11px] text-destructive"
                  >
                    {{ rowErrors[idx]?.first_floor_seat_count }}
                  </p>
                </td>

                <td class="px-3 py-2 align-top">
                  <input
                    v-model="row.brand"
                    type="text"
                    maxlength="50"
                    class="w-full rounded-lg border border-input bg-background px-2.5 py-1.5 text-xs text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                    :data-test="`batch-row-brand-${idx}`"
                  />
                  <p v-if="rowErrors[idx]?.brand" class="mt-1 text-[11px] text-destructive">
                    {{ rowErrors[idx]?.brand }}
                  </p>
                </td>

                <td class="px-3 py-2 align-top">
                  <input
                    :value="row.manufacture_year"
                    type="text"
                    inputmode="numeric"
                    :maxlength="YEAR_MAX_DIGITS"
                    class="w-full rounded-lg border border-input bg-background px-2.5 py-1.5 text-xs text-foreground tabular-nums focus:outline-none focus:ring-2 focus:ring-ring"
                    :data-test="`batch-row-year-${idx}`"
                    @input="
                      onDigitFieldInput($event, YEAR_MAX_DIGITS, (v) => (row.manufacture_year = v))
                    "
                  />
                  <p v-if="rowErrors[idx]?.manufacture_year" class="mt-1 text-[11px] text-destructive">
                    {{ rowErrors[idx]?.manufacture_year }}
                  </p>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div
          v-else
          class="rounded-xl border border-dashed border-border bg-muted/15 p-8 text-center text-sm text-muted-foreground"
        >
          Defina los parámetros base y pulse <strong class="text-foreground">Generar tabla rápida</strong> para editar las placas y datos de cada bus.
        </div>
      </div>

      <div class="flex items-center justify-between border-t border-border px-6 py-4 bg-muted/20">
        <span class="text-xs text-muted-foreground tabular-nums">
          {{ rows.length > 0 ? `${rows.length} filas listas para validar` : 'Sin filas generadas' }}
        </span>
        <div class="flex items-center gap-3">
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
            type="button"
            class="rounded-xl gap-2 cursor-pointer"
            :disabled="isSubmitting || rows.length === 0"
            data-test="batch-submit-btn"
            @click="onConfirmBatch"
          >
            <Loader2 v-if="isSubmitting" class="w-4 h-4 animate-spin" />
            <span>Registrar lote</span>
          </Button>
        </div>
      </div>
    </div>
  </div>
</template>
