<script setup lang="ts">
import { watch } from 'vue'
import { AlertCircle, AlertTriangle, Armchair, Disc, Info, Loader2, X } from '@lucide/vue'
import { Button } from '@/components/ui/button'
import { useBusSeats } from '@/composables/useBusSeats'
import type { BusItem } from '@/services/buses.service'

const props = defineProps<{
  isOpen: boolean
  bus: BusItem | null
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'activeCountUpdated', busId: number, activeSeatsCount: number): void
}>()

const {
  seatMap,
  isLoading,
  togglingSeatNumber,
  errorMessage,
  activeSeatsCount,
  minActiveSeats,
  isAtMinimumActiveSeats,
  floorDecks,
  loadSeats,
  toggleSeat,
  clearSeatError,
} = useBusSeats((busId, nextCount) => {
  emit('activeCountUpdated', busId, nextCount)
})

watch(
  () => [props.isOpen, props.bus] as const,
  async ([open, currentBus]) => {
    if (open && currentBus) {
      clearSeatError()
      await loadSeats(currentBus.id)
    }
  },
  { immediate: true },
)
</script>

<template>
  <div
    v-if="isOpen && bus"
    class="fixed inset-0 z-50 flex items-center justify-center bg-foreground/40 dark:bg-background/80 backdrop-blur-xs p-4 overflow-y-auto"
    role="dialog"
    aria-modal="true"
    data-test="bus-seat-map-dialog"
  >
    <div
      class="relative w-full max-w-4xl rounded-2xl border border-border bg-card text-card-foreground shadow-xl my-8 overflow-hidden"
      @click.stop
    >
      <!-- Header -->
      <div class="flex flex-wrap items-center justify-between gap-4 border-b border-border px-6 py-4 bg-muted/30">
        <div class="flex items-center gap-3">
          <div class="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <Armchair class="w-5 h-5" />
          </div>
          <div>
            <div class="flex items-center gap-2">
              <h2 class="text-base font-bold text-foreground">
                Croquis de asientos · Bus #{{ bus.bus_number }}
              </h2>
              <span class="rounded-md border border-border bg-background px-2 py-0.5 text-xs font-mono font-semibold text-foreground">
                {{ bus.plate }}
              </span>
            </div>
            <p class="text-xs text-muted-foreground">
              Pulse sobre un asiento para alternar entre Activo e Inactivo. Los números y posiciones se conservan fijos.
            </p>
          </div>
        </div>

        <div class="flex items-center gap-3">
          <div
            v-if="seatMap"
            class="rounded-xl border border-border bg-background px-3.5 py-1.5 text-right tabular-nums"
            data-test="seat-active-counter"
          >
            <div class="text-xs text-muted-foreground">Asientos activos</div>
            <div class="text-sm font-bold text-foreground">
              {{ activeSeatsCount }} / {{ seatMap.seat_count }}
            </div>
          </div>

          <button
            type="button"
            class="rounded-xl p-2 text-muted-foreground hover:bg-muted hover:text-foreground transition-colors cursor-pointer"
            title="Cerrar"
            data-test="seat-map-close"
            @click="emit('close')"
          >
            <X class="w-5 h-5" />
          </button>
        </div>
      </div>

      <!-- Content -->
      <div class="p-6 space-y-5 max-h-[78vh] overflow-y-auto">
        <div v-if="isLoading" class="flex items-center justify-center gap-3 py-14 text-sm text-muted-foreground">
          <Loader2 class="w-5 h-5 animate-spin text-primary" />
          <span>Cargando distribución de asientos...</span>
        </div>

        <template v-else-if="seatMap">
          <div
            v-if="errorMessage"
            class="rounded-xl border border-destructive/30 bg-destructive/10 p-3.5 text-xs text-destructive flex items-start gap-2.5"
            data-test="seat-map-error"
          >
            <AlertCircle class="w-4 h-4 shrink-0 mt-0.5" />
            <span>{{ errorMessage }}</span>
          </div>

          <div
            v-if="isAtMinimumActiveSeats && !errorMessage"
            class="rounded-xl border border-accent bg-accent/15 p-3.5 text-xs text-foreground flex items-start gap-2.5"
            data-test="seat-map-minimum-warning"
          >
            <AlertTriangle class="w-4 h-4 text-primary shrink-0 mt-0.5" />
            <span>
              Este bus se encuentra en el límite mínimo de <strong class="tabular-nums">{{ minActiveSeats }}</strong> asientos activos. Si requiere inhabilitar más asientos, se recomienda desactivar el bus por completo.
            </span>
          </div>

          <!-- Legend & structural note -->
          <div class="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-muted/20 px-4 py-2.5 text-xs">
            <div class="flex items-center gap-4">
              <span class="inline-flex items-center gap-2 font-medium text-foreground">
                <span class="h-3.5 w-3.5 rounded-sm border border-primary bg-primary/15" />
                Activo (habilitado)
              </span>
              <span class="inline-flex items-center gap-2 font-medium text-muted-foreground">
                <span class="h-3.5 w-3.5 rounded-sm border border-border bg-muted" />
                Inactivo (inhabilitado)
              </span>
            </div>
            <span class="inline-flex items-center gap-1.5 text-muted-foreground">
              <Info class="w-3.5 h-3.5 text-primary shrink-0" />
              La capacidad total se edita únicamente desde «Editar bus».
            </span>
          </div>

          <!-- Chassis Decks Grid -->
          <div
            class="grid gap-6"
            :class="floorDecks.length > 1 ? 'grid-cols-1 lg:grid-cols-2' : 'grid-cols-1 max-w-md mx-auto'"
          >
            <section
              v-for="deck in floorDecks"
              :key="deck.floor"
              class="rounded-2xl border border-border bg-background p-4 space-y-3 shadow-xs"
              :data-test="`seat-deck-floor-${deck.floor}`"
            >
              <div class="flex items-center justify-between border-b border-border pb-2.5">
                <div class="flex items-center gap-2">
                  <Disc v-if="deck.floor === 1" class="w-4 h-4 text-primary" />
                  <h3 class="text-sm font-bold text-foreground">{{ deck.label }}</h3>
                </div>
                <span class="text-xs font-medium text-muted-foreground tabular-nums">
                  {{ deck.activeSeats }} / {{ deck.totalSeats }} activos
                </span>
              </div>

              <!-- Cockpit indicator on Floor 1 -->
              <div
                v-if="deck.floor === 1"
                class="flex items-center justify-between rounded-lg border border-dashed border-border bg-muted/30 px-3 py-1.5 text-[11px] uppercase tracking-wider text-muted-foreground"
              >
                <span>Cabina · Conductor</span>
                <span>Entrada</span>
              </div>

              <!-- 2 + Aisle + 2 Rows -->
              <div class="space-y-2 pt-1">
                <div
                  v-for="row in deck.rows"
                  :key="row.rowIndex"
                  class="grid grid-cols-[1fr_1fr_2rem_1fr_1fr] items-center gap-2"
                  :data-test="`deck-${deck.floor}-row-${row.rowIndex}`"
                >
                  <!-- Left 2 seats -->
                  <template v-for="(seat, leftIdx) in row.leftSide" :key="`L-${leftIdx}`">
                    <button
                      v-if="seat"
                      type="button"
                      class="min-h-11 rounded-xl border px-2 py-1.5 flex flex-col items-center justify-center transition-colors cursor-pointer focus:outline-none focus:ring-2 focus:ring-ring disabled:opacity-50"
                      :class="
                        seat.is_active
                          ? 'border-primary/40 bg-primary/10 text-foreground hover:bg-primary/20'
                          : 'border-border bg-muted text-muted-foreground hover:bg-muted/80'
                      "
                      :disabled="togglingSeatNumber !== null"
                      :aria-label="`Asiento ${seat.seat_number} (${seat.is_active ? 'Activo' : 'Inactivo'})`"
                      :data-test="`seat-btn-${seat.seat_number}`"
                      @click="toggleSeat(seat)"
                    >
                      <span
                        class="text-xs font-mono font-bold tabular-nums"
                        :class="{ 'line-through': !seat.is_active }"
                      >
                        {{ seat.seat_number }}
                      </span>
                      <span class="text-[10px] leading-tight">
                        {{ seat.is_active ? 'Activo' : 'Inactivo' }}
                      </span>
                    </button>
                    <div v-else class="min-h-11 rounded-xl border border-transparent" />
                  </template>

                  <!-- Central Aisle -->
                  <div class="text-center text-[10px] font-mono text-muted-foreground/70 tabular-nums select-none">
                    F{{ row.rowIndex }}
                  </div>

                  <!-- Right 2 seats -->
                  <template v-for="(seat, rightIdx) in row.rightSide" :key="`R-${rightIdx}`">
                    <button
                      v-if="seat"
                      type="button"
                      class="min-h-11 rounded-xl border px-2 py-1.5 flex flex-col items-center justify-center transition-colors cursor-pointer focus:outline-none focus:ring-2 focus:ring-ring disabled:opacity-50"
                      :class="
                        seat.is_active
                          ? 'border-primary/40 bg-primary/10 text-foreground hover:bg-primary/20'
                          : 'border-border bg-muted text-muted-foreground hover:bg-muted/80'
                      "
                      :disabled="togglingSeatNumber !== null"
                      :aria-label="`Asiento ${seat.seat_number} (${seat.is_active ? 'Activo' : 'Inactivo'})`"
                      :data-test="`seat-btn-${seat.seat_number}`"
                      @click="toggleSeat(seat)"
                    >
                      <span
                        class="text-xs font-mono font-bold tabular-nums"
                        :class="{ 'line-through': !seat.is_active }"
                      >
                        {{ seat.seat_number }}
                      </span>
                      <span class="text-[10px] leading-tight">
                        {{ seat.is_active ? 'Activo' : 'Inactivo' }}
                      </span>
                    </button>
                    <div v-else class="min-h-11 rounded-xl border border-transparent" />
                  </template>
                </div>
              </div>
            </section>
          </div>
        </template>
      </div>

      <!-- Footer -->
      <div class="flex items-center justify-between border-t border-border px-6 py-4 bg-muted/20">
        <span class="text-xs text-muted-foreground tabular-nums">
          Mínimo operativo requerido: {{ minActiveSeats }} asientos activos
        </span>
        <Button type="button" variant="outline" class="rounded-xl cursor-pointer" @click="emit('close')">
          Cerrar
        </Button>
      </div>
    </div>
  </div>
</template>
