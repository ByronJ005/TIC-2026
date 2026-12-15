<script setup lang="ts">
import {
  Armchair,
  Bus,
  CalendarClock,
  ChevronRight,
  Clock,
  Loader2,
  MapPin,
  Route as RouteIcon,
  X,
} from '@lucide/vue'
import { Button } from '@/components/ui/button'
import {
  formatDurationMinutes,
  formatEcuadorDateTime,
  formatTarifa,
  PUBLIC_BUS_TYPE_LABELS,
  RUTA_DIRECTA_LABEL,
} from '@/lib/reservas-validators'
import type { PublicTripDetailResponse, PublicTripItem } from '@/services/catalogo.service'

defineProps<{
  trip: PublicTripDetailResponse | null
  isLoading: boolean
  errorMessage: string | null
}>()

defineEmits<{
  close: []
  'select-seats': [trip: PublicTripItem]
}>()
</script>

<template>
  <Teleport to="body">
    <div
      class="fixed inset-0 z-50 flex items-center justify-center bg-background/80 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="trip-detail-modal-title"
      data-test="trip-detail-modal"
    >
      <div
        class="flex max-h-[85vh] w-full max-w-xl flex-col overflow-hidden rounded-2xl border border-border bg-card text-card-foreground shadow-xl"
      >
        <div class="flex items-start justify-between gap-4 border-b border-border px-6 py-4">
          <div>
            <h2 id="trip-detail-modal-title" class="text-lg font-bold text-foreground">
              Detalle del turno
            </h2>
            <p v-if="trip" class="text-xs text-muted-foreground">
              {{ trip.cooperativa_name }} · Unidad #{{ trip.bus_number }}
            </p>
          </div>
          <Button
            variant="ghost"
            size="icon"
            class="h-8 w-8 rounded-lg cursor-pointer"
            aria-label="Cerrar detalle del turno"
            @click="$emit('close')"
          >
            <X class="h-4 w-4" />
          </Button>
        </div>

        <div class="flex-1 overflow-y-auto p-6 space-y-5">
          <div
            v-if="isLoading"
            role="status"
            class="flex items-center justify-center gap-2 py-10 text-sm text-muted-foreground"
          >
            <Loader2 class="h-4 w-4 animate-spin" />
            <span>Cargando detalle del turno…</span>
          </div>

          <div
            v-else-if="errorMessage"
            role="alert"
            class="rounded-xl border border-destructive/40 bg-destructive/10 p-4 text-sm text-destructive"
          >
            {{ errorMessage }}
          </div>

          <template v-else-if="trip">
            <!-- Route & Times -->
            <div class="grid grid-cols-1 gap-3 rounded-xl border border-border bg-muted/30 p-4 sm:grid-cols-2">
              <div class="space-y-1">
                <p class="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                  Origen y salida
                </p>
                <p class="text-sm font-bold text-foreground">{{ trip.origin_name }}</p>
                <p class="flex items-center gap-1 text-xs text-muted-foreground tabular-nums">
                  <CalendarClock class="h-3.5 w-3.5" />
                  {{ formatEcuadorDateTime(trip.departure_at) }}
                </p>
              </div>

              <div class="space-y-1">
                <p class="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                  Destino y llegada estimada
                </p>
                <p class="text-sm font-bold text-foreground">{{ trip.destination_name }}</p>
                <p class="flex items-center gap-1 text-xs text-muted-foreground tabular-nums">
                  <Clock class="h-3.5 w-3.5" />
                  {{ formatEcuadorDateTime(trip.estimated_arrival_at) }}
                </p>
              </div>
            </div>

            <!-- Unit, Distance, Fare -->
            <div class="grid grid-cols-2 gap-3 text-xs sm:grid-cols-3">
              <div class="rounded-xl border border-border bg-background p-3">
                <p class="text-muted-foreground">Duración / Distancia</p>
                <p class="mt-1 font-semibold text-foreground tabular-nums">
                  {{ formatDurationMinutes(trip.estimated_time_minutes) }} · {{ trip.distance_km }} km
                </p>
              </div>

              <div class="rounded-xl border border-border bg-background p-3">
                <p class="text-muted-foreground">Unidad</p>
                <p class="mt-1 flex items-center gap-1 font-semibold text-foreground">
                  <Bus class="h-3.5 w-3.5 text-primary" />
                  #{{ trip.bus_number }} · {{ PUBLIC_BUS_TYPE_LABELS[trip.bus_type] }}
                </p>
                <p v-if="trip.bus_brand" class="text-[11px] text-muted-foreground">
                  {{ trip.bus_brand }}
                </p>
              </div>

              <div class="col-span-2 rounded-xl border border-border bg-background p-3 sm:col-span-1">
                <p class="text-muted-foreground">Tarifa ({{ trip.service_category }})</p>
                <p class="mt-1 font-bold text-foreground tabular-nums">
                  {{ formatTarifa(trip.effective_price) }}
                </p>
                <p
                  v-if="trip.base_price !== null && trip.surcharge_percentage !== null"
                  class="text-[11px] text-muted-foreground tabular-nums"
                >
                  Base: {{ formatTarifa(trip.base_price) }} (+{{ trip.surcharge_percentage }}%)
                </p>
              </div>
            </div>

            <!-- Intermediate Stops -->
            <div class="space-y-2.5">
              <h3 class="flex items-center gap-1.5 text-sm font-semibold text-foreground">
                <RouteIcon class="h-4 w-4 text-primary" />
                <span>Ciudades intermedias por las que pasa el turno</span>
              </h3>

              <div
                v-if="trip.stops.length === 0"
                data-test="direct-route-message"
                class="rounded-xl border border-dashed border-border bg-muted/30 px-4 py-3 text-sm text-muted-foreground"
              >
                {{ RUTA_DIRECTA_LABEL }}
              </div>

              <ol v-else data-test="intermediate-stops-list" class="space-y-2">
                <li
                  v-for="(stop, idx) in trip.stops"
                  :key="stop.id"
                  class="flex items-center gap-2.5 rounded-xl border border-border bg-background px-3.5 py-2 text-sm text-foreground"
                >
                  <span
                    class="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-primary/15 text-xs font-bold text-primary tabular-nums"
                  >
                    {{ idx + 1 }}
                  </span>
                  <MapPin class="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                  <span>{{ stop.locality_name }}</span>
                </li>
              </ol>
            </div>
          </template>
        </div>

        <div
          v-if="trip"
          class="flex items-center justify-between gap-3 border-t border-border bg-muted/20 px-6 py-4"
        >
          <span class="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground tabular-nums">
            <Armchair class="h-4 w-4" />
            <template v-if="trip.is_sold_out">Agotado (0 asientos libres)</template>
            <template v-else>
              {{ trip.available_seats }} libres de {{ trip.total_seats }}
            </template>
          </span>

          <div class="flex items-center gap-2">
            <Button variant="outline" size="sm" class="rounded-xl cursor-pointer" @click="$emit('close')">
              Cerrar
            </Button>
            <Button
              size="sm"
              data-test="detail-select-seats-btn"
              class="gap-1 rounded-xl cursor-pointer"
              :disabled="trip.is_sold_out"
              @click="$emit('select-seats', trip)"
            >
              <span>{{ trip.is_sold_out ? 'Agotado' : 'Seleccionar asientos' }}</span>
              <ChevronRight v-if="!trip.is_sold_out" class="h-4 w-4" />
            </Button>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>
