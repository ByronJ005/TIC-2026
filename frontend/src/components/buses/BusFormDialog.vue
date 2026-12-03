<script setup lang="ts">
import { computed, watch } from 'vue'
import { AlertCircle, Bus, Info, Loader2, Lock, X } from '@lucide/vue'
import { Button } from '@/components/ui/button'
import { useBusForm } from '@/composables/useBuses'
import {
  BUS_NUMBER_MAX_DIGITS,
  getMaxManufactureYear,
  sanitizeNumericDigits,
  SEAT_COUNT_MAX_DIGITS,
  YEAR_MAX_DIGITS,
  type BusType,
} from '@/lib/bus-validators'
import type { BusCreatePayload, BusItem, BusUpdatePayload } from '@/services/buses.service'

const props = defineProps<{
  isOpen: boolean
  bus: BusItem | null
  isSubmitting?: boolean
  submitError?: string | null
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'create', payload: BusCreatePayload): void
  (e: 'update', busId: number, payload: BusUpdatePayload): void
}>()

const {
  busNumber,
  plate,
  busType,
  seatCount,
  firstFloorSeatCount,
  brand,
  manufactureYear,
  isStructureLocked,
  errors,
  resetForm,
  handleTypeChange,
  validateField,
  validateAll,
  buildCreatePayload,
  buildUpdatePayload,
} = useBusForm()

const maxYear = getMaxManufactureYear()

const isEditMode = computed(() => props.bus !== null)

const secondFloorPreview = computed(() => {
  if (busType.value !== 'DOBLE_PISO') return null
  const total = Number(seatCount.value)
  const first = Number(firstFloorSeatCount.value)
  if (!Number.isInteger(total) || !Number.isInteger(first) || first < 12 || first > 16) return null
  const second = total - first
  return second >= 1 ? second : null
})

watch(
  () => [props.isOpen, props.bus] as const,
  ([open, currentBus]) => {
    if (open) {
      resetForm(currentBus)
    }
  },
  { immediate: true },
)

function onSelectType(event: Event) {
  const target = event.target as HTMLSelectElement
  handleTypeChange(target.value as BusType)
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

function onSubmit() {
  if (!validateAll()) return
  if (props.bus) {
    emit('update', props.bus.id, buildUpdatePayload())
  } else {
    emit('create', buildCreatePayload())
  }
}
</script>

<template>
  <div
    v-if="isOpen"
    class="fixed inset-0 z-50 flex items-center justify-center bg-foreground/40 dark:bg-background/80 backdrop-blur-xs p-4 overflow-y-auto"
    role="dialog"
    aria-modal="true"
    data-test="bus-form-dialog"
  >
    <div
      class="relative w-full max-w-xl rounded-2xl border border-border bg-card text-card-foreground shadow-xl my-8 overflow-hidden"
      @click.stop
    >
      <div class="flex items-center justify-between border-b border-border px-6 py-4 bg-muted/30">
        <div class="flex items-center gap-3">
          <div class="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <Bus class="w-5 h-5" />
          </div>
          <div>
            <h2 class="text-base font-bold text-foreground">
              {{ isEditMode ? 'Editar bus' : 'Nuevo bus' }}
            </h2>
            <p class="text-xs text-muted-foreground">
              {{
                isEditMode
                  ? 'Actualice los datos de identificación y, si está permitido, la estructura de asientos.'
                  : 'Registre una unidad y genere automáticamente su numeración de asientos.'
              }}
            </p>
          </div>
        </div>

        <button
          type="button"
          class="rounded-xl p-2 text-muted-foreground hover:bg-muted hover:text-foreground transition-colors cursor-pointer"
          title="Cerrar"
          data-test="bus-form-close"
          @click="emit('close')"
        >
          <X class="w-5 h-5" />
        </button>
      </div>

      <form class="p-6 space-y-5" novalidate @submit.prevent="onSubmit">
        <div
          v-if="submitError"
          class="rounded-xl border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive flex items-start gap-2"
          data-test="bus-form-submit-error"
        >
          <AlertCircle class="w-4 h-4 shrink-0 mt-0.5" />
          <span>{{ submitError }}</span>
        </div>

        <div
          v-if="isEditMode && bus?.status === 'INACTIVO'"
          class="rounded-xl border border-border bg-muted/50 p-3 text-xs text-muted-foreground flex items-start gap-2"
          data-test="bus-inactive-edit-hint"
        >
          <Info class="w-4 h-4 text-primary shrink-0 mt-0.5" />
          <span>
            Esta unidad se encuentra en estado <strong class="text-foreground">Inactivo</strong>. Guardar cambios actualizará su ficha sin reactivarla.
          </span>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div class="space-y-1.5">
            <label for="bus-number-input" class="block text-sm font-medium text-foreground">
              Número de bus <span class="text-destructive">*</span>
            </label>
            <input
              id="bus-number-input"
              :value="busNumber"
              type="text"
              inputmode="numeric"
              :maxlength="BUS_NUMBER_MAX_DIGITS"
              placeholder="Ej. 12"
              class="w-full rounded-xl border border-input bg-background px-3.5 py-2 text-sm text-foreground tabular-nums focus:outline-none focus:ring-2 focus:ring-ring"
              data-test="bus-number-input"
              @input="onDigitFieldInput($event, BUS_NUMBER_MAX_DIGITS, (v) => (busNumber = v))"
              @blur="validateField('bus_number')"
            />
            <p
              v-if="errors.bus_number"
              class="text-xs font-medium text-destructive"
              data-test="bus-number-error"
            >
              {{ errors.bus_number }}
            </p>
            <p v-else class="text-xs text-muted-foreground">Entero único en su cooperativa (1–999).</p>
          </div>

          <div class="space-y-1.5">
            <label for="bus-plate-input" class="block text-sm font-medium text-foreground">
              Placa vehicular <span class="text-destructive">*</span>
            </label>
            <input
              id="bus-plate-input"
              v-model="plate"
              type="text"
              maxlength="8"
              placeholder="Ej. LAA-1234"
              class="w-full rounded-xl border border-input bg-background px-3.5 py-2 text-sm font-mono uppercase text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
              data-test="bus-plate-input"
              @blur="validateField('plate')"
            />
            <p
              v-if="errors.plate"
              class="text-xs font-medium text-destructive"
              data-test="bus-plate-error"
            >
              {{ errors.plate }}
            </p>
            <p v-else class="text-xs text-muted-foreground">Formato ecuatoriano AAA-123 o AAA-1234.</p>
          </div>
        </div>

        <!-- Structural section -->
        <div class="rounded-xl border border-border bg-muted/20 p-4 space-y-4">
          <div class="flex items-center justify-between gap-2">
            <div>
              <h3 class="text-sm font-semibold text-foreground">Estructura y capacidad de asientos</h3>
              <p class="text-xs text-muted-foreground">
                Define la distribución de pisos y la numeración secuencial de asientos.
              </p>
            </div>
            <span
              v-if="isStructureLocked"
              class="inline-flex items-center gap-1.5 rounded-lg border border-border bg-muted px-2.5 py-1 text-xs font-medium text-muted-foreground"
              data-test="structure-locked-badge"
            >
              <Lock class="w-3.5 h-3.5" />
              <span>Solo lectura</span>
            </span>
          </div>

          <div
            v-if="isStructureLocked"
            class="rounded-lg border border-border bg-background/70 p-2.5 text-xs text-muted-foreground flex items-start gap-2"
            data-test="structure-locked-notice"
          >
            <Lock class="w-4 h-4 text-primary shrink-0 mt-0.5" />
            <span>
              El tipo, la capacidad y la distribución por piso están bloqueados porque este bus ya registra historial de turnos o reservas.
            </span>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div class="space-y-1.5">
              <label for="bus-type-select" class="block text-sm font-medium text-foreground">
                Tipo de bus <span class="text-destructive">*</span>
              </label>
              <select
                id="bus-type-select"
                :value="busType"
                :disabled="isStructureLocked"
                class="w-full rounded-xl border border-input bg-background px-3.5 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring disabled:bg-muted disabled:text-muted-foreground disabled:cursor-not-allowed"
                data-test="bus-type-select"
                @change="onSelectType"
              >
                <option value="ESTANDAR">Estándar (1 piso · 40–45)</option>
                <option value="DOBLE_PISO">Doble piso (2 pisos · 43–64)</option>
              </select>
            </div>

            <div class="space-y-1.5">
              <label for="bus-seats-input" class="block text-sm font-medium text-foreground">
                Cantidad total de asientos <span class="text-destructive">*</span>
              </label>
              <input
                id="bus-seats-input"
                :value="seatCount"
                type="text"
                inputmode="numeric"
                :maxlength="SEAT_COUNT_MAX_DIGITS"
                :disabled="isStructureLocked"
                class="w-full rounded-xl border border-input bg-background px-3.5 py-2 text-sm text-foreground tabular-nums focus:outline-none focus:ring-2 focus:ring-ring disabled:bg-muted disabled:text-muted-foreground disabled:cursor-not-allowed"
                data-test="bus-seats-input"
                @input="onDigitFieldInput($event, SEAT_COUNT_MAX_DIGITS, (v) => (seatCount = v))"
                @blur="validateField('seat_count')"
              />
              <p
                v-if="errors.seat_count"
                class="text-xs font-medium text-destructive"
                data-test="bus-seats-error"
              >
                {{ errors.seat_count }}
              </p>
            </div>
          </div>

          <div v-if="busType === 'DOBLE_PISO'" class="space-y-1.5">
            <label for="bus-first-floor-input" class="block text-sm font-medium text-foreground">
              Asientos en primer piso <span class="text-destructive">*</span>
            </label>
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 items-center">
              <input
                id="bus-first-floor-input"
                :value="firstFloorSeatCount"
                type="text"
                inputmode="numeric"
                :maxlength="SEAT_COUNT_MAX_DIGITS"
                :disabled="isStructureLocked"
                placeholder="Ej. 16"
                class="w-full rounded-xl border border-input bg-background px-3.5 py-2 text-sm text-foreground tabular-nums focus:outline-none focus:ring-2 focus:ring-ring disabled:bg-muted disabled:text-muted-foreground disabled:cursor-not-allowed"
                data-test="bus-first-floor-input"
                @input="
                  onDigitFieldInput($event, SEAT_COUNT_MAX_DIGITS, (v) => (firstFloorSeatCount = v))
                "
                @blur="validateField('first_floor_seat_count')"
              />
              <div class="text-xs text-muted-foreground tabular-nums">
                <span v-if="secondFloorPreview !== null">
                  Segundo piso asignado: <strong class="text-foreground">{{ secondFloorPreview }} asientos</strong>
                </span>
                <span v-else>Ingrese entre 12 y 16 asientos para el primer piso.</span>
              </div>
            </div>
            <p
              v-if="errors.first_floor_seat_count"
              class="text-xs font-medium text-destructive"
              data-test="bus-first-floor-error"
            >
              {{ errors.first_floor_seat_count }}
            </p>
          </div>
        </div>

        <!-- Optional descriptive fields -->
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div class="space-y-1.5">
            <label for="bus-brand-input" class="block text-sm font-medium text-foreground">
              Marca <span class="text-xs font-normal text-muted-foreground">(opcional)</span>
            </label>
            <input
              id="bus-brand-input"
              v-model="brand"
              type="text"
              maxlength="50"
              placeholder="Ej. Hino, Mercedes-Benz"
              class="w-full rounded-xl border border-input bg-background px-3.5 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
              data-test="bus-brand-input"
              @blur="validateField('brand')"
            />
            <p
              v-if="errors.brand"
              class="text-xs font-medium text-destructive"
              data-test="bus-brand-error"
            >
              {{ errors.brand }}
            </p>
          </div>

          <div class="space-y-1.5">
            <label for="bus-year-input" class="block text-sm font-medium text-foreground">
              Año de fabricación <span class="text-xs font-normal text-muted-foreground">(opcional)</span>
            </label>
            <input
              id="bus-year-input"
              :value="manufactureYear"
              type="text"
              inputmode="numeric"
              :maxlength="YEAR_MAX_DIGITS"
              :placeholder="`2000 – ${maxYear}`"
              class="w-full rounded-xl border border-input bg-background px-3.5 py-2 text-sm text-foreground tabular-nums focus:outline-none focus:ring-2 focus:ring-ring"
              data-test="bus-year-input"
              @input="onDigitFieldInput($event, YEAR_MAX_DIGITS, (v) => (manufactureYear = v))"
              @blur="validateField('manufacture_year')"
            />
            <p
              v-if="errors.manufacture_year"
              class="text-xs font-medium text-destructive"
              data-test="bus-year-error"
            >
              {{ errors.manufacture_year }}
            </p>
          </div>
        </div>

        <div class="flex items-center justify-end gap-3 border-t border-border pt-4">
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
            data-test="bus-form-submit"
          >
            <Loader2 v-if="isSubmitting" class="w-4 h-4 animate-spin" />
            <span>{{ isEditMode ? 'Guardar cambios' : 'Guardar' }}</span>
          </Button>
        </div>
      </form>
    </div>
  </div>
</template>
