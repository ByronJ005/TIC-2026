<script setup lang="ts">
import PagedRows from '@/components/PagedRows.vue'
import { CheckCircle2, Coins, History, Pencil, Plus, XCircle } from '@lucide/vue'
import { Button } from '@/components/ui/button'
import { formatUsdPrice } from '@/lib/pricing-validators'
import type { RoutePriceItem } from '@/services/precios.service'

withDefaults(
  defineProps<{
    routes: RoutePriceItem[]
    readOnly?: boolean
    showAdoptionStatus?: boolean
    emptyMessage?: string
  }>(),
  {
    readOnly: false,
    showAdoptionStatus: false,
    emptyMessage: 'No se encontraron rutas para mostrar.',
  },
)

const emit = defineEmits<{
  (e: 'edit-price', route: RoutePriceItem): void
  (e: 'view-history', route: RoutePriceItem): void
}>()

function hasPrice(route: RoutePriceItem): boolean {
  return route.current_price !== null && route.current_price !== undefined
}
</script>

<template>
  <div class="rounded-2xl border border-border bg-card overflow-hidden shadow-xs">
    <div v-if="routes.length === 0" class="p-8 text-center text-sm text-muted-foreground" data-test="empty-routes-price">
      {{ emptyMessage }}
    </div>

    <PagedRows v-else :items="routes" v-slot="{ rows }">
      <div class="overflow-x-auto">
        <table class="w-full text-sm text-left" data-test="route-price-table">
          <thead>
            <tr class="border-b border-border bg-muted/30 text-xs uppercase tracking-wider text-muted-foreground">
              <th class="px-4 py-3 font-semibold">Ruta</th>
              <th class="px-4 py-3 font-semibold">Distancia</th>
              <th class="px-4 py-3 font-semibold">Estado</th>
              <th v-if="showAdoptionStatus" class="px-4 py-3 font-semibold">Operación propia</th>
              <th class="px-4 py-3 font-semibold text-right">Precio vigente</th>
              <th class="px-4 py-3 font-semibold text-right">Acciones</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr
              v-for="route in rows"
              :key="route.id"
              class="hover:bg-muted/20 transition-colors"
              :data-test="`route-price-row-${route.id}`"
            >
              <td class="px-4 py-3">
                <div class="font-semibold text-foreground">{{ route.name }}</div>
                <div
                  v-if="route.origin_name && route.destination_name"
                  class="text-xs text-muted-foreground"
                >
                  {{ route.origin_name }} - {{ route.destination_name }}
                </div>
              </td>

              <td class="px-4 py-3 text-muted-foreground">
                {{ Number(route.distance_km).toFixed(2) }} km
              </td>

              <td class="px-4 py-3">
                <span
                  class="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold border"
                  :class="
                    route.is_active
                      ? 'bg-primary/10 text-primary border-primary/20'
                      : 'bg-muted text-muted-foreground border-border'
                  "
                >
                  <CheckCircle2 v-if="route.is_active" class="w-3 h-3" />
                  <XCircle v-else class="w-3 h-3" />
                  {{ route.is_active ? 'Activa' : 'Inactiva' }}
                </span>
              </td>

              <td v-if="showAdoptionStatus" class="px-4 py-3">
                <span
                  class="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium border"
                  :class="
                    route.adoption_is_active
                      ? 'bg-secondary text-secondary-foreground border-border'
                      : 'bg-muted text-muted-foreground border-border'
                  "
                >
                  {{ route.adoption_is_active ? 'Operando' : 'Pausada' }}
                </span>
              </td>

              <td class="px-4 py-3 text-right">
                <span
                  v-if="hasPrice(route)"
                  class="inline-flex items-center gap-1 font-bold text-foreground"
                  data-test="current-price-badge"
                >
                  <Coins class="w-3.5 h-3.5 text-primary" />
                  {{ formatUsdPrice(route.current_price) }}
                </span>
                <span
                  v-else
                  class="inline-flex items-center rounded-full border border-border bg-muted px-2.5 py-0.5 text-xs font-medium text-muted-foreground"
                  data-test="no-price-badge"
                >
                  Sin precio
                </span>
              </td>

              <td class="px-4 py-3 text-right">
                <div class="inline-flex items-center justify-end gap-2">
                  <Button
                    v-if="!readOnly"
                    variant="outline"
                    size="sm"
                    class="rounded-xl gap-1.5 cursor-pointer"
                    :data-test="`btn-set-price-${route.id}`"
                    @click="emit('edit-price', route)"
                  >
                    <Pencil v-if="hasPrice(route)" class="w-3.5 h-3.5" />
                    <Plus v-else class="w-3.5 h-3.5" />
                    <span>{{ hasPrice(route) ? 'Editar precio' : 'Asignar precio' }}</span>
                  </Button>

                  <Button
                    variant="ghost"
                    size="sm"
                    class="rounded-xl gap-1.5 cursor-pointer"
                    :data-test="`btn-history-${route.id}`"
                    @click="emit('view-history', route)"
                  >
                    <History class="w-3.5 h-3.5" />
                    <span>Ver historial</span>
                  </Button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </PagedRows>
  </div>
</template>
