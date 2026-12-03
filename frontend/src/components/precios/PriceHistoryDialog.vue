<script setup lang="ts">
import { History, Loader2, X } from '@lucide/vue'
import { Button } from '@/components/ui/button'
import { formatUsdPrice } from '@/lib/pricing-validators'
import type { PriceHistoryResponse } from '@/services/precios.service'

defineProps<{
  isOpen: boolean
  historyData: PriceHistoryResponse | null
  isLoading?: boolean
}>()

const emit = defineEmits<{
  (e: 'close'): void
}>()

function formatDateTime(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleString('es-EC', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function formatChangeType(
  type: 'FIJO' | 'PORCENTAJE' | 'REVERSION',
  pct?: string | number | null,
): string {
  if (type === 'FIJO') return 'Fijo'
  if (type === 'REVERSION') return 'Reversión'
  if (pct === null || pct === undefined) return 'Porcentaje'
  const num = Number(pct)
  const sign = num > 0 ? '+' : ''
  return `Porcentaje (${sign}${num}%)`
}
</script>

<template>
  <div
    v-if="isOpen"
    class="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4 overflow-y-auto"
    data-test="price-history-dialog"
  >
    <div
      class="relative w-full max-w-3xl rounded-2xl border border-border bg-card shadow-2xl my-8 overflow-hidden"
      @click.stop
    >
      <div class="flex items-center justify-between border-b border-border px-6 py-4 bg-muted/20">
        <div class="flex items-center gap-3">
          <div class="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <History class="w-5 h-5" />
          </div>
          <div>
            <h2 class="text-base font-bold text-foreground">
              Historial de precios{{ historyData ? ` - ${historyData.route_name}` : '' }}
            </h2>
            <p class="text-xs text-muted-foreground">
              Precio vigente: {{ formatUsdPrice(historyData?.current_price) }}
            </p>
          </div>
        </div>

        <button
          type="button"
          class="rounded-xl p-2 text-muted-foreground hover:bg-muted hover:text-foreground transition-colors cursor-pointer"
          title="Cerrar"
          @click="emit('close')"
        >
          <X class="w-5 h-5" />
        </button>
      </div>

      <div class="p-6">
        <div v-if="isLoading" class="py-10 flex items-center justify-center gap-2 text-sm text-muted-foreground">
          <Loader2 class="w-5 h-5 animate-spin text-primary" />
          <span>Cargando historial...</span>
        </div>

        <div
          v-else-if="!historyData || historyData.items.length === 0"
          class="py-10 text-center text-sm text-muted-foreground"
          data-test="empty-history"
        >
          Esta ruta aún no registra cambios de precio en su historial.
        </div>

        <div v-else class="overflow-x-auto max-h-96">
          <table class="w-full text-sm text-left" data-test="price-history-table">
            <thead>
              <tr class="border-b border-border text-xs uppercase tracking-wider text-muted-foreground">
                <th class="py-2.5 pr-3 font-semibold">Fecha / Hora</th>
                <th class="py-2.5 px-3 font-semibold text-right">Anterior</th>
                <th class="py-2.5 px-3 font-semibold text-right">Nuevo</th>
                <th class="py-2.5 px-3 font-semibold text-center" data-test="history-modality-header">
                  Modalidad
                </th>
                <th class="py-2.5 px-3 font-semibold">Motivo</th>
                <th class="py-2.5 pl-3 font-semibold">Responsable</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-border">
              <tr v-for="item in historyData.items" :key="item.id" data-test="history-row">
                <td class="py-2.5 pr-3 text-xs text-muted-foreground whitespace-nowrap">
                  {{ formatDateTime(item.created_at) }}
                </td>
                <td class="py-2.5 px-3 text-right text-muted-foreground">
                  {{ item.previous_price !== null ? formatUsdPrice(item.previous_price) : 'Inicial' }}
                </td>
                <td class="py-2.5 px-3 text-right font-semibold text-foreground">
                  {{ formatUsdPrice(item.new_price) }}
                </td>
                <td class="py-2.5 px-3 text-center" data-test="history-modality-cell">
                  <span
                    class="inline-flex items-center justify-center whitespace-nowrap rounded-full border border-border bg-secondary px-2.5 py-0.5 text-xs font-medium text-secondary-foreground"
                  >
                    {{ formatChangeType(item.change_type, item.percentage) }}
                  </span>
                </td>
                <td class="py-2.5 px-3 text-xs text-muted-foreground">
                  {{ item.reason || '—' }}
                </td>
                <td class="py-2.5 pl-3 text-xs text-foreground">
                  {{ item.changed_by_name || 'Administrador' }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="flex justify-end pt-4 border-t border-border mt-4">
          <Button variant="outline" class="rounded-xl cursor-pointer" @click="emit('close')">
            Cerrar
          </Button>
        </div>
      </div>
    </div>
  </div>
</template>
