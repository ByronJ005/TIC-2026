<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  AlertCircle,
  AlertTriangle,
  CircleDollarSign,
  Coins,
  Loader2,
  Percent,
  Plus,
  RefreshCw,
  RotateCcw,
  Search,
} from '@lucide/vue'
import { Button } from '@/components/ui/button'
import BulkAdjustmentDialog from '@/components/precios/BulkAdjustmentDialog.vue'
import PriceFixedDialog from '@/components/precios/PriceFixedDialog.vue'
import PriceHistoryDialog from '@/components/precios/PriceHistoryDialog.vue'
import RollbackAdjustmentDialog from '@/components/precios/RollbackAdjustmentDialog.vue'
import RoutePriceTable from '@/components/precios/RoutePriceTable.vue'
import TerminalParametersCard from '@/components/precios/TerminalParametersCard.vue'
import CooperativaFareFormDialog from '@/components/tarifas/CooperativaFareFormDialog.vue'
import CooperativaFareTable from '@/components/tarifas/CooperativaFareTable.vue'
import { useRoutePrices } from '@/composables/useRoutePrices'
import { ERROR_NO_ELIGIBLE_ROUTES_FOR_ADJUSTMENT } from '@/lib/pricing-validators'
import type { ApiError } from '@/services/api-client'
import type {
  PriceFixedPayload,
  PriceHistoryResponse,
  RoutePriceItem,
} from '@/services/precios.service'
import type { CooperativaFare, CooperativaFarePayload } from '@/services/tarifas.service'
import { useAuthStore } from '@/stores/auth.store'
import { usePreciosStore } from '@/stores/precios.store'
import { useTarifasStore } from '@/stores/tarifas.store'

const authStore = useAuthStore()
const preciosStore = usePreciosStore()
const tarifasStore = useTarifasStore()

const cooperativaId = computed(() => authStore.user?.cooperativa_id ?? 0)
const activeTab = ref<'precios' | 'tarifas'>('precios')

const specificRoutesRef = computed(() => preciosStore.coopSpecificRoutes)
const { searchQuery, statusFilter, priceFilter, filteredRoutes, eligibleForBulkCount } =
  useRoutePrices(specificRoutesRef)

// Route Price Modals
const isFixedDialogOpen = ref(false)
const selectedRouteForPrice = ref<RoutePriceItem | null>(null)
const isSavingPrice = ref(false)
const priceSubmitError = ref<string | null>(null)
const isBulkDialogOpen = ref(false)
const isRollbackDialogOpen = ref(false)

const isHistoryOpen = ref(false)
const isHistoryLoading = ref(false)
const selectedHistory = ref<PriceHistoryResponse | null>(null)

// Cooperative Fare Modals
const isFareDialogOpen = ref(false)
const selectedFare = ref<CooperativaFare | null>(null)
const isSavingFare = ref(false)
const fareSubmitError = ref<string | null>(null)

const fareToToggle = ref<CooperativaFare | null>(null)
const isTogglingFare = ref(false)

onMounted(async () => {
  preciosStore.error = null
  tarifasStore.error = null
  if (cooperativaId.value) {
    await loadAll()
  }
})

async function loadAll() {
  if (!cooperativaId.value) return
  await preciosStore.fetchCoopPricingDashboard()
  if (!preciosStore.isCooperativeInactive) {
    await tarifasStore.fetchFares()
  }
}

function openFixedPriceModal(route: RoutePriceItem) {
  selectedRouteForPrice.value = route
  priceSubmitError.value = null
  isFixedDialogOpen.value = true
}

async function handleSaveFixedPrice(payload: PriceFixedPayload) {
  if (!selectedRouteForPrice.value) return
  isSavingPrice.value = true
  priceSubmitError.value = null
  try {
    await preciosStore.saveFixedPrice('COOPERATIVA', selectedRouteForPrice.value.id, payload)
    isFixedDialogOpen.value = false
  } catch (err: unknown) {
    const apiErr = err as ApiError | undefined
    priceSubmitError.value = apiErr?.message || 'No se pudo actualizar el precio fijo'
  } finally {
    isSavingPrice.value = false
  }
}

function openBulkAdjustmentModal() {
  if (eligibleForBulkCount.value === 0) {
    preciosStore.error = ERROR_NO_ELIGIBLE_ROUTES_FOR_ADJUSTMENT
    return
  }
  preciosStore.error = null
  isBulkDialogOpen.value = true
}

async function openHistoryModal(
  route: RoutePriceItem,
  mode: 'COOP_ADOPTED' | 'COOP_OWN',
) {
  selectedHistory.value = null
  isHistoryOpen.value = true
  isHistoryLoading.value = true
  try {
    selectedHistory.value = await preciosStore.fetchHistory(mode, route.id)
  } catch (err: unknown) {
    const apiErr = err as ApiError | undefined
    preciosStore.error = apiErr?.message || 'No se pudo cargar el historial de precios'
    isHistoryOpen.value = false
  } finally {
    isHistoryLoading.value = false
  }
}

function openCreateFareModal() {
  selectedFare.value = null
  fareSubmitError.value = null
  isFareDialogOpen.value = true
}

function openEditFareModal(fare: CooperativaFare) {
  selectedFare.value = fare
  fareSubmitError.value = null
  isFareDialogOpen.value = true
}

async function handleSaveFare(payload: CooperativaFarePayload) {
  isSavingFare.value = true
  fareSubmitError.value = null
  try {
    if (selectedFare.value) {
      await tarifasStore.updateFare(selectedFare.value.id, payload)
    } else {
      await tarifasStore.createFare(payload)
    }
    isFareDialogOpen.value = false
  } catch (err: unknown) {
    const apiErr = err as ApiError | undefined
    fareSubmitError.value = apiErr?.message || 'No se pudo guardar la tarifa'
  } finally {
    isSavingFare.value = false
  }
}

function requestToggleFareStatus(fare: CooperativaFare) {
  fareToToggle.value = fare
}

async function confirmToggleFareStatus() {
  if (!fareToToggle.value) return
  isTogglingFare.value = true
  try {
    await tarifasStore.toggleFareStatus(fareToToggle.value.id, !fareToToggle.value.is_active)
    fareToToggle.value = null
  } catch (err: unknown) {
    const apiErr = err as ApiError | undefined
    tarifasStore.error = apiErr?.message || 'No se pudo cambiar el estado de la tarifa'
    fareToToggle.value = null
  } finally {
    isTogglingFare.value = false
  }
}
</script>

<template>
  <div class="space-y-6" data-test="precios-tarifas-coop-view">
    <!-- Header -->
    <div class="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
      <div>
        <h1 class="text-2xl font-bold tracking-tight text-foreground">
          Precios y tarifas específicas
        </h1>
        <p class="text-sm text-muted-foreground">
          Gestione los precios base de sus rutas específicas y el catálogo de tarifas propias de su cooperativa.
        </p>
      </div>

      <div class="flex items-center gap-2">
        <Button
          variant="outline"
          size="sm"
          class="rounded-xl gap-2 cursor-pointer"
          :disabled="preciosStore.isLoading || tarifasStore.isLoading"
          @click="loadAll"
        >
          <RefreshCw
            class="w-4 h-4"
            :class="{ 'animate-spin': preciosStore.isLoading || tarifasStore.isLoading }"
          />
          <span>Actualizar</span>
        </Button>
      </div>
    </div>

    <!-- No assigned cooperative notice -->
    <div
      v-if="!cooperativaId"
      class="p-6 rounded-2xl border border-border bg-muted/40 text-foreground flex items-start gap-4"
      data-test="no-coop-notice"
    >
      <AlertCircle class="w-6 h-6 text-primary shrink-0 mt-0.5" />
      <div>
        <h3 class="font-bold text-base">Sin cooperativa asignada</h3>
        <p class="text-sm text-muted-foreground mt-1">
          Su usuario administrador no tiene una cooperativa asignada en el sistema. Contacte al Administrador General.
        </p>
      </div>
    </div>

    <!-- Deactivated cooperative notice ONLY (CA-121) -->
    <div
      v-else-if="preciosStore.isCooperativeInactive"
      class="p-6 rounded-2xl border border-destructive/30 bg-destructive/10 text-foreground flex items-start gap-4"
      data-test="coop-inactive-notice"
    >
      <AlertCircle class="w-6 h-6 text-destructive shrink-0 mt-0.5" />
      <div>
        <h3 class="font-bold text-base">Cooperativa desactivada</h3>
        <p class="text-sm text-muted-foreground mt-1">
          Por el momento, su cooperativa se encuentra desactivada. El Administrador General ha deshabilitado su cooperativa, por lo que no es posible gestionar precios ni tarifas.
        </p>
      </div>
    </div>

    <!-- Active Cooperative Content -->
    <template v-else>
      <!-- Feedback & Error Banners -->
      <div
        v-if="preciosStore.feedbackMessage || tarifasStore.feedbackMessage"
        class="p-4 rounded-xl border border-primary/20 bg-primary/10 text-primary text-sm flex items-center justify-between"
        data-test="coop-feedback-banner"
      >
        <span>{{ preciosStore.feedbackMessage || tarifasStore.feedbackMessage }}</span>
        <button
          type="button"
          class="text-xs font-semibold hover:underline cursor-pointer"
          @click="
            preciosStore.clearFeedback();
            tarifasStore.clearFeedback()
          "
        >
          Descartar
        </button>
      </div>

      <div
        v-if="preciosStore.error || tarifasStore.error"
        class="p-4 rounded-xl border border-destructive/30 bg-destructive/10 text-destructive text-sm flex items-center justify-between"
        data-test="coop-error-banner"
      >
        <span>{{ preciosStore.error || tarifasStore.error }}</span>
        <button
          type="button"
          class="text-xs font-semibold hover:underline cursor-pointer"
          @click="
            preciosStore.error = null;
            tarifasStore.error = null
          "
        >
          Descartar
        </button>
      </div>

      <!-- Tabs Navigation -->
      <div
        role="tablist"
        aria-label="Secciones de precios y tarifas"
        class="inline-flex rounded-2xl border border-border bg-muted/60 p-1.5 gap-1.5"
      >
        <button
          type="button"
          role="tab"
          :aria-selected="activeTab === 'precios'"
          class="inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition-all cursor-pointer"
          :class="
            activeTab === 'precios'
              ? 'bg-primary text-primary-foreground shadow-sm'
              : 'text-muted-foreground hover:bg-background/70 hover:text-foreground'
          "
          data-test="tab-precios-rutas"
          @click="activeTab = 'precios'"
        >
          <Coins class="w-4 h-4" />
          <span>Precios de rutas</span>
        </button>

        <button
          type="button"
          role="tab"
          :aria-selected="activeTab === 'tarifas'"
          class="inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition-all cursor-pointer"
          :class="
            activeTab === 'tarifas'
              ? 'bg-primary text-primary-foreground shadow-sm'
              : 'text-muted-foreground hover:bg-background/70 hover:text-foreground'
          "
          data-test="tab-tarifas"
          @click="activeTab = 'tarifas'"
        >
          <CircleDollarSign class="w-4 h-4" />
          <span>Tarifas</span>
        </button>
      </div>

      <!-- TAB 1: Precios de rutas -->
      <div v-if="activeTab === 'precios'" class="space-y-8" data-test="panel-precios-rutas">
        <!-- Adopted General Routes (Read-Only) -->
        <section class="space-y-3" data-test="adopted-routes-prices-section">
          <div>
            <h2 class="text-lg font-bold text-foreground">
              Rutas generales adoptadas (Solo lectura)
            </h2>
            <p class="text-xs text-muted-foreground">
              El precio vigente de las rutas generales es administrado por el Terminal Terrestre.
            </p>
          </div>

          <RoutePriceTable
            :routes="preciosStore.adoptedGeneralRoutes"
            :read-only="true"
            :show-adoption-status="true"
            empty-message="Su cooperativa aún no ha adoptado rutas generales."
            @view-history="(r) => openHistoryModal(r, 'COOP_ADOPTED')"
          />
        </section>

        <!-- Cooperative Own Routes ("Mis rutas") -->
        <section class="space-y-4" data-test="own-routes-prices-section">
          <div class="flex flex-col md:flex-row md:items-center justify-between gap-3">
            <div>
              <h2 class="text-lg font-bold text-foreground">Mis rutas (Rutas específicas)</h2>
              <p class="text-xs text-muted-foreground">
                Asigne precios fijos individuales o aplique ajustes porcentuales masivos a sus rutas propias.
              </p>
            </div>

            <div class="flex flex-wrap items-center gap-2 self-start md:self-auto">
              <Button
                v-if="preciosStore.coopLastReversible.has_reversible"
                variant="outline"
                size="sm"
                class="rounded-xl gap-2 cursor-pointer"
                data-test="btn-open-rollback-coop"
                @click="isRollbackDialogOpen = true"
              >
                <RotateCcw class="w-4 h-4" />
                <span>Cancelar ajuste masivo</span>
              </Button>

              <Button
                size="sm"
                class="rounded-xl gap-2 cursor-pointer"
                data-test="btn-open-bulk-coop"
                @click="openBulkAdjustmentModal"
              >
                <Percent class="w-4 h-4" />
                <span>Ajuste porcentual</span>
              </Button>
            </div>
          </div>

          <div class="flex flex-wrap items-center gap-2">
            <div class="relative">
              <Search class="w-4 h-4 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                v-model="searchQuery"
                type="text"
                placeholder="Buscar en mis rutas..."
                class="rounded-xl border border-input bg-background pl-9 pr-3.5 py-1.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
              />
            </div>

            <select
              v-model="statusFilter"
              aria-label="Filtrar mis rutas por estado"
              class="rounded-xl border border-input bg-background px-3 py-1.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
            >
              <option value="all">Todos los estados</option>
              <option value="active">Activas</option>
              <option value="inactive">Inactivas</option>
            </select>

            <select
              v-model="priceFilter"
              aria-label="Filtrar mis rutas por precio"
              class="rounded-xl border border-input bg-background px-3 py-1.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
            >
              <option value="all">Con y sin precio</option>
              <option value="with_price">Con precio</option>
              <option value="without_price">Sin precio</option>
            </select>
          </div>

          <div
            v-if="preciosStore.isLoading"
            class="py-10 flex items-center justify-center gap-2 text-muted-foreground"
          >
            <Loader2 class="w-5 h-5 animate-spin text-primary" />
            <span>Cargando precios...</span>
          </div>

          <RoutePriceTable
            v-else
            :routes="filteredRoutes"
            :read-only="false"
            empty-message="Su cooperativa no tiene rutas específicas que coincidan con el filtro."
            @edit-price="openFixedPriceModal"
            @view-history="(r) => openHistoryModal(r, 'COOP_OWN')"
          />
        </section>
      </div>

      <!-- TAB 2: Tarifas -->
      <div v-else class="space-y-8" data-test="panel-tarifas">
        <TerminalParametersCard
          :national-fares="preciosStore.nationalFares"
          :terminal-fees="preciosStore.terminalFees"
        />

        <section class="space-y-4">
          <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h2 class="text-lg font-bold text-foreground">Tarifas propias de la cooperativa</h2>
              <p class="text-xs text-muted-foreground">
                Administre descuentos institucionales/convenios y recargos por servicios diferenciados (VIP).
              </p>
            </div>

            <Button
              size="sm"
              class="rounded-xl gap-2 cursor-pointer self-start sm:self-auto"
              data-test="btn-new-coop-fare"
              @click="openCreateFareModal"
            >
              <Plus class="w-4 h-4" />
              <span>Nueva tarifa</span>
            </Button>
          </div>

          <div
            v-if="tarifasStore.isLoading"
            class="py-10 flex items-center justify-center gap-2 text-muted-foreground"
          >
            <Loader2 class="w-5 h-5 animate-spin text-primary" />
            <span>Cargando tarifas...</span>
          </div>

          <CooperativaFareTable
            v-else
            :fares="tarifasStore.fares"
            @edit="openEditFareModal"
            @toggle-status="requestToggleFareStatus"
          />
        </section>
      </div>
    </template>

    <!-- Modals -->
    <PriceFixedDialog
      :is-open="isFixedDialogOpen"
      :route="selectedRouteForPrice"
      :is-submitting="isSavingPrice"
      :submit-error="priceSubmitError"
      @close="isFixedDialogOpen = false"
      @submit="handleSaveFixedPrice"
    />

    <BulkAdjustmentDialog
      :is-open="isBulkDialogOpen"
      scope="COOPERATIVA"
      @close="isBulkDialogOpen = false"
      @applied="loadAll"
    />

    <RollbackAdjustmentDialog
      :is-open="isRollbackDialogOpen"
      scope="COOPERATIVA"
      @close="isRollbackDialogOpen = false"
      @reverted="loadAll"
    />

    <PriceHistoryDialog
      :is-open="isHistoryOpen"
      :history-data="selectedHistory"
      :is-loading="isHistoryLoading"
      @close="isHistoryOpen = false"
    />

    <CooperativaFareFormDialog
      :is-open="isFareDialogOpen"
      :fare="selectedFare"
      :is-submitting="isSavingFare"
      :submit-error="fareSubmitError"
      @close="isFareDialogOpen = false"
      @submit="handleSaveFare"
    />

    <!-- Fare Status Toggle Confirmation Modal -->
    <div
      v-if="fareToToggle"
      class="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4"
      data-test="confirm-toggle-fare-dialog"
    >
      <div class="w-full max-w-md rounded-2xl border border-border bg-card p-6 shadow-2xl space-y-4">
        <div class="flex items-start gap-3">
          <div class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <AlertTriangle class="w-5 h-5" />
          </div>
          <div>
            <h3 class="text-base font-bold text-foreground">
              {{ fareToToggle.is_active ? 'Desactivar tarifa' : 'Activar tarifa' }}
            </h3>
            <p class="text-sm text-muted-foreground mt-1">
              ¿Confirma que desea {{ fareToToggle.is_active ? 'desactivar' : 'reactivar' }} la tarifa
              <span class="font-semibold text-foreground">{{ fareToToggle.name }}</span>?
            </p>
          </div>
        </div>

        <div class="flex justify-end gap-2 pt-2">
          <Button
            variant="outline"
            class="rounded-xl cursor-pointer"
            :disabled="isTogglingFare"
            @click="fareToToggle = null"
          >
            Cancelar
          </Button>
          <Button
            class="rounded-xl gap-2 cursor-pointer"
            :disabled="isTogglingFare"
            data-test="btn-confirm-toggle-fare"
            @click="confirmToggleFareStatus"
          >
            <Loader2 v-if="isTogglingFare" class="w-4 h-4 animate-spin" />
            <span>Confirmar</span>
          </Button>
        </div>
      </div>
    </div>
  </div>
</template>
