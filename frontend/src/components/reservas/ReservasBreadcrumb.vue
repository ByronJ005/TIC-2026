<script setup lang="ts">
import { ChevronRight } from '@lucide/vue'
import type { BookingStep } from '@/stores/reservas.store'

defineProps<{
  currentStep: BookingStep
}>()

defineEmits<{
  'select-step': [step: BookingStep]
}>()
</script>

<template>
  <nav
    aria-label="Progreso de reserva"
    class="flex flex-wrap items-center gap-1.5 rounded-xl border border-border bg-card px-4 py-2.5 text-xs font-medium"
  >
    <button
      type="button"
      data-test="breadcrumb-step-1"
      class="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 transition-colors cursor-pointer"
      :class="
        currentStep === 1
          ? 'bg-primary text-primary-foreground font-semibold'
          : 'text-muted-foreground hover:bg-muted hover:text-foreground'
      "
      :aria-current="currentStep === 1 ? 'step' : undefined"
      @click="$emit('select-step', 1)"
    >
      <span class="tabular-nums">1.</span>
      <span>Salidas</span>
    </button>

    <ChevronRight class="h-4 w-4 text-muted-foreground" aria-hidden="true" />

    <span
      data-test="breadcrumb-step-2"
      class="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1"
      :class="
        currentStep === 2
          ? 'bg-primary text-primary-foreground font-semibold'
          : 'text-muted-foreground'
      "
      :aria-current="currentStep === 2 ? 'step' : undefined"
    >
      <span class="tabular-nums">2.</span>
      <span>Asientos</span>
    </span>

    <ChevronRight class="h-4 w-4 text-muted-foreground" aria-hidden="true" />

    <span
      data-test="breadcrumb-step-3"
      aria-disabled="true"
      class="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-muted-foreground/60 cursor-not-allowed"
      title="Disponible en el módulo de Reservas"
    >
      <span class="tabular-nums">3.</span>
      <span>Ocupantes y confirmación</span>
    </span>
  </nav>
</template>
