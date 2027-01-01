<script setup lang="ts">
import { ChevronRight } from '@lucide/vue'
import type { BookingStep } from '@/stores/reservas.store'

defineProps<{
  currentStep: BookingStep
  canGoToStep2?: boolean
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

    <button
      v-if="currentStep === 3 || canGoToStep2"
      type="button"
      data-test="breadcrumb-step-2"
      class="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 transition-colors cursor-pointer"
      :class="
        currentStep === 2
          ? 'bg-primary text-primary-foreground font-semibold'
          : 'text-muted-foreground hover:bg-muted hover:text-foreground'
      "
      :aria-current="currentStep === 2 ? 'step' : undefined"
      @click="$emit('select-step', 2)"
    >
      <span class="tabular-nums">2.</span>
      <span>Asientos</span>
    </button>
    <span
      v-else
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
      :aria-current="currentStep === 3 ? 'step' : undefined"
      :aria-disabled="currentStep < 3 ? 'true' : undefined"
      class="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1"
      :class="
        currentStep === 3
          ? 'bg-primary text-primary-foreground font-semibold'
          : 'text-muted-foreground/70'
      "
    >
      <span class="tabular-nums">3.</span>
      <span>Ocupantes y confirmación</span>
    </span>
  </nav>
</template>
