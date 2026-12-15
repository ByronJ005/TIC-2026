<script setup lang="ts">
import { computed, onMounted } from 'vue'
import {
  AlertCircle,
  ArrowLeftRight,
  Bus,
  Calendar,
  ChevronRight,
  Info,
  Loader2,
  MapPin,
  Search,
} from '@lucide/vue'
import { Button } from '@/components/ui/button'
import { useTripSearch } from '@/composables/useTripSearch'
import {
  formatDurationMinutes,
  formatEcuadorTime,
  formatTarifa,
  getEcuadorTodayIso,
  PUBLIC_BUS_TYPE_LABELS,
} from '@/lib/reservas-validators'
import TripDetailModal from './TripDetailModal.vue'

const {
  localities,
  isLoadingLocalities,
  originId,
  destinationId,
  travelDate,
  searchValidationError,
  trips,
  filteredTrips,
  availableCooperativesInResults,
  hasSearched,
  isSearchingTrips,
  searchError,
  selectedCooperativeFilterId,
  tripDetail,
  isLoadingDetail,
  detailError,
  isDetailModalOpen,
  loadLocalities,
  swapOriginAndDestination,
  executeSearch,
  openTripDetail,
  closeTripDetail,
  openTripSeatMap,
} = useTripSearch()

const minDate = computed(() => getEcuadorTodayIso())

const activeRouteLabel = computed(() => {
  const origin = localities.value.find((l) => l.id === originId.value)?.name
  const dest = localities.value.find((l) => l.id === destinationId.value)?.name
  if (!origin || !dest) return null
  return `${origin} → ${dest}`
})

onMounted(() => {
  loadLocalities()
})

function handleSubmit() {
  executeSearch(null)
}
</script>

<template>
  <section class="space-y-5" aria-label="Búsqueda de turnos disponibles">
    <!-- Search Form Bar -->
    <form
      data-test="trip-search-form"
      class="grid grid-cols-1 items-end gap-3 rounded-2xl border border-border bg-card p-4 md:grid-cols-12"
      @submit.prevent="handleSubmit"
    >
      <label class="flex flex-col gap-1.5 md:col-span-4">
        <span class="inline-flex items-center gap-1 text-xs font-semibold uppercase text-muted-foreground">
          <MapPin class="h-3.5 w-3.5" />
          Origen
        </span>
        <select
          v-model="originId"
          data-test="search-origin-select"
          :disabled="isLoadingLocalities"
          class="rounded-xl border border-input bg-background px-3 py-2.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
        >
          <option :value="null" disabled>Seleccione origen</option>
          <option v-for="loc in localities" :key="loc.id" :value="loc.id">
            {{ loc.name }}
          </option>
        </select>
      </label>

      <div class="hidden justify-center pb-1 md:col-span-1 md:flex">
        <Button
          type="button"
          variant="outline"
          size="icon"
          data-test="swap-route-btn"
          class="h-9 w-9 rounded-full cursor-pointer"
          aria-label="Intercambiar origen y destino"
          @click="swapOriginAndDestination"
        >
          <ArrowLeftRight class="h-4 w-4" />
        </Button>
      </div>

      <label class="flex flex-col gap-1.5 md:col-span-3">
        <span class="inline-flex items-center gap-1 text-xs font-semibold uppercase text-muted-foreground">
          <MapPin class="h-3.5 w-3.5" />
          Destino
        </span>
        <select
          v-model="destinationId"
          data-test="search-destination-select"
          :disabled="isLoadingLocalities"
          class="rounded-xl border border-input bg-background px-3 py-2.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
        >
          <option :value="null" disabled>Seleccione destino</option>
          <option v-for="loc in localities" :key="loc.id" :value="loc.id">
            {{ loc.name }}
          </option>
        </select>
      </label>

      <label class="flex flex-col gap-1.5 md:col-span-2">
        <span class="inline-flex items-center gap-1 text-xs font-semibold uppercase text-muted-foreground">
          <Calendar class="h-3.5 w-3.5" />
          Fecha
        </span>
        <input
          v-model="travelDate"
          type="date"
          data-test="search-date-input"
          :min="minDate"
          class="rounded-xl border border-input bg-background px-3 py-2.5 text-sm text-foreground tabular-nums focus:outline-none focus:ring-2 focus:ring-ring"
        />
      </label>

      <div class="md:col-span-2">
        <Button
          type="submit"
          data-test="search-trips-btn"
          class="w-full gap-1.5 rounded-xl py-2.5 cursor-pointer"
          :disabled="isSearchingTrips"
        >
          <Loader2 v-if="isSearchingTrips" class="h-4 w-4 animate-spin" />
          <Search v-else class="h-4 w-4" />
          <span>Buscar</span>
        </Button>
      </div>
    </form>

    <!-- Validation or API error -->
    <div
      v-if="searchValidationError || searchError"
      role="alert"
      data-test="search-error-banner"
      class="flex items-center gap-2 rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
    >
      <AlertCircle class="h-4 w-4 shrink-0" />
      <span>{{ searchValidationError || searchError }}</span>
    </div>

    <!-- Initial State before first search -->
    <div
      v-if="!hasSearched"
      data-test="search-initial-state"
      class="flex flex-col items-center justify-center gap-2 rounded-2xl border border-dashed border-border bg-card px-6 py-12 text-center"
    >
      <Search class="h-9 w-9 text-muted-foreground" />
      <p class="text-base font-semibold text-foreground">Consulta turnos disponibles</p>
      <p class="text-sm text-muted-foreground">
        Selecciona el origen, el destino y la fecha de tu viaje para ver las salidas disponibles.
      </p>
    </div>

    <!-- Loading -->
    <div
      v-else-if="isSearchingTrips"
      role="status"
      class="flex items-center justify-center gap-2 py-12 text-sm text-muted-foreground"
    >
      <Loader2 class="h-5 w-5 animate-spin" />
      <span>Buscando turnos disponibles…</span>
    </div>

    <!-- Empty Results -->
    <div
      v-else-if="trips.length === 0"
      data-test="search-empty-state"
      class="flex flex-col items-center justify-center gap-2 rounded-2xl border border-dashed border-border bg-card px-6 py-12 text-center"
    >
      <Bus class="h-10 w-10 text-muted-foreground" />
      <p class="text-base font-semibold text-foreground">
        No se encontraron turnos disponibles para los criterios seleccionados.
      </p>
      <p class="text-sm text-muted-foreground">
        Prueba con otra fecha o revisa las frecuencias de las cooperativas disponibles.
      </p>
    </div>

    <!-- Results List + Operator Filter -->
    <template v-else>
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div v-if="activeRouteLabel" class="flex items-center gap-2 text-xs">
          <span class="font-semibold uppercase text-muted-foreground">Salidas activas:</span>
          <span class="rounded-full border border-border bg-card px-3 py-1 font-semibold text-foreground">
            {{ activeRouteLabel }}
          </span>
        </div>

        <div class="flex flex-wrap items-center gap-1.5" role="group" aria-label="Filtrar por cooperativa">
          <span class="mr-1 text-xs font-semibold uppercase text-muted-foreground">Operadora:</span>
          <button
            type="button"
            data-test="coop-filter-all"
            class="rounded-full px-3 py-1 text-xs font-semibold transition-colors cursor-pointer"
            :class="
              selectedCooperativeFilterId === null
                ? 'bg-primary text-primary-foreground'
                : 'border border-border bg-card text-foreground hover:bg-muted'
            "
            @click="selectedCooperativeFilterId = null"
          >
            Todas ({{ trips.length }})
          </button>
          <button
            v-for="coop in availableCooperativesInResults"
            :key="coop.id"
            type="button"
            :data-test="`coop-filter-${coop.id}`"
            class="rounded-full px-3 py-1 text-xs font-semibold transition-colors cursor-pointer"
            :class="
              selectedCooperativeFilterId === coop.id
                ? 'bg-primary text-primary-foreground'
                : 'border border-border bg-card text-foreground hover:bg-muted'
            "
            @click="selectedCooperativeFilterId = coop.id"
          >
            {{ coop.name }} ({{ coop.count }})
          </button>
        </div>
      </div>

      <div class="space-y-4">
        <article
          v-for="trip in filteredTrips"
          :key="trip.id"
          data-test="trip-result-card"
          class="overflow-hidden rounded-2xl border border-border bg-card transition-all"
          :class="trip.is_sold_out ? 'opacity-70' : 'hover:border-primary/60 hover:shadow-xs'"
        >
          <div class="flex flex-col justify-between gap-5 p-5 lg:flex-row lg:items-center">
            <!-- Left: Times & Timeline -->
            <div class="flex flex-1 items-center gap-5">
              <div>
                <p class="text-xl font-bold text-foreground tabular-nums">
                  {{ formatEcuadorTime(trip.departure_at) }}
                </p>
                <p class="text-xs text-muted-foreground">{{ trip.origin_name }}</p>
              </div>

              <div class="flex min-w-24 flex-1 flex-col items-center gap-1">
                <span class="text-xs text-muted-foreground tabular-nums">
                  {{ formatDurationMinutes(trip.estimated_time_minutes) }}
                </span>
                <div class="flex w-full items-center gap-1">
                  <span class="h-2.5 w-2.5 shrink-0 rounded-full bg-primary" />
                  <span class="h-0.5 flex-1 bg-border" />
                  <span class="h-2.5 w-2.5 shrink-0 rounded-full bg-accent" />
                </div>
                <span class="text-xs text-muted-foreground tabular-nums">
                  {{ trip.distance_km }} km
                </span>
              </div>

              <div class="text-right">
                <p class="text-xl font-bold text-foreground tabular-nums">
                  {{ formatEcuadorTime(trip.estimated_arrival_at) }}
                </p>
                <p class="text-xs text-muted-foreground">{{ trip.destination_name }}</p>
              </div>
            </div>

            <!-- Right: Cooperative badge, Unit, Prices & Actions -->
            <div
              class="flex flex-col justify-between gap-4 border-t border-border pt-4 sm:flex-row sm:items-center lg:justify-end lg:border-t-0 lg:pt-0"
            >
              <div class="flex flex-col gap-1 sm:items-end">
                <div class="flex flex-wrap items-center gap-1.5 sm:justify-end">
                  <span
                    class="inline-flex items-center gap-1 rounded-full bg-primary/10 px-2.5 py-0.5 text-xs font-semibold text-primary"
                  >
                    <Bus class="h-3.5 w-3.5" />
                    {{ trip.cooperativa_name }}
                  </span>
                  <span
                    class="rounded-full px-2 py-0.5 text-[11px] font-semibold"
                    :class="
                      trip.service_category === 'VIP'
                        ? 'bg-accent text-accent-foreground'
                        : 'bg-muted text-muted-foreground'
                    "
                  >
                    {{ trip.service_category }}
                  </span>
                  <span
                    v-if="trip.is_sold_out"
                    data-test="trip-sold-out-badge"
                    class="rounded-full bg-destructive/15 px-2 py-0.5 text-[11px] font-semibold text-destructive"
                  >
                    Agotado
                  </span>
                </div>

                <p class="text-xs text-muted-foreground tabular-nums">
                  Unidad #{{ trip.bus_number }} · {{ PUBLIC_BUS_TYPE_LABELS[trip.bus_type]
                  }}<template v-if="trip.bus_brand"> · {{ trip.bus_brand }}</template> ·
                  {{ trip.available_seats }} libres de {{ trip.total_seats }}
                </p>

                <div class="flex flex-wrap items-baseline gap-2 sm:justify-end">
                  <p class="text-base font-bold text-foreground tabular-nums">
                    {{ formatTarifa(trip.effective_price) }}
                  </p>
                  <p
                    v-if="trip.base_price !== null && trip.surcharge_percentage !== null"
                    class="text-xs text-muted-foreground tabular-nums"
                  >
                    (Base {{ formatTarifa(trip.base_price) }} + {{ trip.surcharge_percentage }}%)
                  </p>
                </div>
              </div>

              <div class="flex flex-wrap items-center gap-2 shrink-0">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  data-test="trip-detail-btn"
                  class="gap-1.5 rounded-xl cursor-pointer"
                  @click="openTripDetail(trip.id)"
                >
                  <Info class="h-4 w-4" />
                  <span>Ver detalle</span>
                </Button>

                <Button
                  type="button"
                  size="sm"
                  data-test="trip-select-seats-btn"
                  class="gap-1 rounded-xl cursor-pointer"
                  :disabled="trip.is_sold_out"
                  @click="openTripSeatMap(trip)"
                >
                  <span>{{ trip.is_sold_out ? 'Agotado' : 'Seleccionar asientos' }}</span>
                  <ChevronRight v-if="!trip.is_sold_out" class="h-4 w-4" />
                </Button>
              </div>
            </div>
          </div>
        </article>
      </div>
    </template>

    <TripDetailModal
      v-if="isDetailModalOpen"
      :trip="tripDetail"
      :is-loading="isLoadingDetail"
      :error-message="detailError"
      @close="closeTripDetail"
      @select-seats="openTripSeatMap"
    />
  </section>
</template>
