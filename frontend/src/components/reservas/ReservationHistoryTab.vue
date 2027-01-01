<script setup lang="ts">
import { onMounted } from 'vue'
import {
  AlertCircle,
  Armchair,
  Clock,
  Loader2,
  RefreshCw,
  Ticket,
} from '@lucide/vue'
import { Button } from '@/components/ui/button'
import {
  useReservationHistory,
  type HistoryStatusFilter,
} from '@/composables/useReservationHistory'
import {
  formatEcuadorDateTime,
  formatTarifa,
  RESERVATION_STATUS_LABELS,
} from '@/lib/reservas-validators'
import type { ReservationStatus } from '@/services/reservas.service'

const {
  filteredReservations,
  statusFilter,
  activeSeatCount,
  activeReservedTotal,
  isLoadingHistory,
  historyError,
  loadMyReservations,
} = useReservationHistory()

const filterOptions: { id: HistoryStatusFilter; label: string }[] = [
  { id: 'ALL', label: 'Todas' },
  { id: 'RESERVADA', label: 'Reservadas' },
  { id: 'CONFIRMADA', label: 'Confirmadas' },
  { id: 'EXPIRADA', label: 'Expiradas' },
  { id: 'CANCELADA', label: 'Canceladas' },
]

function getStatusBadgeClasses(status: ReservationStatus): string {
  switch (status) {
    case 'RESERVADA':
      return 'bg-accent text-accent-foreground'
    case 'CONFIRMADA':
      return 'bg-secondary text-secondary-foreground'
    case 'EXPIRADA':
      return 'bg-muted text-muted-foreground'
    case 'CANCELADA':
      return 'bg-destructive/15 text-destructive'
  }
}

onMounted(() => {
  void loadMyReservations()
})
</script>

<template>
  <section data-test="reservation-history-tab" class="space-y-5" aria-label="Historial de reservas">
    <!-- Top Stats & Refresh -->
    <div class="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
      <div>
        <h2 class="text-lg font-bold text-foreground">Mis Reservas</h2>
        <p class="text-xs text-muted-foreground">
          Consulta tus reservas registradas, su estado vigente y el plazo límite de pago en ventanilla.
        </p>
      </div>

      <div class="flex flex-wrap items-center gap-2.5">
        <div class="flex items-center gap-2 rounded-xl border border-border bg-card px-3.5 py-2">
          <Armchair class="h-4 w-4 text-primary" aria-hidden="true" />
          <div>
            <p class="text-[11px] text-muted-foreground">Asientos vigentes</p>
            <p class="text-sm font-bold text-foreground tabular-nums">
              {{ activeSeatCount }} {{ activeSeatCount === 1 ? 'pasaje' : 'pasajes' }}
            </p>
          </div>
        </div>
        <div class="flex items-center gap-2 rounded-xl border border-border bg-card px-3.5 py-2">
          <Ticket class="h-4 w-4 text-primary" aria-hidden="true" />
          <div>
            <p class="text-[11px] text-muted-foreground">Pendiente en ventanilla</p>
            <p class="text-sm font-bold text-foreground tabular-nums">
              {{ formatTarifa(activeReservedTotal) }}
            </p>
          </div>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          class="gap-1.5 rounded-xl cursor-pointer"
          :disabled="isLoadingHistory"
          @click="loadMyReservations"
        >
          <RefreshCw class="h-3.5 w-3.5" :class="{ 'animate-spin': isLoadingHistory }" />
          <span>Actualizar</span>
        </Button>
      </div>
    </div>

    <!-- Filter Chips -->
    <div class="inline-flex flex-wrap gap-1 rounded-xl border border-border bg-muted/40 p-1">
      <button
        v-for="opt in filterOptions"
        :key="opt.id"
        type="button"
        :data-test="`history-filter-${opt.id.toLowerCase()}`"
        class="rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors cursor-pointer"
        :class="
          statusFilter === opt.id
            ? 'bg-card text-foreground shadow-xs'
            : 'text-muted-foreground hover:text-foreground'
        "
        @click="statusFilter = opt.id"
      >
        {{ opt.label }}
      </button>
    </div>

    <!-- Loading / Error / Empty -->
    <div
      v-if="isLoadingHistory"
      role="status"
      class="flex items-center justify-center gap-2 py-12 text-sm text-muted-foreground"
    >
      <Loader2 class="h-5 w-5 animate-spin" />
      <span>Cargando tus reservas…</span>
    </div>

    <div
      v-else-if="historyError"
      role="alert"
      class="flex items-center gap-2 rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
    >
      <AlertCircle class="h-4 w-4 shrink-0" />
      <span>{{ historyError }}</span>
    </div>

    <div
      v-else-if="filteredReservations.length === 0"
      data-test="history-empty-state"
      class="flex flex-col items-center justify-center gap-2 rounded-2xl border border-dashed border-border bg-card px-6 py-12 text-center"
    >
      <Ticket class="h-8 w-8 text-muted-foreground" />
      <h3 class="text-sm font-bold text-foreground">No se encontraron reservas</h3>
      <p class="max-w-md text-xs text-muted-foreground">
        Cuando registres una reserva en la pestaña Reservar aparecerá aquí con su código y estado actualizado.
      </p>
    </div>

    <!-- Reservation Cards -->
    <div v-else class="space-y-4">
      <article
        v-for="res in filteredReservations"
        :key="res.id"
        data-test="history-reservation-card"
        :data-status="res.status"
        class="grid grid-cols-1 overflow-hidden rounded-2xl border border-border bg-card lg:grid-cols-12"
      >
        <div class="space-y-3 border-b border-dashed border-border p-5 lg:col-span-8 lg:border-r lg:border-b-0">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="flex flex-wrap items-center gap-2">
              <span class="rounded-lg bg-primary/15 px-2.5 py-0.5 text-xs font-bold uppercase text-primary">
                {{ res.cooperativa_name }}
              </span>
              <span class="text-xs font-bold text-foreground tabular-nums">{{ res.code }}</span>
              <span class="text-xs text-muted-foreground">· Unidad #{{ res.bus_number }}</span>
            </div>

            <span
              data-test="history-status-badge"
              class="rounded-full px-2.5 py-0.5 text-xs font-bold"
              :class="getStatusBadgeClasses(res.status)"
            >
              {{ RESERVATION_STATUS_LABELS[res.status] }}
            </span>
          </div>

          <div class="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p class="text-[11px] font-semibold uppercase text-muted-foreground">Ruta</p>
              <p class="text-base font-bold text-foreground">
                {{ res.origin_name }} → {{ res.destination_name }}
              </p>
              <p class="text-xs text-muted-foreground tabular-nums">
                Salida: {{ formatEcuadorDateTime(res.departure_at) }}
              </p>
            </div>

            <div class="flex flex-wrap items-center gap-1.5">
              <span class="text-xs text-muted-foreground">Asientos:</span>
              <span
                v-for="pax in res.passengers"
                :key="pax.id"
                class="rounded-lg bg-primary px-2 py-0.5 text-xs font-bold text-primary-foreground tabular-nums"
              >
                {{ pax.seat_number }}
              </span>
            </div>
          </div>
        </div>

        <div class="flex flex-col justify-between gap-3 bg-muted/25 p-5 lg:col-span-4">
          <div class="flex items-center justify-between">
            <span class="text-xs font-semibold text-muted-foreground">Total pasaje</span>
            <span class="text-xl font-bold text-primary tabular-nums">
              {{ formatTarifa(res.total_amount) }}
            </span>
          </div>

          <div class="flex items-start gap-2 text-xs text-muted-foreground">
            <Clock class="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
            <span class="tabular-nums">
              Plazo de pago: {{ formatEcuadorDateTime(res.payment_closes_at) }}
            </span>
          </div>

          <p class="text-[11px] text-muted-foreground">
            {{ res.seat_count }} {{ res.seat_count === 1 ? 'ocupante' : 'ocupantes' }} · Registrada el
            {{ formatEcuadorDateTime(res.created_at) }}
          </p>
        </div>
      </article>
    </div>
  </section>
</template>
