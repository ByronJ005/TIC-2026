<script setup lang="ts">
import { CalendarClock, Clock, Loader2, Route as RouteIcon, Ticket, X } from '@lucide/vue'
import { Button } from '@/components/ui/button'
import { formatWeekdaysLabel } from '@/lib/reservas-validators'
import type { PublicCooperativeItem, PublicFrequencyItem } from '@/services/catalogo.service'

defineProps<{
  cooperativa: PublicCooperativeItem
  frequencies: PublicFrequencyItem[]
  isLoading: boolean
  errorMessage: string | null
}>()

defineEmits<{
  close: []
  reserve: [frequency: PublicFrequencyItem]
}>()

function formatSchedule(freq: PublicFrequencyItem): string {
  if (freq.mode === 'HORA_FIJA') {
    return `Salida fija: ${freq.departure_time ?? '—'}`
  }
  return `${freq.start_time ?? '—'} a ${freq.end_time ?? '—'} (cada ${freq.interval_minutes ?? '—'} min)`
}
</script>

<template>
  <Teleport to="body">
    <div
      class="fixed inset-0 z-50 flex items-center justify-center bg-background/80 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="coop-frequencies-modal-title"
      data-test="cooperative-frequencies-modal"
    >
      <div
        class="flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-border bg-card text-card-foreground shadow-xl"
      >
        <div class="flex items-start justify-between gap-4 border-b border-border px-6 py-4">
          <div>
            <h2 id="coop-frequencies-modal-title" class="text-lg font-bold text-foreground">
              Frecuencias de {{ cooperativa.name }}
            </h2>
            <p class="text-xs text-muted-foreground">
              Seleccione una frecuencia para consultar sus turnos disponibles.
            </p>
          </div>
          <Button
            variant="ghost"
            size="icon"
            class="h-8 w-8 rounded-lg cursor-pointer"
            aria-label="Cerrar modal de frecuencias"
            @click="$emit('close')"
          >
            <X class="h-4 w-4" />
          </Button>
        </div>

        <div class="flex-1 overflow-y-auto p-6">
          <div
            v-if="isLoading"
            role="status"
            class="flex items-center justify-center gap-2 py-10 text-sm text-muted-foreground"
          >
            <Loader2 class="h-4 w-4 animate-spin" />
            <span>Cargando frecuencias…</span>
          </div>

          <div
            v-else-if="errorMessage"
            role="alert"
            class="rounded-xl border border-destructive/40 bg-destructive/10 p-4 text-sm text-destructive"
          >
            {{ errorMessage }}
          </div>

          <div
            v-else-if="frequencies.length === 0"
            data-test="frequencies-empty-state"
            class="flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-border bg-muted/30 px-6 py-10 text-center"
          >
            <CalendarClock class="h-8 w-8 text-muted-foreground" />
            <p class="text-sm font-medium text-foreground">
              Esta cooperativa no dispone de frecuencias activas en este momento.
            </p>
          </div>

          <div v-else class="space-y-3">
            <article
              v-for="freq in frequencies"
              :key="freq.id"
              data-test="frequency-item"
              class="flex flex-col justify-between gap-4 rounded-xl border border-border bg-background p-4 sm:flex-row sm:items-center"
            >
              <div class="space-y-1.5">
                <div class="flex flex-wrap items-center gap-2">
                  <span class="inline-flex items-center gap-1.5 text-sm font-semibold text-foreground">
                    <RouteIcon class="h-4 w-4 text-primary" />
                    {{ freq.origin_name }} → {{ freq.destination_name }}
                  </span>
                  <span
                    class="rounded-full px-2 py-0.5 text-[11px] font-semibold"
                    :class="
                      freq.service_category === 'VIP'
                        ? 'bg-accent text-accent-foreground'
                        : 'bg-muted text-muted-foreground'
                    "
                  >
                    {{ freq.service_category }}
                  </span>
                </div>

                <div class="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
                  <span class="inline-flex items-center gap-1">
                    <Clock class="h-3.5 w-3.5" />
                    {{ formatSchedule(freq) }}
                  </span>
                  <span class="inline-flex items-center gap-1">
                    <CalendarClock class="h-3.5 w-3.5" />
                    {{ formatWeekdaysLabel(freq.weekdays) }}
                  </span>
                </div>
              </div>

              <Button
                size="sm"
                data-test="frequency-reserve-btn"
                class="shrink-0 gap-1.5 rounded-xl cursor-pointer"
                @click="$emit('reserve', freq)"
              >
                <Ticket class="h-4 w-4" />
                <span>Reservar</span>
              </Button>
            </article>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>
