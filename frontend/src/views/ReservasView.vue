<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { Building2, Clock, History, Ticket } from '@lucide/vue'
import CooperativasDirectoryTab from '@/components/reservas/CooperativasDirectoryTab.vue'
import ReservasBreadcrumb from '@/components/reservas/ReservasBreadcrumb.vue'
import TripSearchStep from '@/components/reservas/TripSearchStep.vue'
import TripSeatMapStep from '@/components/reservas/TripSeatMapStep.vue'
import { useReservasStore, type BookingStep, type ReservasTab } from '@/stores/reservas.store'

const store = useReservasStore()
const { activeTab, bookingStep } = storeToRefs(store)

const tabs: { id: ReservasTab; label: string; icon: unknown }[] = [
  { id: 'reservar', label: 'Reservar', icon: Ticket },
  { id: 'historial', label: 'Historial', icon: History },
  { id: 'cooperativas', label: 'Cooperativas', icon: Building2 },
]

function handleStepSelect(step: BookingStep) {
  if (step === 1) {
    store.backToDepartures()
  }
}
</script>

<template>
  <div class="space-y-6">
    <!-- Page Header -->
    <header class="space-y-1">
      <h1 class="text-2xl font-bold tracking-tight text-foreground">Reservas</h1>
      <p class="text-sm text-muted-foreground">
        Consulta turnos disponibles, revisa detalles de ruta y visualiza los asientos de cada unidad.
      </p>
    </header>

    <!-- Tabs -->
    <div
      role="tablist"
      aria-label="Secciones de Reservas"
      class="inline-flex flex-wrap gap-1 rounded-2xl border border-border bg-muted/40 p-1"
    >
      <button
        v-for="tab in tabs"
        :key="tab.id"
        type="button"
        role="tab"
        :data-test="`reservas-tab-${tab.id}`"
        :aria-selected="activeTab === tab.id"
        class="inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition-colors cursor-pointer"
        :class="
          activeTab === tab.id
            ? 'bg-primary text-primary-foreground shadow-xs'
            : 'text-muted-foreground hover:bg-card hover:text-foreground'
        "
        @click="activeTab = tab.id"
      >
        <component :is="tab.icon" class="h-4 w-4" aria-hidden="true" />
        <span>{{ tab.label }}</span>
      </button>
    </div>

    <!-- Tab 1: Reservar -->
    <div v-if="activeTab === 'reservar'" class="space-y-5">
      <ReservasBreadcrumb :current-step="bookingStep" @select-step="handleStepSelect" />
      <TripSearchStep v-if="bookingStep === 1" />
      <TripSeatMapStep v-else />
    </div>

    <!-- Tab 2: Historial (Pending next module) -->
    <section
      v-else-if="activeTab === 'historial'"
      data-test="historial-pending-tab"
      class="flex flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-border bg-card px-6 py-14 text-center"
    >
      <span class="flex h-12 w-12 items-center justify-center rounded-2xl bg-muted text-muted-foreground">
        <Clock class="h-6 w-6" />
      </span>
      <div class="space-y-1">
        <h2 class="text-base font-bold text-foreground">Historial de reservas próximamente</h2>
        <p class="max-w-md text-sm text-muted-foreground">
          Aquí podrás consultar tus reservas activas, comprobantes y viajes realizados cuando se habilite el módulo de Reservas.
        </p>
      </div>
    </section>

    <!-- Tab 3: Cooperativas -->
    <CooperativasDirectoryTab v-else />
  </div>
</template>
