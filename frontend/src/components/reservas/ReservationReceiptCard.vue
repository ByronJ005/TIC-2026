<script setup lang="ts">
import {
  Armchair,
  CheckCircle2,
  Clock,
  FileCheck2,
  History,
  Info,
  Ticket,
} from '@lucide/vue'
import { Button } from '@/components/ui/button'
import {
  formatEcuadorDateTime,
  formatEcuadorTime,
  formatTarifa,
  RESERVATION_STATUS_LABELS,
} from '@/lib/reservas-validators'
import type { ReservationItem } from '@/services/reservas.service'

defineProps<{
  reservation: ReservationItem
}>()

defineEmits<{
  'view-seat-map': []
  'view-history': []
}>()
</script>

<template>
  <article
    data-test="reservation-receipt-card"
    class="overflow-hidden rounded-2xl border border-border bg-card"
  >
    <!-- Success Header -->
    <div class="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-secondary/20 px-6 py-4">
      <div class="flex items-center gap-3">
        <span
          class="flex h-10 w-10 items-center justify-center rounded-xl bg-primary text-primary-foreground"
        >
          <CheckCircle2 class="h-5 w-5" />
        </span>
        <div>
          <h2 class="text-base font-bold text-foreground">Reserva registrada exitosamente</h2>
          <p class="text-xs text-muted-foreground">
            Hemos enviado una notificación a tu bandeja con los detalles de tu reserva.
          </p>
        </div>
      </div>

      <span
        data-test="receipt-status-badge"
        class="inline-flex items-center gap-1.5 rounded-full bg-accent px-3 py-1 text-xs font-bold text-accent-foreground"
      >
        <Ticket class="h-3.5 w-3.5" aria-hidden="true" />
        <span>{{ RESERVATION_STATUS_LABELS[reservation.status] }}</span>
      </span>
    </div>

    <div class="grid grid-cols-1 gap-6 p-6 lg:grid-cols-12">
      <!-- Left: Trip & Passengers breakdown -->
      <div class="space-y-4 lg:col-span-8">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p class="text-xs font-semibold uppercase text-primary">
              {{ reservation.cooperativa_name }} · Unidad #{{ reservation.bus_number }}
            </p>
            <h3 class="text-lg font-bold text-foreground">
              {{ reservation.origin_name }} → {{ reservation.destination_name }}
            </h3>
            <p class="text-xs text-muted-foreground tabular-nums">
              Salida: {{ formatEcuadorDateTime(reservation.departure_at) }} · Llegada est.:
              {{ formatEcuadorTime(reservation.estimated_arrival_at) }}
            </p>
          </div>
          <div class="rounded-xl border border-border bg-muted/40 px-3.5 py-2 text-right">
            <p class="text-[11px] font-semibold uppercase text-muted-foreground">
              Código de reserva
            </p>
            <p data-test="receipt-code" class="text-base font-bold text-foreground tabular-nums">
              {{ reservation.code }}
            </p>
          </div>
        </div>

        <div class="space-y-2 border-t border-border pt-3">
          <p class="text-xs font-semibold uppercase text-muted-foreground">
            Ocupantes y boletos asignados
          </p>
          <div class="divide-y divide-border rounded-xl border border-border">
            <div
              v-for="pax in reservation.passengers"
              :key="pax.id"
              class="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 text-xs"
            >
              <div class="space-y-0.5">
                <p class="font-semibold text-foreground">
                  {{ pax.first_name }} {{ pax.last_name }}
                  <span
                    v-if="pax.is_holder"
                    class="ml-1 rounded-full bg-primary/15 px-2 py-0.5 text-[10px] font-bold text-primary"
                  >
                    Titular
                  </span>
                </p>
                <p class="text-muted-foreground tabular-nums">
                  {{ pax.document_type }}: {{ pax.document_number }} · {{ pax.fare_name }}
                </p>
              </div>
              <div class="flex items-center gap-3">
                <span
                  class="inline-flex items-center gap-1 rounded-lg bg-primary px-2 py-0.5 font-semibold text-primary-foreground tabular-nums"
                >
                  <Armchair class="h-3 w-3" aria-hidden="true" />
                  <span>Asiento {{ pax.seat_number }}</span>
                </span>
                <span class="font-bold text-foreground tabular-nums">
                  {{ formatTarifa(pax.final_price) }}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Right: Payment deadline, total & actions -->
      <div class="flex flex-col justify-between gap-4 rounded-2xl border border-border bg-muted/30 p-5 lg:col-span-4">
        <div class="space-y-3">
          <div class="flex items-center justify-between">
            <span class="text-sm font-semibold text-foreground">Total a pagar en ventanilla</span>
            <span data-test="receipt-total" class="text-2xl font-bold text-primary tabular-nums">
              {{ formatTarifa(reservation.total_amount) }}
            </span>
          </div>

          <div class="flex items-start gap-2 rounded-xl border border-border bg-card p-3 text-xs">
            <Clock class="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
            <div>
              <p class="font-semibold text-foreground">Plazo límite de pago</p>
              <p class="text-muted-foreground tabular-nums">
                Hasta {{ formatEcuadorDateTime(reservation.payment_closes_at) }} (10 min antes de la salida).
              </p>
            </div>
          </div>

          <div class="flex items-start gap-2 text-xs text-muted-foreground">
            <Info class="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
            <p>{{ reservation.terminal_fee_notice }}</p>
          </div>

          <div
            v-if="reservation.requires_documentation_notice"
            class="flex items-start gap-2 rounded-xl border border-accent bg-accent/20 p-2.5 text-xs text-foreground"
          >
            <FileCheck2 class="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
            <p>Presenta en ventanilla la documentación de respaldo de las tarifas preferenciales.</p>
          </div>
        </div>

        <div class="space-y-2 pt-2">
          <Button
            type="button"
            data-test="receipt-view-seat-map-btn"
            class="w-full gap-1.5 rounded-xl cursor-pointer"
            @click="$emit('view-seat-map')"
          >
            <Armchair class="h-4 w-4" />
            <span>Ver croquis actualizado</span>
          </Button>
          <Button
            type="button"
            variant="outline"
            data-test="receipt-view-history-btn"
            class="w-full gap-1.5 rounded-xl cursor-pointer"
            @click="$emit('view-history')"
          >
            <History class="h-4 w-4" />
            <span>Ir a Mis reservas</span>
          </Button>
        </div>
      </div>
    </div>
  </article>
</template>
