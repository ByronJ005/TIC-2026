<script setup lang="ts">
import {
  AlertCircle,
  Armchair,
  ArrowLeft,
  Bus,
  DoorOpen,
  Loader2,
  UserCheck,
} from '@lucide/vue'
import { Button } from '@/components/ui/button'
import { useSeatMapView } from '@/composables/useSeatMapView'
import {
  formatDurationMinutes,
  formatEcuadorTime,
  formatTarifa,
  PUBLIC_BUS_TYPE_LABELS,
  PUBLIC_SEAT_STATUS_LABELS,
} from '@/lib/reservas-validators'
import type { PublicSeatStatus } from '@/services/catalogo.service'

const {
  selectedTripForSeats,
  seatMap,
  floorDecks,
  isLoadingSeatMap,
  seatMapError,
  backToDepartures,
} = useSeatMapView()

function getSeatClasses(status: PublicSeatStatus): string {
  switch (status) {
    case 'DISPONIBLE':
      return 'border-secondary/60 bg-secondary/20 text-foreground'
    case 'RESERVADO':
      return 'border-destructive/50 bg-destructive/15 text-destructive'
    case 'VENDIDO':
      return 'border-border bg-muted text-muted-foreground'
    case 'BLOQUEADO':
      return 'border-border/60 bg-muted/40 text-muted-foreground/60 opacity-60 line-through'
  }
}
</script>

<template>
  <section class="space-y-5" aria-label="Croquis de asientos del turno">
    <!-- Trip Summary Header Banner -->
    <div
      v-if="selectedTripForSeats"
      data-test="seat-map-header"
      class="overflow-hidden rounded-2xl border border-border bg-card"
    >
      <div class="flex flex-col justify-between gap-4 p-5 lg:flex-row lg:items-center">
        <div class="flex items-start gap-3">
          <span
            class="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-primary text-primary-foreground"
          >
            <Bus class="h-5 w-5" />
          </span>
          <div class="space-y-1">
            <div class="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
              <span class="font-semibold uppercase text-primary">
                {{ selectedTripForSeats.cooperativa_name }}
              </span>
              <span>·</span>
              <span>
                Unidad #{{ selectedTripForSeats.bus_number }} ·
                {{ PUBLIC_BUS_TYPE_LABELS[selectedTripForSeats.bus_type] }}
                <template v-if="selectedTripForSeats.bus_brand">
                  · {{ selectedTripForSeats.bus_brand }}
                </template>
              </span>
              <span
                class="rounded-full px-2 py-0.5 text-[11px] font-semibold"
                :class="
                  selectedTripForSeats.service_category === 'VIP'
                    ? 'bg-accent text-accent-foreground'
                    : 'bg-muted text-muted-foreground'
                "
              >
                {{ selectedTripForSeats.service_category }}
              </span>
            </div>
            <h2 class="text-lg font-bold text-foreground">
              {{ selectedTripForSeats.origin_name }} → {{ selectedTripForSeats.destination_name }}
            </h2>
          </div>
        </div>

        <div class="flex flex-wrap items-center gap-2.5">
          <div class="rounded-xl border border-border bg-muted/30 px-3.5 py-2">
            <p class="text-[11px] font-semibold uppercase text-muted-foreground">Salida</p>
            <p class="text-sm font-bold text-foreground tabular-nums">
              {{ formatEcuadorTime(selectedTripForSeats.departure_at) }}
            </p>
          </div>
          <div class="rounded-xl border border-border bg-muted/30 px-3.5 py-2">
            <p class="text-[11px] font-semibold uppercase text-muted-foreground">Tiempo est.</p>
            <p class="text-sm font-bold text-foreground tabular-nums">
              {{ formatDurationMinutes(selectedTripForSeats.estimated_time_minutes) }}
            </p>
          </div>
          <div class="rounded-xl bg-primary px-3.5 py-2 text-primary-foreground">
            <p class="text-[11px] font-semibold uppercase opacity-85">Tarifa</p>
            <p class="text-base font-bold tabular-nums">
              {{ formatTarifa(selectedTripForSeats.effective_price) }}
            </p>
          </div>
        </div>
      </div>
    </div>

    <!-- Loading / Error -->
    <div
      v-if="isLoadingSeatMap"
      role="status"
      class="flex items-center justify-center gap-2 py-12 text-sm text-muted-foreground"
    >
      <Loader2 class="h-5 w-5 animate-spin" />
      <span>Cargando croquis de asientos…</span>
    </div>

    <div
      v-else-if="seatMapError"
      role="alert"
      class="flex items-center gap-2 rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
    >
      <AlertCircle class="h-4 w-4 shrink-0" />
      <span>{{ seatMapError }}</span>
    </div>

    <template v-else-if="seatMap">
      <!-- Legend -->
      <div class="rounded-2xl border border-border bg-card p-4">
        <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
          <p class="text-xs font-semibold uppercase text-muted-foreground">
            Guía de estados de asientos
          </p>
          <p class="text-xs text-muted-foreground tabular-nums">
            {{ seatMap.available_seats }} disponibles · {{ seatMap.reserved_seats }} reservados ·
            {{ seatMap.sold_seats }} confirmados · {{ seatMap.unavailable_seats }} no disponibles
          </p>
        </div>

        <div class="grid grid-cols-2 gap-2.5 text-xs sm:grid-cols-4">
          <div class="flex items-center gap-2 rounded-xl border border-border bg-background p-2.5">
            <span class="h-4 w-4 shrink-0 rounded-sm border border-secondary/60 bg-secondary/20" />
            <span class="font-medium text-foreground">Disponible</span>
          </div>
          <div class="flex items-center gap-2 rounded-xl border border-border bg-background p-2.5">
            <span class="h-4 w-4 shrink-0 rounded-sm border border-destructive/50 bg-destructive/15" />
            <span class="font-medium text-foreground">Reservado</span>
          </div>
          <div class="flex items-center gap-2 rounded-xl border border-border bg-background p-2.5">
            <span class="h-4 w-4 shrink-0 rounded-sm border border-border bg-muted" />
            <span class="font-medium text-foreground">Confirmado</span>
          </div>
          <div class="flex items-center gap-2 rounded-xl border border-border bg-background p-2.5">
            <span
              class="h-4 w-4 shrink-0 rounded-sm border border-border/60 bg-muted/40 opacity-60"
            />
            <span class="font-medium text-foreground">No disponible</span>
          </div>
        </div>
      </div>

      <!-- Floor Decks (Read-only Croquis) -->
      <div class="flex flex-wrap justify-center gap-6 rounded-2xl border border-border bg-card p-6">
        <section
          v-for="deck in floorDecks"
          :key="deck.floor"
          data-test="seat-floor-deck"
          class="w-full max-w-md space-y-4 rounded-2xl border border-border bg-muted/25 p-4"
        >
          <div class="flex items-center justify-between border-b border-border pb-2.5">
            <h3 class="text-xs font-bold uppercase tracking-wide text-foreground">
              {{ deck.label }}
            </h3>
            <span class="text-xs text-muted-foreground tabular-nums">
              {{ deck.availableSeats }} libres de {{ deck.totalSeats }}
            </span>
          </div>

          <div v-if="deck.floor === 1" class="grid grid-cols-2 gap-2 text-xs">
            <div class="flex items-center gap-1.5 rounded-lg border border-border bg-card px-3 py-2">
              <UserCheck class="h-4 w-4 text-primary" />
              <span class="font-medium text-foreground">Conductor</span>
            </div>
            <div class="flex items-center gap-1.5 rounded-lg border border-border bg-card px-3 py-2">
              <DoorOpen class="h-4 w-4 text-muted-foreground" />
              <span class="font-medium text-foreground">Puerta de acceso</span>
            </div>
          </div>

          <div class="grid grid-cols-5 gap-1.5 text-center text-[11px] font-medium text-muted-foreground">
            <span>Ventana</span>
            <span>Pasillo</span>
            <span class="uppercase">Pasillo</span>
            <span>Pasillo</span>
            <span>Ventana</span>
          </div>

          <div class="space-y-2">
            <div
              v-for="row in deck.rows"
              :key="row.rowIndex"
              class="grid grid-cols-5 items-center gap-1.5"
            >
              <!-- Left side (2 seats) -->
              <template v-for="(seat, idx) in row.leftSide" :key="`l-${idx}`">
                <div
                  v-if="seat"
                  data-test="public-seat-cell"
                  :data-seat-number="seat.seat_number"
                  :data-seat-status="seat.status"
                  class="flex h-11 flex-col items-center justify-center rounded-lg border text-xs font-semibold tabular-nums select-none"
                  :class="getSeatClasses(seat.status)"
                  :title="`Asiento ${seat.seat_number} · ${PUBLIC_SEAT_STATUS_LABELS[seat.status]}`"
                  :aria-label="`Asiento ${seat.seat_number}, ${PUBLIC_SEAT_STATUS_LABELS[seat.status]}`"
                >
                  <Armchair class="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{{ seat.seat_number }}</span>
                </div>
                <span v-else class="h-11" />
              </template>

              <!-- Center aisle -->
              <span class="h-11" aria-hidden="true" />

              <!-- Right side (2 seats) -->
              <template v-for="(seat, idx) in row.rightSide" :key="`r-${idx}`">
                <div
                  v-if="seat"
                  data-test="public-seat-cell"
                  :data-seat-number="seat.seat_number"
                  :data-seat-status="seat.status"
                  class="flex h-11 flex-col items-center justify-center rounded-lg border text-xs font-semibold tabular-nums select-none"
                  :class="getSeatClasses(seat.status)"
                  :title="`Asiento ${seat.seat_number} · ${PUBLIC_SEAT_STATUS_LABELS[seat.status]}`"
                  :aria-label="`Asiento ${seat.seat_number}, ${PUBLIC_SEAT_STATUS_LABELS[seat.status]}`"
                >
                  <Armchair class="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{{ seat.seat_number }}</span>
                </div>
                <span v-else class="h-11" />
              </template>
            </div>
          </div>
        </section>
      </div>
    </template>

    <!-- Back action -->
    <div class="flex items-center justify-start">
      <Button
        type="button"
        variant="outline"
        data-test="back-to-salidas-btn"
        class="gap-1.5 rounded-xl cursor-pointer"
        @click="backToDepartures"
      >
        <ArrowLeft class="h-4 w-4" />
        <span>Volver a salidas</span>
      </Button>
    </div>
  </section>
</template>
