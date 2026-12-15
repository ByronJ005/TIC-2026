<script setup lang="ts">
import PagedRows from '@/components/PagedRows.vue'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  AlertCircle,
  Armchair,
  Bus,
  CheckCircle2,
  Layers,
  Loader2,
  PauseCircle,
  Pencil,
  PlayCircle,
  Plus,
  Power,
  RefreshCw,
  Search,
} from '@lucide/vue'
import { Button } from '@/components/ui/button'
import BusBatchDialog from '@/components/buses/BusBatchDialog.vue'
import BusFormDialog from '@/components/buses/BusFormDialog.vue'
import BusSeatMapDialog from '@/components/buses/BusSeatMapDialog.vue'
import BusStatusDialog, {
  type BusStatusDialogMode,
} from '@/components/buses/BusStatusDialog.vue'
import { useBuses } from '@/composables/useBuses'
import type { BusStatus } from '@/lib/bus-validators'
import type { ApiError } from '@/services/api-client'
import type {
  BusBatchPayload,
  BusCreatePayload,
  BusDeactivationImpactResponse,
  BusEmergencyDeactivationPayload,
  BusItem,
  BusUpdatePayload,
} from '@/services/buses.service'
import { useAuthStore } from '@/stores/auth.store'
import { useBusesStore } from '@/stores/buses.store'

const authStore = useAuthStore()
const busesStore = useBusesStore()
const router = useRouter()

const cooperativaId = computed(() => authStore.user?.cooperativa_id ?? 0)
const busesListRef = computed(() => busesStore.buses)

const {
  searchQuery,
  statusFilter,
  typeFilter,
  filteredBuses,
  summaryCounts,
  resetFilters,
} = useBuses(busesListRef)

// Form dialog state
const isFormDialogOpen = ref(false)
const selectedBusForForm = ref<BusItem | null>(null)
const isSavingBus = ref(false)
const formSubmitError = ref<string | null>(null)

// Batch dialog state
const isBatchDialogOpen = ref(false)
const isSavingBatch = ref(false)
const batchServerErrorDetail = ref<unknown>(null)
const batchServerErrorMessage = ref<string | null>(null)

// Status dialog state
const isStatusDialogOpen = ref(false)
const statusDialogMode = ref<BusStatusDialogMode>('TOGGLE_OPERATIONAL')
const selectedBusForStatus = ref<BusItem | null>(null)
const deactivationImpact = ref<BusDeactivationImpactResponse | null>(null)
const isLoadingImpact = ref(false)
const isUpdatingStatus = ref(false)
const statusSubmitError = ref<string | null>(null)
const emergencyAffectedCount = ref(0)

// Seat map dialog state
const isSeatMapOpen = ref(false)
const selectedBusForSeats = ref<BusItem | null>(null)

onMounted(async () => {
  busesStore.clearError()
  busesStore.clearFeedback()
  if (cooperativaId.value) {
    await busesStore.fetchBuses()
  }
})

async function reloadBuses() {
  if (!cooperativaId.value) return
  await busesStore.fetchBuses()
}

function openCreateDialog() {
  selectedBusForForm.value = null
  formSubmitError.value = null
  isFormDialogOpen.value = true
}

function openEditDialog(bus: BusItem) {
  selectedBusForForm.value = bus
  formSubmitError.value = null
  isFormDialogOpen.value = true
}

async function handleCreateBus(payload: BusCreatePayload) {
  isSavingBus.value = true
  formSubmitError.value = null
  try {
    await busesStore.addBus(payload)
    isFormDialogOpen.value = false
  } catch (err: unknown) {
    const apiErr = err as ApiError | undefined
    formSubmitError.value = apiErr?.message || 'No se pudo registrar el bus'
  } finally {
    isSavingBus.value = false
  }
}

async function handleUpdateBus(busId: number, payload: BusUpdatePayload) {
  isSavingBus.value = true
  formSubmitError.value = null
  try {
    await busesStore.editBus(busId, payload)
    isFormDialogOpen.value = false
  } catch (err: unknown) {
    const apiErr = err as ApiError | undefined
    formSubmitError.value = apiErr?.message || 'No se pudo actualizar el bus'
  } finally {
    isSavingBus.value = false
  }
}

function openBatchDialog() {
  batchServerErrorDetail.value = null
  batchServerErrorMessage.value = null
  isBatchDialogOpen.value = true
}

async function handleCreateBatch(payload: BusBatchPayload) {
  isSavingBatch.value = true
  batchServerErrorDetail.value = null
  batchServerErrorMessage.value = null
  try {
    await busesStore.addBusesBatch(payload)
    isBatchDialogOpen.value = false
  } catch (err: unknown) {
    const apiErr = err as ApiError | undefined
    batchServerErrorDetail.value = apiErr?.detail ?? null
    batchServerErrorMessage.value = apiErr?.message || 'El lote contiene errores de validación'
  } finally {
    isSavingBatch.value = false
  }
}

async function openStatusDialog(bus: BusItem, mode: BusStatusDialogMode) {
  selectedBusForStatus.value = bus
  statusDialogMode.value = mode
  statusSubmitError.value = null
  deactivationImpact.value = null
  isStatusDialogOpen.value = true

  if (mode === 'DEACTIVATE') {
    isLoadingImpact.value = true
    try {
      deactivationImpact.value = await busesStore.fetchDeactivationImpact(bus.id)
    } catch (err: unknown) {
      const apiErr = err as ApiError | undefined
      statusSubmitError.value =
        apiErr?.message || 'No se pudo consultar el impacto de desactivación'
    } finally {
      isLoadingImpact.value = false
    }
  }
}

async function handleConfirmStatus(targetStatus: BusStatus) {
  if (!selectedBusForStatus.value) return
  isUpdatingStatus.value = true
  statusSubmitError.value = null
  try {
    await busesStore.changeStatus(
      selectedBusForStatus.value.id,
      targetStatus,
      selectedBusForStatus.value.status,
    )
    isStatusDialogOpen.value = false
    if (targetStatus === 'INACTIVO' && deactivationImpact.value?.future_trips_count) {
      await router.push({ name: 'turnos-afectados' })
    }
  } catch (err: unknown) {
    const apiErr = err as ApiError | undefined
    statusSubmitError.value = apiErr?.message || 'No se pudo cambiar el estado del bus'
  } finally {
    isUpdatingStatus.value = false
  }
}

async function handleEmergency(payload: BusEmergencyDeactivationPayload) {
  if (!selectedBusForStatus.value) return
  isUpdatingStatus.value = true
  statusSubmitError.value = null
  try {
    const result = await busesStore.executeEmergencyDeactivation(selectedBusForStatus.value.id, payload)
    emergencyAffectedCount.value = result.affected_future_trip_count
    isStatusDialogOpen.value = false
  } catch (err) {
    statusSubmitError.value = (err as ApiError | undefined)?.message || 'No se pudo ejecutar la baja de emergencia'
  } finally {
    isUpdatingStatus.value = false
  }
}

function openSeatMapDialog(bus: BusItem) {
  selectedBusForSeats.value = bus
  isSeatMapOpen.value = true
}

function handleActiveSeatsUpdated(busId: number, activeSeatsCount: number) {
  busesStore.syncBusActiveSeats(busId, activeSeatsCount)
}

function statusBadgeLabel(status: BusStatus): string {
  if (status === 'EN_SERVICIO') return 'En servicio'
  if (status === 'EN_REPOSO') return 'En reposo'
  return 'Inactivo'
}

function statusBadgeClasses(status: BusStatus): string {
  if (status === 'EN_SERVICIO') {
    return 'border-primary/30 bg-primary/10 text-primary'
  }
  if (status === 'EN_REPOSO') {
    return 'border-secondary/40 bg-secondary/15 text-foreground'
  }
  return 'border-border bg-muted text-muted-foreground'
}
</script>

<template>
  <div class="space-y-6">
    <!-- Header -->
    <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
      <div>
        <h1 class="text-2xl font-bold tracking-tight text-foreground">Buses</h1>
        <p class="text-sm text-muted-foreground mt-1">
          Administre la flota vehicular de su cooperativa, estados operativos y croquis de asientos por unidad.
        </p>
      </div>

      <div
        v-if="cooperativaId && !busesStore.isCooperativeInactive"
        class="flex flex-wrap items-center gap-2"
      >
        <Button
          variant="outline"
          size="sm"
          class="rounded-xl gap-2 cursor-pointer"
          :disabled="busesStore.isLoading"
          data-test="reload-buses-btn"
          @click="reloadBuses"
        >
          <RefreshCw class="w-4 h-4" :class="{ 'animate-spin': busesStore.isLoading }" />
          <span>Actualizar</span>
        </Button>

        <Button
          variant="secondary"
          size="sm"
          class="rounded-xl gap-2 cursor-pointer"
          data-test="open-batch-bus-btn"
          @click="openBatchDialog"
        >
          <Layers class="w-4 h-4" />
          <span>Registro por lote</span>
        </Button>

        <Button
          size="sm"
          class="rounded-xl gap-2 cursor-pointer"
          data-test="open-create-bus-btn"
          @click="openCreateDialog"
        >
          <Plus class="w-4 h-4" />
          <span>Nuevo bus</span>
        </Button>
      </div>
    </div>

    <!-- Missing cooperative notice -->
    <div
      v-if="!cooperativaId"
      class="p-6 rounded-2xl border border-border bg-muted/40 text-foreground flex items-start gap-4"
      data-test="no-coop-notice"
    >
      <AlertCircle class="w-6 h-6 text-primary shrink-0 mt-0.5" />
      <div>
        <h2 class="font-bold text-base">Sin cooperativa asignada</h2>
        <p class="text-sm text-muted-foreground mt-1">
          Su usuario administrador no tiene una cooperativa asignada en el sistema. Contacte al Administrador General.
        </p>
      </div>
    </div>

    <!-- Deactivated cooperative notice ONLY (CA-136) -->
    <div
      v-else-if="busesStore.isCooperativeInactive"
      class="p-6 rounded-2xl border border-destructive/30 bg-destructive/10 text-foreground flex items-start gap-4"
      data-test="coop-inactive-notice"
    >
      <AlertCircle class="w-6 h-6 text-destructive shrink-0 mt-0.5" />
      <div>
        <h2 class="font-bold text-base">Cooperativa desactivada</h2>
        <p class="text-sm text-muted-foreground mt-1">
          El Administrador General ha deshabilitado su cooperativa, por lo que las funciones operativas de gestión de buses y asientos no están disponibles.
        </p>
      </div>
    </div>

    <!-- Active Cooperative Fleet Workspace -->
    <template v-else>
      <!-- Feedback & Error Banners -->
      <div
        v-if="busesStore.feedbackMessage"
        class="p-4 rounded-xl border border-primary/25 bg-primary/10 text-primary text-sm flex items-center justify-between gap-3"
        data-test="buses-feedback-banner"
      >
        <div class="flex items-center gap-2">
          <CheckCircle2 class="w-4 h-4 shrink-0" />
          <span>{{ busesStore.feedbackMessage }}</span>
        </div>
        <button
          type="button"
          class="text-xs font-semibold hover:underline cursor-pointer"
          @click="busesStore.clearFeedback()"
        >
          Descartar
        </button>
      </div>

      <div
        v-if="busesStore.error"
        class="p-4 rounded-xl border border-destructive/30 bg-destructive/10 text-destructive text-sm flex items-center justify-between gap-3"
        data-test="buses-error-banner"
      >
        <div class="flex items-center gap-2">
          <AlertCircle class="w-4 h-4 shrink-0" />
          <span>{{ busesStore.error }}</span>
        </div>
        <button
          type="button"
          class="text-xs font-semibold hover:underline cursor-pointer"
          @click="busesStore.clearError()"
        >
          Cerrar
        </button>
      </div>

      <!-- Fleet KPI Summary Strip -->
      <div class="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div class="rounded-2xl border border-border bg-card p-4 shadow-2xs">
          <span class="text-xs font-medium uppercase tracking-wider text-muted-foreground">
            Flota registrada
          </span>
          <div class="mt-1 text-2xl font-bold text-foreground tabular-nums">
            {{ summaryCounts.total }}
          </div>
        </div>
        <div class="rounded-2xl border border-border bg-card p-4 shadow-2xs">
          <span class="text-xs font-medium uppercase tracking-wider text-muted-foreground">
            En servicio
          </span>
          <div class="mt-1 text-2xl font-bold text-primary tabular-nums">
            {{ summaryCounts.enServicio }}
          </div>
        </div>
        <div class="rounded-2xl border border-border bg-card p-4 shadow-2xs">
          <span class="text-xs font-medium uppercase tracking-wider text-muted-foreground">
            En reposo (retén)
          </span>
          <div class="mt-1 text-2xl font-bold text-foreground tabular-nums">
            {{ summaryCounts.enReposo }}
          </div>
        </div>
        <div class="rounded-2xl border border-border bg-card p-4 shadow-2xs">
          <span class="text-xs font-medium uppercase tracking-wider text-muted-foreground">
            Inactivos
          </span>
          <div class="mt-1 text-2xl font-bold text-muted-foreground tabular-nums">
            {{ summaryCounts.inactivo }}
          </div>
        </div>
      </div>

      <!-- Search and Filter Controls -->
      <div class="rounded-2xl border border-border bg-card p-4 shadow-2xs">
        <div class="grid grid-cols-1 md:grid-cols-12 gap-3 items-center">
          <div class="md:col-span-5 relative">
            <Search class="w-4 h-4 text-muted-foreground absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              v-model="searchQuery"
              type="text"
              placeholder="Buscar por número de bus o placa..."
              class="w-full rounded-xl border border-input bg-background pl-10 pr-3.5 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
              data-test="buses-search-input"
            />
          </div>

          <div class="md:col-span-3">
            <select
              v-model="statusFilter"
              aria-label="Filtrar por estado"
              class="w-full rounded-xl border border-input bg-background px-3.5 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
              data-test="buses-status-filter"
            >
              <option value="">Todos los estados</option>
              <option value="EN_SERVICIO">En servicio</option>
              <option value="EN_REPOSO">En reposo</option>
              <option value="INACTIVO">Inactivo</option>
            </select>
          </div>

          <div class="md:col-span-3">
            <select
              v-model="typeFilter"
              aria-label="Filtrar por tipo de bus"
              class="w-full rounded-xl border border-input bg-background px-3.5 py-2 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
              data-test="buses-type-filter"
            >
              <option value="">Todos los tipos</option>
              <option value="ESTANDAR">Estándar (1 piso)</option>
              <option value="DOBLE_PISO">Doble piso (2 pisos)</option>
            </select>
          </div>

          <div class="md:col-span-1 flex justify-end">
            <Button
              v-if="searchQuery || statusFilter || typeFilter"
              type="button"
              variant="ghost"
              size="sm"
              class="rounded-xl text-xs cursor-pointer"
              data-test="buses-clear-filters"
              @click="resetFilters"
            >
              Limpiar
            </Button>
          </div>
        </div>
      </div>

      <!-- Loading state -->
      <div
        v-if="busesStore.isLoading && busesStore.buses.length === 0"
        class="rounded-2xl border border-border bg-card p-12 flex items-center justify-center gap-3 text-sm text-muted-foreground"
      >
        <Loader2 class="w-5 h-5 animate-spin text-primary" />
        <span>Cargando flota de buses...</span>
      </div>

      <!-- Empty cooperative fleet state -->
      <div
        v-else-if="busesStore.buses.length === 0"
        class="rounded-2xl border border-border bg-card p-10 text-center space-y-3"
        data-test="buses-empty-state"
      >
        <div class="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-primary/10 text-primary">
          <Bus class="w-6 h-6" />
        </div>
        <h3 class="text-base font-bold text-foreground">Aún no hay buses registrados</h3>
        <p class="text-sm text-muted-foreground max-w-md mx-auto">
          Registre su primera unidad de forma individual o utilice el registro por lote para dar de alta varias unidades a la vez.
        </p>
      </div>

      <!-- No filter matches state -->
      <div
        v-else-if="filteredBuses.length === 0"
        class="rounded-2xl border border-border bg-card p-10 text-center space-y-2"
        data-test="buses-no-matches"
      >
        <h3 class="text-base font-bold text-foreground">Sin coincidencias</h3>
        <p class="text-sm text-muted-foreground">
          No se encontraron buses que coincidan con los criterios de búsqueda o filtrado seleccionados.
        </p>
      </div>

      <!-- Buses Table -->
      <PagedRows v-else :items="filteredBuses" v-slot="{ rows }">
        <div
          class="rounded-2xl border border-border bg-card shadow-2xs overflow-x-auto"
          data-test="buses-table-wrapper"
        >
          <table class="w-full text-left text-sm border-collapse">
            <thead class="bg-muted/40 border-b border-border text-xs uppercase tracking-wider text-muted-foreground">
              <tr>
                <th class="px-4 py-3 font-semibold">Unidad</th>
                <th class="px-4 py-3 font-semibold">Placa</th>
                <th class="px-4 py-3 font-semibold">Tipo y pisos</th>
                <th class="px-4 py-3 font-semibold">Asientos (activos / total)</th>
                <th class="px-4 py-3 font-semibold">Marca · Año</th>
                <th class="px-4 py-3 font-semibold">Estado</th>
                <th class="px-4 py-3 font-semibold text-right">Acciones</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-border">
              <tr
                v-for="bus in rows"
                :key="bus.id"
                class="hover:bg-muted/20 transition-colors"
                :data-test="`bus-row-${bus.id}`"
              >
                <td class="px-4 py-3.5 font-mono font-bold text-foreground tabular-nums">
                  #{{ String(bus.bus_number).padStart(3, '0') }}
                </td>

                <td class="px-4 py-3.5">
                  <span class="inline-flex items-center rounded-lg border border-border bg-background px-2.5 py-1 text-xs font-mono font-semibold text-foreground">
                    {{ bus.plate }}
                  </span>
                </td>

                <td class="px-4 py-3.5">
                  <div class="font-medium text-foreground">
                    {{ bus.bus_type === 'DOBLE_PISO' ? 'Doble piso' : 'Estándar' }}
                  </div>
                  <div
                    v-if="bus.bus_type === 'DOBLE_PISO' && bus.first_floor_seat_count !== null"
                    class="text-xs text-muted-foreground tabular-nums"
                  >
                    Piso 1: {{ bus.first_floor_seat_count }} · Piso 2: {{ bus.seat_count - bus.first_floor_seat_count }}
                  </div>
                  <div v-else class="text-xs text-muted-foreground">1 piso</div>
                </td>

                <td class="px-4 py-3.5">
                  <div class="flex items-center gap-2.5">
                    <span
                      class="font-semibold text-foreground tabular-nums"
                      :data-test="`bus-capacity-${bus.id}`"
                    >
                      {{ bus.active_seats_count }} / {{ bus.seat_count }}
                    </span>
                    <div class="h-1.5 w-16 rounded-full bg-muted overflow-hidden">
                      <div
                        class="h-full bg-primary"
                        :style="{
                          width: `${Math.min(100, Math.round((bus.active_seats_count / bus.seat_count) * 100))}%`,
                        }"
                      />
                    </div>
                  </div>
                </td>

                <td class="px-4 py-3.5 text-muted-foreground">
                  <span v-if="bus.brand || bus.manufacture_year" class="text-foreground">
                    {{ bus.brand || 'Sin marca' }}
                    <span v-if="bus.manufacture_year" class="text-muted-foreground tabular-nums">
                      · {{ bus.manufacture_year }}
                    </span>
                  </span>
                  <span v-else class="text-xs text-muted-foreground">No especificado</span>
                </td>

                <td class="px-4 py-3.5">
                  <span
                    class="inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold"
                    :class="statusBadgeClasses(bus.status)"
                    :data-test="`bus-status-badge-${bus.id}`"
                  >
                    {{ statusBadgeLabel(bus.status) }}
                  </span>
                </td>

                <td class="px-4 py-3.5">
                  <div class="flex items-center justify-end gap-1.5">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      class="rounded-xl gap-1.5 text-xs cursor-pointer"
                      :data-test="`manage-seats-btn-${bus.id}`"
                      @click="openSeatMapDialog(bus)"
                    >
                      <Armchair class="w-3.5 h-3.5" />
                      <span>Gestionar asientos</span>
                    </Button>

                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      class="rounded-xl gap-1 text-xs cursor-pointer"
                      title="Editar bus"
                      :data-test="`edit-bus-btn-${bus.id}`"
                      @click="openEditDialog(bus)"
                    >
                      <Pencil class="w-3.5 h-3.5" />
                      <span>Editar bus</span>
                    </Button>

                    <template v-if="bus.status !== 'INACTIVO'">
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        class="rounded-xl gap-1 text-xs cursor-pointer"
                        :title="
                          bus.status === 'EN_SERVICIO' ? 'Pasar a reposo' : 'Pasar a servicio'
                        "
                        :data-test="`toggle-operational-btn-${bus.id}`"
                        @click="openStatusDialog(bus, 'TOGGLE_OPERATIONAL')"
                      >
                        <PauseCircle v-if="bus.status === 'EN_SERVICIO'" class="w-3.5 h-3.5" />
                        <PlayCircle v-else class="w-3.5 h-3.5" />
                        <span>{{ bus.status === 'EN_SERVICIO' ? 'En reposo' : 'En servicio' }}</span>
                      </Button>

                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        class="rounded-xl gap-1 text-xs text-destructive hover:text-destructive cursor-pointer"
                        :data-test="`deactivate-bus-btn-${bus.id}`"
                        @click="openStatusDialog(bus, 'DEACTIVATE')"
                      >
                        <Power class="w-3.5 h-3.5" />
                        <span>Desactivar</span>
                      </Button>
                    </template>

                    <Button
                      v-else
                      type="button"
                      variant="outline"
                      size="sm"
                      class="rounded-xl gap-1 text-xs cursor-pointer"
                      :data-test="`reactivate-bus-btn-${bus.id}`"
                      @click="openStatusDialog(bus, 'REACTIVATE')"
                    >
                      <PlayCircle class="w-3.5 h-3.5 text-primary" />
                      <span>Activar</span>
                    </Button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </PagedRows>
    </template>

    <!-- Modals -->
    <BusFormDialog
      :is-open="isFormDialogOpen"
      :bus="selectedBusForForm"
      :is-submitting="isSavingBus"
      :submit-error="formSubmitError"
      @close="isFormDialogOpen = false"
      @create="handleCreateBus"
      @update="handleUpdateBus"
    />

    <BusBatchDialog
      :is-open="isBatchDialogOpen"
      :is-submitting="isSavingBatch"
      :server-error-detail="batchServerErrorDetail"
      :server-error-message="batchServerErrorMessage"
      @close="isBatchDialogOpen = false"
      @submit="handleCreateBatch"
    />

    <BusStatusDialog
      :is-open="isStatusDialogOpen"
      :mode="statusDialogMode"
      :bus="selectedBusForStatus"
      :impact="deactivationImpact"
      :is-loading-impact="isLoadingImpact"
      :is-submitting="isUpdatingStatus"
      :submit-error="statusSubmitError"
      @close="isStatusDialogOpen = false"
      @confirm="handleConfirmStatus"
      @emergency="handleEmergency"
    />

    <section v-if="emergencyAffectedCount" aria-label="Resultado de la baja de emergencia"
      class="flex flex-wrap items-center gap-2 rounded-xl border border-border bg-card p-4">
      <span class="text-sm">{{ emergencyAffectedCount }} turnos futuros afectados</span>
      <Button as-child variant="outline">
        <RouterLink :to="{ name: 'turnos-afectados' }">Resolver turnos afectados</RouterLink>
      </Button>
    </section>

    <BusSeatMapDialog
      :is-open="isSeatMapOpen"
      :bus="selectedBusForSeats"
      @close="isSeatMapOpen = false"
      @active-count-updated="handleActiveSeatsUpdated"
    />
  </div>
</template>
