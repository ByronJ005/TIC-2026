<script setup lang="ts">
import PagedRows from '@/components/PagedRows.vue'
import { CheckCircle2, Pencil, Power, ShieldCheck, XCircle } from '@lucide/vue'
import { Button } from '@/components/ui/button'
import type { CooperativaFare } from '@/services/tarifas.service'

defineProps<{
  fares: CooperativaFare[]
}>()

const emit = defineEmits<{
  (e: 'edit', fare: CooperativaFare): void
  (e: 'toggle-status', fare: CooperativaFare): void
}>()
</script>

<template>
  <div class="rounded-2xl border border-border bg-card overflow-hidden shadow-xs">
    <div
      v-if="fares.length === 0"
      class="p-8 text-center text-sm text-muted-foreground"
      data-test="empty-coop-fares"
    >
      Su cooperativa aún no tiene tarifas específicas registradas.
    </div>

    <PagedRows v-else :items="fares" v-slot="{ rows }">
      <div class="overflow-x-auto">
        <table class="w-full text-sm text-left" data-test="coop-fares-table">
          <thead>
            <tr class="border-b border-border bg-muted/30 text-xs uppercase tracking-wider text-muted-foreground">
              <th class="px-4 py-3 font-semibold">Nombre</th>
              <th class="px-4 py-3 font-semibold">Tipo</th>
              <th class="px-4 py-3 font-semibold text-right">Modificador</th>
              <th class="px-4 py-3 font-semibold">Verificación</th>
              <th class="px-4 py-3 font-semibold">Condiciones</th>
              <th class="px-4 py-3 font-semibold">Estado</th>
              <th class="px-4 py-3 font-semibold text-right">Acciones</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr
              v-for="fare in rows"
              :key="fare.id"
              class="hover:bg-muted/20 transition-colors"
              :data-test="`coop-fare-row-${fare.id}`"
            >
              <td class="px-4 py-3 font-semibold text-foreground">{{ fare.name }}</td>

              <td class="px-4 py-3 text-muted-foreground">
                {{ fare.adjustment_type === 'DESCUENTO' ? 'Descuento' : 'Recargo' }}
              </td>

              <td class="px-4 py-3 text-right">
                <span
                  class="inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-bold border"
                  :class="
                    fare.adjustment_type === 'DESCUENTO'
                      ? 'bg-primary/10 text-primary border-primary/20'
                      : 'bg-secondary text-secondary-foreground border-border'
                  "
                  data-test="fare-formatted-percentage"
                >
                  {{ fare.formatted_percentage }}
                </span>
              </td>

              <td class="px-4 py-3">
                <span
                  v-if="fare.requires_verification"
                  class="inline-flex items-center gap-1 rounded-full border border-primary/20 bg-primary/10 px-2.5 py-0.5 text-xs font-medium text-primary"
                  data-test="badge-requires-verification"
                >
                  <ShieldCheck class="w-3 h-3" />
                  Requiere verificación
                </span>
                <span v-else class="text-xs text-muted-foreground">No requerida</span>
              </td>

              <td class="px-4 py-3 text-xs text-muted-foreground max-w-xs truncate">
                {{ fare.conditions || '—' }}
              </td>

              <td class="px-4 py-3">
                <span
                  class="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold border"
                  :class="
                    fare.is_active
                      ? 'bg-primary/10 text-primary border-primary/20'
                      : 'bg-muted text-muted-foreground border-border'
                  "
                >
                  <CheckCircle2 v-if="fare.is_active" class="w-3 h-3" />
                  <XCircle v-else class="w-3 h-3" />
                  {{ fare.is_active ? 'Activa' : 'Inactiva' }}
                </span>
              </td>

              <td class="px-4 py-3 text-right">
                <div class="inline-flex items-center justify-end gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    class="rounded-xl gap-1.5 cursor-pointer"
                    :data-test="`btn-edit-fare-${fare.id}`"
                    @click="emit('edit', fare)"
                  >
                    <Pencil class="w-3.5 h-3.5" />
                    <span>Editar</span>
                  </Button>

                  <Button
                    variant="ghost"
                    size="sm"
                    class="rounded-xl gap-1.5 cursor-pointer"
                    :data-test="`btn-toggle-fare-${fare.id}`"
                    @click="emit('toggle-status', fare)"
                  >
                    <Power class="w-3.5 h-3.5" />
                    <span>{{ fare.is_active ? 'Desactivar' : 'Activar' }}</span>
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
