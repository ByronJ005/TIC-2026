<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Armchair } from '@lucide/vue'
import { Button } from '@/components/ui/button'
import TurnosDialog from './TurnosDialog.vue'
import { useTripSeats } from '@/composables/useTripAssignment'
import { MIN_ASIENTOS_NO_BLOQUEADOS, TRIP_SEAT_STATUS_LABELS } from '@/lib/turnos-validators'
import type { TripItem } from '@/services/turnos.service'
import { useTurnosStore } from '@/stores/turnos.store'

const props = defineProps<{ trip: TripItem; readonly?: boolean }>()
defineEmits<{ close: [] }>()
const store = useTurnosStore()
const {
  seatMap,
  floorDecks,
  isLoading,
  activeSeatActionNumber,
  errorMessage,
  isAtMinimumNonBlocked,
  blockSeat,
  unblockSeat,
  loadTripSeats,
  clearSeatError,
} = useTripSeats(store.syncTripSeatCounts)
const seatNumber = ref<number | null>(null)
const reason = ref('')
const selectedSeat = computed(() =>
  seatMap.value?.seats.find((seat) => seat.seat_number === seatNumber.value),
)
const isEditable = computed(() => !props.readonly && props.trip.effective_status === 'PROGRAMADO')
onMounted(() => loadTripSeats(props.trip.id))

function selectSeat(number: number) {
  seatNumber.value = number
  reason.value = ''
  clearSeatError()
}

async function submit() {
  const seat = selectedSeat.value
  if (!seat || !isEditable.value) return
  if (seat.status === 'DISPONIBLE') await blockSeat(seat.seat_number, reason.value)
  else if (seat.block_origin === 'MANUAL') await unblockSeat(seat.seat_number)
}
</script>
<template>
  <TurnosDialog
    title="Asientos del turno"
    :description="`Turno ${trip.id} · ${trip.route_name}`"
    :error="errorMessage"
    :busy="activeSeatActionNumber !== null"
    wide
    @close="$emit('close')"
  >
    <p v-if="isLoading" role="status" class="text-sm">Cargando croquis…</p>
    <template v-else-if="seatMap">
      <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
        <p class="text-sm text-muted-foreground">
          {{ seatMap.available_seats }} disponibles · {{ seatMap.blocked_seats }} bloqueados ·
          {{ seatMap.reserved_seats }} reservados · {{ seatMap.sold_seats }} vendidos
        </p>
        <div class="flex flex-wrap items-center gap-3 text-xs">
          <span class="inline-flex items-center gap-1.5 text-foreground">
            <span class="size-3 rounded-xs border border-primary/50 bg-primary/15" />
            Disponible
          </span>
          <span class="inline-flex items-center gap-1.5 text-destructive">
            <span class="size-3 rounded-xs border border-destructive/50 bg-destructive/15" />
            Bloqueado
          </span>
          <span class="inline-flex items-center gap-1.5 text-muted-foreground">
            <span class="size-3 rounded-xs border border-secondary/60 bg-secondary/25" />
            Reservado / Vendido
          </span>
        </div>
      </div>
      <div class="grid gap-5 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div class="flex flex-wrap gap-4">
          <section
            v-for="deck in floorDecks"
            :key="deck.floor"
            class="rounded-xl border border-border bg-muted/30 p-3"
          >
            <h3 class="mb-3 text-center text-sm font-medium">{{ deck.label }}</h3>
            <div class="space-y-1.5">
              <div v-for="row in deck.rows" :key="row.rowIndex" class="flex gap-3">
                <div
                  v-for="(side, index) in [row.leftSide, row.rightSide]"
                  :key="index"
                  class="flex gap-1.5"
                >
                  <template v-for="(seat, position) in side" :key="position">
                    <button
                      v-if="seat"
                      type="button"
                      class="grid size-9 place-content-center rounded-md border text-xs font-medium tabular-nums transition-colors hover:ring-2 hover:ring-ring"
                      :class="[
                        seat.status === 'DISPONIBLE'
                          ? 'border-primary/40 bg-primary/10 text-foreground hover:bg-primary/20'
                          : seat.status === 'BLOQUEADO'
                            ? 'border-destructive/40 bg-destructive/10 text-destructive line-through'
                            : 'border-secondary/50 bg-secondary/25 text-foreground',
                        seatNumber === seat.seat_number && 'ring-2 ring-ring',
                      ]"
                      :aria-label="`Asiento ${seat.seat_number}, ${TRIP_SEAT_STATUS_LABELS[seat.status]}`"
                      :aria-pressed="seatNumber === seat.seat_number"
                      @click="selectSeat(seat.seat_number)"
                    >
                      <Armchair class="mx-auto size-3" aria-hidden="true" />{{ seat.seat_number }}
                    </button>
                    <span v-else class="size-9" />
                  </template>
                </div>
              </div>
            </div>
          </section>
        </div>
        <form
          v-if="selectedSeat"
          class="turnos-fields space-y-3 rounded-xl border border-border p-4"
          @submit.prevent="submit"
        >
          <p class="text-sm font-semibold">
            Asiento {{ selectedSeat.seat_number }} ·
            {{ TRIP_SEAT_STATUS_LABELS[selectedSeat.status] }}
          </p>
          <p v-if="selectedSeat.block_reason" class="text-sm text-muted-foreground">
            {{ selectedSeat.block_reason }}
          </p>
          <template v-if="isEditable && selectedSeat.status === 'DISPONIBLE'">
            <p v-if="isAtMinimumNonBlocked" class="text-sm text-muted-foreground">
              El turno debe conservar al menos {{ MIN_ASIENTOS_NO_BLOQUEADOS }} asientos sin
              bloquear.
            </p>
            <label v-else
              >Motivo del bloqueo <textarea v-model="reason" maxlength="200" required rows="2" />
            </label>
            <Button
              type="submit"
              variant="outline"
              :disabled="isAtMinimumNonBlocked || activeSeatActionNumber !== null"
              >Bloquear asiento</Button
            >
          </template>
          <Button
            v-else-if="isEditable && selectedSeat.block_origin === 'MANUAL'"
            type="submit"
            variant="outline"
            :disabled="activeSeatActionNumber !== null"
            >Desbloquear asiento</Button
          >
        </form>
        <p v-else class="text-sm text-muted-foreground">
          Seleccione un asiento para ver su estado.
        </p>
      </div>
    </template>
  </TurnosDialog>
</template>
