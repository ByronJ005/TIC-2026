<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { storeToRefs } from 'pinia'
import { ArrowLeft } from '@lucide/vue'
import { Button } from '@/components/ui/button'
import AffectedTripDialog from '@/components/turnos/AffectedTripDialog.vue'
import TripAssignmentDialog from '@/components/turnos/TripAssignmentDialog.vue'
import { useAffectedTrips } from '@/composables/useAffectedTrips'
import { useTurnosCatalogs } from '@/composables/useTurnosCatalogs'
import {
  AFFECTED_CAUSE_LABELS,
  formatEcuadorDateTime,
  type AffectedTripAction,
  type AffectedTripBatchAction,
} from '@/lib/turnos-validators'
import type { TripItem } from '@/services/turnos.service'
import { useTurnosStore } from '@/stores/turnos.store'
import { useBusesStore } from '@/stores/buses.store'
import '@/assets/css/turnos.css'

const store = useTurnosStore()
const buses = useBusesStore()
const { affectedTrips, isCooperativeInactive } = storeToRefs(store)
const { routes, load } = useTurnosCatalogs()
const {
  causeFilter,
  routeFilter,
  dateFrom,
  dateTo,
  selectedAffectedIds,
  filteredAffectedTrips,
  buildApiFilters,
  toggleAffectedSelection,
  toggleSelectAllVisible,
  clearSelection,
} = useAffectedTrips(affectedTrips)
const dialog = ref<{
  trips: TripItem[]
  mode: AffectedTripAction | AffectedTripBatchAction
  batch?: boolean
} | null>(null)
const selectedRoute = computed(() =>
  routes.value.find((route) => route.id === dialog.value?.trips[0]?.route_id),
)
const routeOptions = computed(
  () =>
    new Map([
      ...affectedTrips.value.map(
        ({ route_id, route_name }) => [route_id, route_name ?? `Ruta ${route_id}`] as const,
      ),
      ...routes.value.map(({ id, name }) => [id, name] as const),
    ]),
)

async function reload() {
  clearSelection()
  await store.fetchAffectedTrips(buildApiFilters())
}
onMounted(async () => {
  store.clearFeedback()
  await reload()
  if (!isCooperativeInactive.value) await Promise.all([load(false), buses.fetchBuses()])
})

function openBatch(mode: AffectedTripBatchAction) {
  dialog.value = {
    mode,
    batch: true,
    trips: affectedTrips.value.filter(({ id }) => selectedAffectedIds.value.includes(id)),
  }
}

function finish() {
  dialog.value = null
  void reload()
}

function canResume(trip: TripItem) {
  const route = routes.value.find(({ id }) => id === trip.route_id)
  const bus = buses.buses.find(({ id }) => id === trip.bus_id)
  return (
    trip.affected_cause === 'SUSPENSION_RUTA' &&
    Date.parse(trip.departure_at) > Date.now() &&
    !!route?.is_active &&
    !route.is_suspended &&
    !!bus &&
    bus.status !== 'INACTIVO'
  )
}
</script>

<template>
  <main class="space-y-5">
    <header class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-2xl font-bold tracking-tight">Turnos afectados</h1>
        <p class="mt-1 text-sm text-muted-foreground">
          Salidas pendientes de resolución por baja de bus o suspensión de ruta.
        </p>
      </div>
      <Button as-child variant="outline"
        ><RouterLink :to="{ name: 'turnos' }"
          ><ArrowLeft class="size-4" /> Volver a Turnos</RouterLink
        ></Button
      >
    </header>
    <p
      v-if="isCooperativeInactive"
      role="status"
      class="rounded-xl border border-border bg-muted p-4 text-sm"
    >
      Su cooperativa está desactivada. Puede consultar los turnos afectados en modo de solo lectura.
    </p>
    <p
      v-if="store.error"
      role="alert"
      class="rounded-xl bg-destructive/10 p-4 text-sm text-destructive"
    >
      {{ store.error }}
    </p>
    <p v-if="store.feedbackMessage" role="status" class="rounded-xl bg-primary/10 p-4 text-sm">
      {{ store.feedbackMessage }}
    </p>
    <form
      class="turnos-fields grid items-end gap-3 rounded-xl border border-border bg-card p-4 sm:grid-cols-2 xl:grid-cols-[1fr_1fr_1fr_1fr_auto]"
      @submit.prevent="reload"
    >
      <label
        >Causa
        <select v-model="causeFilter">
          <option value="">Todas</option>
          <option v-for="(label, value) in AFFECTED_CAUSE_LABELS" :key="value" :value="value">
            {{ label }}
          </option>
        </select></label
      >
      <label
        >Ruta
        <select v-model="routeFilter">
          <option value="">Todas</option>
          <option v-for="[id, name] in routeOptions" :key="id" :value="id">{{ name }}</option>
        </select></label
      >
      <label>Desde <input v-model="dateFrom" type="date" /></label>
      <label>Hasta <input v-model="dateTo" type="date" :min="dateFrom || undefined" /></label>
      <Button type="submit" variant="outline" :disabled="store.isLoadingAffected"
        >Aplicar filtros</Button
      >
    </form>
    <div
      v-if="selectedAffectedIds.length && !isCooperativeInactive"
      class="flex flex-wrap items-center gap-2 rounded-xl border border-border bg-card p-3"
    >
      <span class="mr-2 text-sm">{{ selectedAffectedIds.length }} seleccionados</span>
      <Button size="sm" variant="outline" @click="openBatch('DESPLAZAR_DIAS')"
        >Desplazar por días</Button
      >
      <Button size="sm" variant="destructive" @click="openBatch('CANCELAR')"
        >Cancelar selección</Button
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
                aria-label="Seleccionar turnos afectados visibles"
                :checked="
                  !!filteredAffectedTrips.length &&
                  filteredAffectedTrips.every(({ id }) => selectedAffectedIds.includes(id))
                "
                @change="toggleSelectAllVisible"
              />
            </th>
            <th>Ruta</th>
            <th>Salida (Ecuador)</th>
            <th>Causa</th>
            <th>Bus</th>
            <th v-if="!isCooperativeInactive">Resolver</th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="!filteredAffectedTrips.length">
            <td :colspan="isCooperativeInactive ? 4 : 6" class="text-muted-foreground">
              {{
                store.isLoadingAffected
                  ? 'Cargando turnos afectados…'
                  : 'No hay turnos afectados para los filtros seleccionados.'
              }}
            </td>
          </tr>
          <tr v-for="trip in filteredAffectedTrips" :key="trip.id">
            <td v-if="!isCooperativeInactive">
              <input
                type="checkbox"
                :aria-label="`Seleccionar turno ${trip.id}`"
                :checked="selectedAffectedIds.includes(trip.id)"
                @change="toggleAffectedSelection(trip.id)"
              />
            </td>
            <td class="font-medium">
              {{ trip.route_name }}
              <span class="block text-xs text-muted-foreground">Turno {{ trip.id }}</span>
            </td>
            <td class="whitespace-nowrap tabular-nums">
              {{ formatEcuadorDateTime(trip.departure_at) }}
            </td>
            <td>{{ trip.affected_cause ? AFFECTED_CAUSE_LABELS[trip.affected_cause] : '—' }}</td>
            <td>{{ trip.bus_plate ?? trip.original_bus_plate ?? 'Sin bus' }}</td>
            <td v-if="!isCooperativeInactive">
              <div class="flex flex-wrap gap-1">
                <Button
                  v-if="
                    trip.affected_cause === 'BAJA_BUS' ||
                    !routes.find(({ id }) => id === trip.route_id)?.is_suspended
                  "
                  size="sm"
                  variant="outline"
                  @click="dialog = { mode: 'REEMPLAZAR_BUS', trips: [trip] }"
                  >Reemplazar bus</Button
                >
                <Button
                  size="sm"
                  variant="outline"
                  @click="dialog = { mode: 'CAMBIAR_HORARIO', trips: [trip] }"
                  >Cambiar horario</Button
                >
                <Button
                  v-if="canResume(trip)"
                  size="sm"
                  variant="outline"
                  @click="dialog = { mode: 'REANUDAR', trips: [trip] }"
                  >Reanudar</Button
                >
                <Button
                  size="sm"
                  variant="ghost"
                  class="text-destructive"
                  @click="dialog = { mode: 'CANCELAR', trips: [trip] }"
                  >Cancelar</Button
                >
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <TripAssignmentDialog
      v-if="dialog?.mode === 'REEMPLAZAR_BUS'"
      mode="affected"
      :trips="dialog.trips"
      @close="dialog = null"
      @finished="finish"
    />
    <AffectedTripDialog
      v-else-if="dialog"
      :trips="dialog.trips"
      :mode="dialog.mode"
      :batch="dialog.batch"
      :buses="buses.buses"
      :suspension-end="selectedRoute?.suspension_estimated_end"
      :route-suspended="selectedRoute?.is_suspended"
      @close="dialog = null"
      @saved="reload"
      @finished="finish"
    />
  </main>
</template>
