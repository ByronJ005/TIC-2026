<script setup lang="ts">
import { onMounted } from 'vue'
import { Building2, ChevronRight, Loader2, MapPin, Phone } from '@lucide/vue'
import { useCatalogoCooperativas } from '@/composables/useCatalogoCooperativas'
import { resolveLogoUrl } from '@/services/cooperativas.service'
import CooperativeFrequenciesModal from './CooperativeFrequenciesModal.vue'

const {
  cooperatives,
  isLoadingCooperatives,
  cooperativesError,
  selectedCooperative,
  cooperativeFrequencies,
  isLoadingFrequencies,
  frequenciesError,
  loadCooperatives,
  openCooperativeFrequencies,
  closeCooperativeFrequencies,
  jumpFromFrequency,
} = useCatalogoCooperativas()

onMounted(() => {
  loadCooperatives()
})
</script>

<template>
  <section class="space-y-4" aria-label="Directorio de cooperativas">
    <div
      v-if="isLoadingCooperatives"
      role="status"
      class="flex items-center justify-center gap-2 py-12 text-sm text-muted-foreground"
    >
      <Loader2 class="h-5 w-5 animate-spin" />
      <span>Cargando cooperativas…</span>
    </div>

    <div
      v-else-if="cooperativesError"
      role="alert"
      class="rounded-xl border border-destructive/40 bg-destructive/10 p-4 text-sm text-destructive"
    >
      {{ cooperativesError }}
    </div>

    <div
      v-else-if="cooperatives.length === 0"
      data-test="cooperatives-empty-state"
      class="flex flex-col items-center justify-center gap-2 rounded-2xl border border-dashed border-border bg-card px-6 py-12 text-center"
    >
      <Building2 class="h-10 w-10 text-muted-foreground" />
      <p class="text-base font-semibold text-foreground">
        No existen cooperativas activas registradas en este momento.
      </p>
      <p class="text-sm text-muted-foreground">
        Vuelve a intentarlo más tarde para consultar horarios y frecuencias.
      </p>
    </div>

    <div v-else class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <button
        v-for="coop in cooperatives"
        :key="coop.id"
        type="button"
        data-test="public-cooperative-card"
        class="group flex flex-col overflow-hidden rounded-2xl border border-border bg-card text-left transition-all hover:border-primary hover:shadow-md cursor-pointer"
        @click="openCooperativeFrequencies(coop)"
      >
        <!-- Prominent Logo Area -->
        <div
          class="flex h-36 w-full items-center justify-center border-b border-border bg-muted/40 p-4"
        >
          <img
            v-if="resolveLogoUrl(coop.logo_url)"
            :src="resolveLogoUrl(coop.logo_url)!"
            :alt="`Logo de ${coop.name}`"
            data-test="cooperative-logo-img"
            class="max-h-28 max-w-full object-contain transition-transform group-hover:scale-105"
          />
          <div
            v-else
            data-test="cooperative-logo-fallback"
            class="flex h-20 w-20 items-center justify-center rounded-2xl bg-primary/10 text-primary"
          >
            <Building2 class="h-10 w-10" />
          </div>
        </div>

        <div class="flex flex-1 flex-col justify-between gap-3 p-4">
          <div class="space-y-2">
            <h3 class="text-base font-bold text-foreground group-hover:text-primary">
              {{ coop.name }}
            </h3>
            <div class="space-y-1 text-xs text-muted-foreground">
              <p class="flex items-start gap-1.5">
                <MapPin class="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>{{ coop.address || 'Dirección no registrada' }}</span>
              </p>
              <p class="flex items-center gap-1.5">
                <Phone class="h-3.5 w-3.5 shrink-0" />
                <span>{{ coop.phone || 'Teléfono no registrado' }}</span>
              </p>
            </div>
          </div>

          <div
            class="flex items-center justify-between border-t border-border pt-2.5 text-xs font-semibold text-primary"
          >
            <span>Ver frecuencias</span>
            <ChevronRight class="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
          </div>
        </div>
      </button>
    </div>

    <CooperativeFrequenciesModal
      v-if="selectedCooperative"
      :cooperativa="selectedCooperative"
      :frequencies="cooperativeFrequencies"
      :is-loading="isLoadingFrequencies"
      :error-message="frequenciesError"
      @close="closeCooperativeFrequencies"
      @reserve="jumpFromFrequency"
    />
  </section>
</template>
