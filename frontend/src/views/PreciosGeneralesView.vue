<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  Building2,
  ChevronDown,
  Loader2,
  Percent,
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
import { useRoutePrices } from '@/composables/useRoutePrices'
import { ERROR_NO_ELIGIBLE_ROUTES_FOR_ADJUSTMENT } from '@/lib/pricing-validators'
import type { ApiError } from '@/services/api-client'
import type {
  PriceFixedPayload,
  PriceHistoryResponse,
  RoutePriceItem,
} from '@/services/precios.service'
import { usePreciosStore } from '@/stores/precios.store'

const store = usePreciosStore()
const generalRoutesRef = computed(() => store.generalRoutes)
const { searchQuery, statusFilter, priceFilter, filteredRoutes, eligibleForBulkCount } =
  useRoutePrices(generalRoutesRef)

const terminalEligibleForBulkCount = computed(() => {
  const specificEligible = store.specificRoutesSupervision
    .filter((group) => group.cooperativa_is_active)
    .reduce(
      (sum, group) =>
        sum +
        group.routes.filter(
          (r) => r.is_active && r.current_price !== null && r.current_price !== undefined,
        ).length,
      0,
    )
  return eligibleForBulkCount.value + specificEligible
})

const isFixedDialogOpen = ref(false)
const selectedRouteForPrice = ref<RoutePriceItem | null>(null)
const isSavingPrice = ref(false)
const priceSubmitError = ref<string | null>(null)

const isBulkDialogOpen = ref(false)
const isRollbackDialogOpen = ref(false)

const isHistoryOpen = ref(false)
const isHistoryLoading = ref(false)
const selectedHistory = ref<PriceHistoryResponse | null>(null)

const expandedCoops = ref<Record<number, boolean>>({})

onMounted(async () => {
  await loadData()
})

async function loadData() {
  await store.fetchGeneralPricingDashboard()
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
    await store.saveFixedPrice('GENERAL', selectedRouteForPrice.value.id, payload)
    isFixedDialogOpen.value = false
  } catch (err: unknown) {
    const apiErr = err as ApiError | undefined
    priceSubmitError.value = apiErr?.message || 'No se pudo actualizar el precio fijo'
  } finally {
    isSavingPrice.value = false
  }
}

function openBulkAdjustmentModal() {
  if (terminalEligibleForBulkCount.value === 0) {
    store.error = ERROR_NO_ELIGIBLE_ROUTES_FOR_ADJUSTMENT
    return
  }
  store.error = null
  isBulkDialogOpen.value = true
}

async function handleBulkApplied() {
  await loadData()
}

async function openHistoryModal(
  route: RoutePriceItem,
  mode: 'GENERAL' | 'SUPERVISION_SPECIFIC',
) {
  selectedHistory.value = null
  isHistoryOpen.value = true
  isHistoryLoading.value = true
  try {
    selectedHistory.value = await store.fetchHistory(mode, route.id)
  } catch (err: unknown) {
    const apiErr = err as ApiError | undefined
    store.error = apiErr?.message || 'No se pudo cargar el historial de precios'
    isHistoryOpen.value = false
  } finally {
    isHistoryLoading.value = false
  }
}

function toggleCoopAccordion(coopId: number) {
  expandedCoops.value[coopId] = !expandedCoops.value[coopId]
}
</script>

<template>
  <div class="space-y-6" data-test="precios-generales-view">
    <!-- Header -->
    <div class="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
      <div>
        <h1 class="text-2xl font-bold tracking-tight text-foreground">Precios generales</h1>
        <p class="text-sm text-muted-foreground">
          Gestione el precio vigente e historial de las rutas generales y consulte los parámetros normativos del terminal.
        </p>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <Button
          variant="outline"
          size="sm"
          class="rounded-xl gap-2 cursor-pointer"
          :disabled="store.isLoading"
          @click="loadData"
        >
          <RefreshCw class="w-4 h-4" :class="{ 'animate-spin': store.isLoading }" />
          <span>Actualizar</span>
        </Button>

        <Button
          v-if="store.generalLastReversible.has_reversible"
          variant="outline"
          size="sm"
          class="rounded-xl gap-2 cursor-pointer"
          data-test="btn-open-rollback-general"
          @click="isRollbackDialogOpen = true"
        >
          <RotateCcw class="w-4 h-4" />
          <span>Cancelar ajuste masivo</span>
        </Button>

        <Button
          size="sm"
          class="rounded-xl gap-2 cursor-pointer"
          data-test="btn-open-bulk-general"
          @click="openBulkAdjustmentModal"
        >
          <Percent class="w-4 h-4" />
          <span>Ajuste porcentual</span>
        </Button>
      </div>
    </div>

    <!-- Feedback Banner -->
    <div
      v-if="store.feedbackMessage"
      class="p-4 rounded-xl border border-primary/20 bg-primary/10 text-primary text-sm flex items-center justify-between"
      data-test="feedback-banner"
    >
      <span>{{ store.feedbackMessage }}</span>
      <button
        type="button"
        class="text-xs font-semibold hover:underline cursor-pointer"
        @click="store.clearFeedback"
      >
        Descartar
      </button>
    </div>

    <!-- Error Banner -->
    <div
      v-if="store.error"
      class="p-4 rounded-xl border border-destructive/30 bg-destructive/10 text-destructive text-sm flex items-center justify-between"
      data-test="error-banner"
    >
      <span>{{ store.error }}</span>
      <button
        type="button"
        class="text-xs font-semibold hover:underline cursor-pointer"
        @click="store.error = null"
      >
        Descartar
      </button>
    </div>

    <!-- Read-only Normative Parameters -->
    <TerminalParametersCard
      :national-fares="store.nationalFares"
      :terminal-fees="store.terminalFees"
    />

    <!-- General Routes Prices Section -->
    <section class="space-y-4">
      <div class="flex flex-col md:flex-row md:items-center justify-between gap-3">
        <h2 class="text-lg font-bold text-foreground">Rutas generales del terminal</h2>

        <div class="flex flex-wrap items-center gap-2">
          <div class="relative">
            <Search class="w-4 h-4 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              v-model="searchQuery"
              type="text"
              placeholder="Buscar por ruta, origen o destino..."
              class="rounded-xl border border-input bg-background pl-9 pr-3.5 py-1.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
              data-test="general-price-search"
            />
          </div>

          <select
            v-model="statusFilter"
            aria-label="Filtrar por estado"
            class="rounded-xl border border-input bg-background px-3 py-1.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
          >
            <option value="all">Todos los estados</option>
            <option value="active">Activas</option>
            <option value="inactive">Inactivas</option>
          </select>

          <select
            v-model="priceFilter"
            aria-label="Filtrar por precio"
            class="rounded-xl border border-input bg-background px-3 py-1.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
          >
            <option value="all">Con y sin precio</option>
            <option value="with_price">Con precio</option>
            <option value="without_price">Sin precio</option>
          </select>
        </div>
      </div>

      <div v-if="store.isLoading" class="py-12 flex items-center justify-center gap-2 text-muted-foreground">
        <Loader2 class="w-5 h-5 animate-spin text-primary" />
        <span>Cargando precios de rutas...</span>
      </div>

      <RoutePriceTable
        v-else
        :routes="filteredRoutes"
        :read-only="false"
        empty-message="No se encontraron rutas generales que coincidan con los criterios."
        @edit-price="openFixedPriceModal"
        @view-history="(r) => openHistoryModal(r, 'GENERAL')"
      />
    </section>

    <!-- Supervision Read-Only Section: Cooperative Specific Routes -->
    <section class="space-y-4 pt-2" data-test="specific-routes-supervision-section">
      <div>
        <h2 class="text-lg font-bold text-foreground">
          Precios de rutas específicas por cooperativa (Solo lectura)
        </h2>
        <p class="text-xs text-muted-foreground">
          Supervisión administrativa de los precios base e historiales definidos por cada cooperativa.
        </p>
      </div>

      <div
        v-if="store.specificRoutesSupervision.length === 0"
        class="rounded-2xl border border-border bg-card p-6 text-center text-sm text-muted-foreground"
      >
        Ninguna cooperativa ha registrado rutas específicas todavía.
      </div>

      <div v-else class="space-y-3">
        <div
          v-for="group in store.specificRoutesSupervision"
          :key="group.cooperativa_id"
          class="rounded-2xl border border-border bg-card overflow-hidden"
        >
          <button
            type="button"
            class="w-full flex items-center justify-between px-5 py-3.5 bg-muted/20 hover:bg-muted/40 transition-colors cursor-pointer"
            @click="toggleCoopAccordion(group.cooperativa_id)"
          >
            <div class="flex items-center gap-3">
              <Building2 class="w-4 h-4 text-primary" />
              <span class="font-semibold text-sm text-foreground">{{ group.cooperativa_name }}</span>
              <span class="rounded-full bg-muted px-2.5 py-0.5 text-xs text-muted-foreground">
                {{ group.routes.length }} ruta(s)
              </span>
            </div>
            <ChevronDown
              class="w-4 h-4 text-muted-foreground transition-transform"
              :class="{ 'rotate-180': expandedCoops[group.cooperativa_id] !== false }"
            />
          </button>

          <div v-if="expandedCoops[group.cooperativa_id] !== false" class="p-4">
            <RoutePriceTable
              :routes="group.routes"
              :read-only="true"
              empty-message="Sin rutas específicas registradas."
              @view-history="(r) => openHistoryModal(r, 'SUPERVISION_SPECIFIC')"
            />
          </div>
        </div>
      </div>
    </section>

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
      scope="GENERAL"
      @close="isBulkDialogOpen = false"
      @applied="handleBulkApplied"
    />

    <RollbackAdjustmentDialog
      :is-open="isRollbackDialogOpen"
      scope="GENERAL"
      @close="isRollbackDialogOpen = false"
      @reverted="handleBulkApplied"
    />

    <PriceHistoryDialog
      :is-open="isHistoryOpen"
      :history-data="selectedHistory"
      :is-loading="isHistoryLoading"
      @close="isHistoryOpen = false"
    />
  </div>
</template>
