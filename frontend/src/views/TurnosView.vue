<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { storeToRefs } from 'pinia'
import { ArrowRight, CalendarDays, Plus } from '@lucide/vue'
import { TabsContent, TabsList, TabsRoot, TabsTrigger } from 'reka-ui'
import { Button } from '@/components/ui/button'
import FrequencyDialog from '@/components/turnos/FrequencyDialog.vue'
import TripAssignmentDialog from '@/components/turnos/TripAssignmentDialog.vue'
import TripGenerationDialog from '@/components/turnos/TripGenerationDialog.vue'
import TripLifecycleDialog from '@/components/turnos/TripLifecycleDialog.vue'
import TripPairDialog from '@/components/turnos/TripPairDialog.vue'
import TripScheduleDialog from '@/components/turnos/TripScheduleDialog.vue'
import TripSeatsDialog from '@/components/turnos/TripSeatsDialog.vue'
import TurnosDialog from '@/components/turnos/TurnosDialog.vue'
import { useFrequencies } from '@/composables/useFrequencies'
import { useTrips } from '@/composables/useTrips'
import { useTurnosAction } from '@/composables/useTurnosAction'
import { useTurnosCatalogs } from '@/composables/useTurnosCatalogs'
import {
  formatEcuadorDateTime,
  formatWeekdaysSummary,
  FREQUENCY_MODE_LABELS,
  SERVICE_CATEGORY_LABELS,
  TRIP_STATUS_LABELS,
  TRIP_TYPE_LABELS,
} from '@/lib/turnos-validators'
import type { FrequencyItem, TripItem } from '@/services/turnos.service'
import { useBusesStore } from '@/stores/buses.store'
import { useTurnosStore } from '@/stores/turnos.store'
import '@/assets/css/turnos.css'

type Dialog =
  | { kind: 'frequency'; frequency: FrequencyItem | null }
  | { kind: 'deactivate-frequency'; frequency: FrequencyItem }
  | { kind: 'generation' }
  | { kind: 'schedule'; mode: 'extra' | 'editar'; trip?: TripItem }
  | {
      kind: 'lifecycle'
      mode: 'cancelar' | 'interrumpir' | 'desasignar'
      ids: number[]
      batch?: boolean
    }
  | { kind: 'assign'; mode: 'manual' | 'replace' | 'direct'; trips: TripItem[] }
  | { kind: 'seats' | 'pair'; trip: TripItem }

const store = useTurnosStore()
const busesStore = useBusesStore()
const { frequencies, trips, isCooperativeInactive } = storeToRefs(store)
const { routes, eligibleRoutes, surcharges, load: loadCatalogs } = useTurnosCatalogs()
const { busy, error: actionError, run } = useTurnosAction()
const tab = ref('frecuencias')
const dialog = ref<Dialog | null>(null)
const {
  routeFilter: frequencyRoute,
  modeFilter,
  categoryFilter: frequencyCategory,
  statusFilter: frequencyStatus,
  searchQuery,
  filteredFrequencies,
} = useFrequencies(frequencies)
const {
  dateFrom,
  dateTo,
  allDates,
  routeFilter: tripRoute,
  frequencyFilter,
  busSearch,
  statusFilter,
  typeFilter,
  categoryFilter,
  filteredTrips,
  buildApiFilters,
  selectedTripIds,
  selectedPendingBusIds,
  selectedCancellableIds,
  toggleTripSelection,
  toggleSelectAllVisible,
  clearSelection,
} = useTrips(trips)
const filterRoutes = computed(() => {
  const options = new Map(routes.value.map(({ id, name }) => [id, name]))
  for (const item of [...frequencies.value, ...trips.value]) {
    if (!options.has(item.route_id))
      options.set(item.route_id, item.route_name ?? `Ruta ${item.route_id}`)
  }
  return options
})

async function refreshTrips() {
  clearSelection()
  await store.fetchTrips(buildApiFilters())
}

onMounted(async () => {
  store.clearFeedback()
  await store.fetchFrequencies()
  await refreshTrips()
  if (!isCooperativeInactive.value) {
    await Promise.all([loadCatalogs(), busesStore.fetchBuses()])
  }
})

function batchAssignment() {
  const selected = new Set(selectedPendingBusIds.value)
  dialog.value = {
    kind: 'assign',
    mode: 'direct',
    trips: trips.value.filter(({ id }) => selected.has(id)),
  }
}

async function frequencySaved() {
  dialog.value = null
  await store.fetchFrequencies()
}

function handleFrequencyToggleClick(frequency: FrequencyItem) {
  if (frequency.is_active) {
    dialog.value = { kind: 'deactivate-frequency', frequency }
    return
  }
  return run(async () => {
    await store.toggleFrequencyStatus(frequency.id, true)
    await store.fetchFrequencies()
  })
}

function confirmDeactivateFrequency(frequency: FrequencyItem) {
  return run(async () => {
    await store.toggleFrequencyStatus(frequency.id, false)
    dialog.value = null
    await store.fetchFrequencies()
  })
}

function finishTrip() {
  dialog.value = null
  void refreshTrips()
}

function canEdit(trip: TripItem) {
  return trip.effective_status === 'PENDIENTE_BUS' || trip.effective_status === 'PROGRAMADO'
}
</script>

<template>
  <main class="space-y-5">
    <header class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-2xl font-bold tracking-tight">Turnos</h1>
        <p class="mt-1 text-sm text-muted-foreground">
          Frecuencias de salida y asignación de buses.
        </p>
      </div>
      <Button as-child variant="outline"
        ><RouterLink :to="{ name: 'turnos-afectados' }"
          >Turnos afectados <ArrowRight class="size-4" /></RouterLink
      ></Button>
    </header>
    <p
      v-if="isCooperativeInactive"
      role="status"
      class="rounded-xl border border-border bg-muted p-4 text-sm"
    >
      Su cooperativa está desactivada. Puede consultar frecuencias y turnos en modo de solo lectura.
    </p>
    <p
      v-if="store.error || actionError"
      role="alert"
      class="rounded-xl bg-destructive/10 p-4 text-sm text-destructive"
    >
      {{ actionError || store.error }}
    </p>
    <p v-if="store.feedbackMessage" role="status" class="rounded-xl bg-primary/10 p-4 text-sm">
      {{ store.feedbackMessage }}
    </p>

    <TabsRoot v-model="tab">
      <TabsList
        class="mb-4 inline-flex gap-1 rounded-xl border border-border bg-muted p-1"
        aria-label="Gestión de turnos"
      >
        <TabsTrigger
          class="rounded-lg px-4 py-2 text-sm font-medium text-muted-foreground data-[state=active]:bg-card data-[state=active]:text-foreground data-[state=active]:shadow-sm"
          value="frecuencias"
          >Frecuencias</TabsTrigger
        >
        <TabsTrigger
          class="rounded-lg px-4 py-2 text-sm font-medium text-muted-foreground data-[state=active]:bg-card data-[state=active]:text-foreground data-[state=active]:shadow-sm"
          value="turnos"
          >Turnos</TabsTrigger
        >
      </TabsList>

      <TabsContent value="frecuencias" class="space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <p class="text-sm text-muted-foreground">{{ filteredFrequencies.length }} frecuencias</p>
          <div v-if="!isCooperativeInactive" class="flex flex-wrap gap-2">
            <Button variant="outline" @click="dialog = { kind: 'generation' }"
              ><CalendarDays class="size-4" /> Generar turnos</Button
            >
            <Button @click="dialog = { kind: 'frequency', frequency: null }"
              ><Plus class="size-4" /> Nueva frecuencia</Button
            >
          </div>
        </div>
        <div
          class="turnos-fields grid gap-3 rounded-xl border border-border bg-card p-4 sm:grid-cols-2 xl:grid-cols-5"
        >
          <label>Buscar ruta <input v-model="searchQuery" type="search" /></label>
          <label
            >Ruta
            <select v-model="frequencyRoute">
              <option value="">Todas</option>
              <option v-for="[id, name] in filterRoutes" :key="id" :value="id">{{ name }}</option>
            </select></label
          >
          <label
            >Modo
            <select v-model="modeFilter">
              <option value="">Todos</option>
              <option v-for="(label, value) in FREQUENCY_MODE_LABELS" :key="value" :value="value">
                {{ label }}
              </option>
            </select></label
          >
          <label
            >Categoría
            <select v-model="frequencyCategory">
              <option value="">Todas</option>
              <option v-for="(label, value) in SERVICE_CATEGORY_LABELS" :key="value" :value="value">
                {{ label }}
              </option>
            </select></label
          >
          <label
            >Estado
            <select v-model="frequencyStatus">
              <option value="">Todos</option>
              <option value="ACTIVA">Activa</option>
              <option value="INACTIVA">Inactiva</option>
            </select></label
          >
        </div>
        <div class="overflow-x-auto rounded-xl border border-border bg-card">
          <table class="turnos-table w-full text-sm">
            <thead class="bg-muted text-muted-foreground">
              <tr>
                <th>Ruta</th>
                <th>Horario</th>
                <th>Operación</th>
                <th>Vigencia</th>
                <th>Estado</th>
                <th v-if="!isCooperativeInactive">Acciones</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="!filteredFrequencies.length">
                <td :colspan="isCooperativeInactive ? 5 : 6" class="text-muted-foreground">
                  {{
                    store.isLoadingFrequencies
                      ? 'Cargando frecuencias…'
                      : 'No hay frecuencias para los filtros seleccionados.'
                  }}
                </td>
              </tr>
              <tr v-for="item in filteredFrequencies" :key="item.id">
                <td class="font-medium">
                  {{ item.route_name }}
                  <span class="block text-xs text-muted-foreground"
                    >{{ SERVICE_CATEGORY_LABELS[item.service_category]
                    }}<template v-if="item.surcharge_fare_name">
                      · {{ item.surcharge_fare_name }}</template
                    ></span
                  >
                </td>
                <td class="whitespace-nowrap tabular-nums">
                  <template v-if="item.mode === 'HORA_FIJA'">{{
                    item.departure_time?.slice(0, 5)
                  }}</template>
                  <template v-else
                    >{{ item.start_time?.slice(0, 5) }}–{{ item.end_time?.slice(0, 5) }}
                    <span class="block text-xs text-muted-foreground"
                      >Cada {{ item.interval_minutes }} min</span
                    ></template
                  >
                </td>
                <td>
                  {{ formatWeekdaysSummary(item.weekdays)
                  }}<span class="block text-xs text-muted-foreground"
                    >{{ item.estimated_daily_departures }} por día</span
                  >
                </td>
                <td class="whitespace-nowrap">
                  {{ item.valid_from }}
                  <span class="block text-xs text-muted-foreground">{{
                    item.valid_until ? `Hasta ${item.valid_until}` : 'Indefinida'
                  }}</span>
                </td>
                <td>
                  <span class="rounded-full bg-muted px-2.5 py-1 text-xs font-medium">{{
                    item.is_active ? 'Activa' : 'Inactiva'
                  }}</span>
                </td>
                <td v-if="!isCooperativeInactive">
                  <div class="flex gap-1">
                    <Button
                      size="sm"
                      variant="ghost"
                      @click="dialog = { kind: 'frequency', frequency: item }"
                      >Editar</Button
                    >
                    <Button
                      size="sm"
                      variant="outline"
                      :disabled="busy"
                      @click="handleFrequencyToggleClick(item)"
                      >{{ item.is_active ? 'Desactivar' : 'Activar' }}</Button
                    >
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </TabsContent>

      <TabsContent value="turnos" class="space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <p class="text-sm text-muted-foreground">
            {{ filteredTrips.length }} turnos · Hora de Ecuador
          </p>
          <div v-if="!isCooperativeInactive" class="flex flex-wrap gap-2">
            <Button variant="outline" @click="dialog = { kind: 'generation' }"
              ><CalendarDays class="size-4" /> Generar turnos</Button
            >
            <Button @click="dialog = { kind: 'schedule', mode: 'extra' }"
              ><Plus class="size-4" /> Nuevo turno extra</Button
            >
          </div>
        </div>
        <form
          class="turnos-fields grid gap-3 rounded-xl border border-border bg-card p-4 sm:grid-cols-2 xl:grid-cols-4"
          @submit.prevent="refreshTrips"
        >
          <label>Desde <input v-model="dateFrom" type="date" :disabled="allDates" /></label>
          <label
            >Hasta
            <input v-model="dateTo" type="date" :min="dateFrom || undefined" :disabled="allDates"
          /></label>
          <label
            >Ruta
            <select v-model="tripRoute">
              <option value="">Todas</option>
              <option v-for="[id, name] in filterRoutes" :key="id" :value="id">{{ name }}</option>
            </select></label
          >
          <label
            >Buscar bus <input v-model="busSearch" type="search" placeholder="Número o placa"
          /></label>
          <label
            >Estado
            <select v-model="statusFilter">
              <option value="">Todos</option>
              <option v-for="(label, value) in TRIP_STATUS_LABELS" :key="value" :value="value">
                {{ label }}
              </option>
            </select></label
          >
          <label
            >Tipo
            <select v-model="typeFilter">
              <option value="">Todos</option>
              <option v-for="(label, value) in TRIP_TYPE_LABELS" :key="value" :value="value">
                {{ label }}
              </option>
            </select></label
          >
          <label
            >Categoría
            <select v-model="categoryFilter">
              <option value="">Todas</option>
              <option v-for="(label, value) in SERVICE_CATEGORY_LABELS" :key="value" :value="value">
                {{ label }}
              </option>
            </select></label
          >
          <label
            >Frecuencia
            <select v-model="frequencyFilter">
              <option value="">Todas</option>
              <option v-for="item in frequencies" :key="item.id" :value="item.id">
                {{ item.route_name }} ·
                {{ item.departure_time?.slice(0, 5) || item.start_time?.slice(0, 5) }} ·
                {{ item.service_category }}
              </option>
            </select></label
          >
          <div class="flex flex-wrap items-end justify-between gap-2 sm:col-span-2 xl:col-span-4">
            <label class="!flex min-h-10 items-center gap-2"
              ><input v-model="allDates" type="checkbox" /> Todas las fechas</label
            >
            <Button type="submit" variant="outline" :disabled="store.isLoadingTrips"
              >Aplicar filtros</Button
            >
          </div>
        </form>
        <div
          v-if="selectedTripIds.length && !isCooperativeInactive"
          class="flex flex-wrap items-center gap-2 rounded-xl border border-border bg-card p-3"
        >
          <span class="mr-2 text-sm">{{ selectedTripIds.length }} seleccionados</span>
          <Button
            size="sm"
            variant="outline"
            :disabled="!selectedPendingBusIds.length"
            @click="batchAssignment()"
            >Asignación directa ({{ selectedPendingBusIds.length }})</Button
          >
          <Button
            size="sm"
            variant="destructive"
            :disabled="!selectedCancellableIds.length"
            @click="
              dialog = {
                kind: 'lifecycle',
                mode: 'cancelar',
                ids: [...selectedTripIds],
                batch: true,
              }
            "
            >Cancelar ({{ selectedTripIds.length }})</Button
          >
          <Button size="sm" variant="ghost" @click="clearSelection">Limpiar selección</Button>
        </div>
        <div class="overflow-x-auto rounded-xl border border-border bg-card">
          <table class="turnos-table w-full text-sm">
            <thead class="bg-muted text-muted-foreground">
              <tr>
                <th v-if="!isCooperativeInactive">
                  <input
                    type="checkbox"
                    aria-label="Seleccionar turnos visibles"
                    :checked="
                      !!filteredTrips.length &&
                      filteredTrips.every((trip) => selectedTripIds.includes(trip.id))
                    "
                    @change="toggleSelectAllVisible"
                  />
                </th>
                <th>Ruta</th>
                <th>Salida y llegada</th>
                <th>Estado</th>
                <th>Bus y asientos</th>
                <th>Acciones</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="!filteredTrips.length">
                <td :colspan="isCooperativeInactive ? 5 : 6" class="text-muted-foreground">
                  {{
                    store.isLoadingTrips
                      ? 'Cargando turnos…'
                      : 'No hay turnos para los filtros seleccionados.'
                  }}
                </td>
              </tr>
              <tr v-for="trip in filteredTrips" :key="trip.id">
                <td v-if="!isCooperativeInactive">
                  <input
                    type="checkbox"
                    :aria-label="`Seleccionar turno ${trip.id}`"
                    :checked="selectedTripIds.includes(trip.id)"
                    @change="toggleTripSelection(trip.id)"
                  />
                </td>
                <td class="font-medium">
                  {{ trip.route_name }}
                  <span class="block text-xs text-muted-foreground"
                    >#{{ trip.id }} · {{ TRIP_TYPE_LABELS[trip.trip_type] }} ·
                    {{ SERVICE_CATEGORY_LABELS[trip.service_category] }}</span
                  >
                  <span
                    v-if="trip.surcharge_fare_name"
                    class="block text-xs text-muted-foreground"
                    >{{ trip.surcharge_fare_name }}</span
                  >
                </td>
                <td class="whitespace-nowrap tabular-nums">
                  {{ formatEcuadorDateTime(trip.departure_at)
                  }}<span class="block text-xs text-muted-foreground">{{
                    formatEcuadorDateTime(trip.estimated_arrival_at)
                  }}</span>
                </td>
                <td>
                  <span
                    class="inline-block rounded-full bg-muted px-2.5 py-1 text-xs font-medium"
                    >{{ TRIP_STATUS_LABELS[trip.effective_status] }}</span
                  >
                  <span
                    v-if="trip.effective_status === 'PROGRAMADO'"
                    class="mt-1 block text-xs text-muted-foreground"
                  >
                    {{
                      trip.can_sell_online
                        ? 'Venta en línea y ventanilla'
                        : trip.can_sell_at_counter
                          ? 'Venta en ventanilla'
                          : 'Venta cerrada'
                    }}
                  </span>
                </td>
                <td>
                  <template v-if="trip.bus_id"
                    >Bus {{ trip.bus_number }} · {{ trip.bus_plate }}
                    <span class="block text-xs text-muted-foreground"
                      >{{ trip.available_seats }}/{{ trip.total_seats }} disponibles ·
                      {{ trip.blocked_seats }} bloqueados</span
                    > </template
                  ><span v-else class="text-muted-foreground">Sin bus</span>
                </td>
                <td>
                  <div class="flex flex-wrap gap-1">
                    <Button
                      v-if="trip.bus_id"
                      size="sm"
                      variant="outline"
                      @click="dialog = { kind: 'seats', trip }"
                      >Asientos</Button
                    >
                    <template v-if="!isCooperativeInactive">
                      <Button
                        v-if="trip.effective_status === 'PENDIENTE_BUS'"
                        size="sm"
                        variant="outline"
                        @click="dialog = { kind: 'assign', mode: 'manual', trips: [trip] }"
                        >Asignar bus</Button
                      >
                      <Button
                        v-if="trip.effective_status === 'PENDIENTE_REPROGRAMACION'"
                        as-child
                        size="sm"
                        variant="outline"
                        ><RouterLink :to="{ name: 'turnos-afectados' }"
                          >Resolver</RouterLink
                        ></Button
                      >
                      <Button
                        v-if="trip.effective_status === 'EN_CURSO'"
                        size="sm"
                        variant="outline"
                        @click="dialog = { kind: 'lifecycle', mode: 'interrumpir', ids: [trip.id] }"
                        >Interrumpir</Button
                      >
                      <details
                        v-if="canEdit(trip)"
                        class="rounded-lg border border-border px-2 py-1.5"
                      >
                        <summary class="cursor-pointer text-xs font-medium">Más acciones</summary>
                        <div class="mt-2 flex flex-wrap gap-1">
                          <Button
                            size="sm"
                            variant="ghost"
                            @click="dialog = { kind: 'schedule', mode: 'editar', trip }"
                            >Editar</Button
                          >
                          <Button
                            size="sm"
                            variant="ghost"
                            @click="dialog = { kind: 'pair', trip }"
                            >{{
                              trip.paired_trip_id ? 'Desvincular retorno' : 'Vincular retorno'
                            }}</Button
                          >
                          <template v-if="trip.effective_status === 'PROGRAMADO'">
                            <Button
                              size="sm"
                              variant="ghost"
                              @click="dialog = { kind: 'assign', mode: 'replace', trips: [trip] }"
                              >Reemplazar bus</Button
                            >
                            <Button
                              v-if="!trip.active_reservations_count"
                              size="sm"
                              variant="ghost"
                              @click="
                                dialog = { kind: 'lifecycle', mode: 'desasignar', ids: [trip.id] }
                              "
                              >Desasignar bus</Button
                            >
                          </template>
                          <Button
                            size="sm"
                            variant="ghost"
                            class="text-destructive"
                            @click="
                              dialog = { kind: 'lifecycle', mode: 'cancelar', ids: [trip.id] }
                            "
                            >Cancelar</Button
                          >
                        </div>
                      </details>
                    </template>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </TabsContent>
    </TabsRoot>
    <FrequencyDialog
      v-if="dialog?.kind === 'frequency'"
      :frequency="dialog.frequency"
      :routes="eligibleRoutes"
      :fares="surcharges"
      @close="dialog = null"
      @saved="frequencySaved"
    />
    <TurnosDialog
      v-else-if="dialog?.kind === 'deactivate-frequency'"
      title="Desactivar frecuencia"
      :busy="busy"
      :error="actionError"
      @close="dialog = null"
    >
      <div class="space-y-3 text-sm">
        <p>
          ¿Desea desactivar la frecuencia de la ruta
          <strong class="font-semibold">{{ dialog.frequency.route_name }}</strong>?
        </p>
        <p class="rounded-lg border border-border bg-muted/50 p-3 text-muted-foreground">
          La desactivación de la frecuencia no alterará los turnos ya generados. En caso de
          necesitarlo, deberá cancelarlos individualmente desde la pestaña «Turnos».
        </p>
      </div>
      <template #actions>
        <Button
          variant="destructive"
          :disabled="busy"
          @click="confirmDeactivateFrequency(dialog.frequency)"
        >
          Confirmar desactivación
        </Button>
      </template>
    </TurnosDialog>
    <TripGenerationDialog
      v-else-if="dialog?.kind === 'generation'"
      :frequencies="frequencies"
      :buses="busesStore.buses"
      @close="dialog = null"
      @saved="refreshTrips"
    />
    <TripScheduleDialog
      v-else-if="dialog?.kind === 'schedule'"
      :mode="dialog.mode"
      :trip="dialog.trip"
      :routes="eligibleRoutes"
      :fares="surcharges"
      :buses="busesStore.buses"
      @close="dialog = null"
      @saved="finishTrip"
    />
    <TripLifecycleDialog
      v-else-if="dialog?.kind === 'lifecycle'"
      :mode="dialog.mode"
      :ids="dialog.ids"
      :batch="dialog.batch"
      @close="dialog = null"
      @saved="refreshTrips"
      @finished="finishTrip"
    />
    <TripAssignmentDialog
      v-else-if="dialog?.kind === 'assign'"
      :mode="dialog.mode"
      :trips="dialog.trips"
      :buses="busesStore.buses"
      @close="dialog = null"
      @saved="refreshTrips"
      @finished="finishTrip"
    />
    <TripSeatsDialog
      v-else-if="dialog?.kind === 'seats'"
      :trip="dialog.trip"
      :readonly="isCooperativeInactive"
      @close="dialog = null"
    />
    <TripPairDialog
      v-else-if="dialog?.kind === 'pair'"
      :trip="dialog.trip"
      @close="dialog = null"
      @saved="finishTrip"
    />
  </main>
</template>
