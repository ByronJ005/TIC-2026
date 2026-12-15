<script setup lang="ts">
import { computed } from 'vue'
import { ChevronLeft, ChevronRight } from '@lucide/vue'
import { Button } from '@/components/ui/button'

const props = defineProps<{ total: number; page: number; size: number; loading?: boolean }>()
const emit = defineEmits<{ change: [page: number, size: number] }>()
const pages = computed(() => Math.max(1, Math.ceil(props.total / props.size)))
const start = computed(() => props.total ? (props.page - 1) * props.size + 1 : 0)
const end = computed(() => Math.min(props.page * props.size, props.total))

function resize(event: Event) {
  emit('change', 1, Number((event.target as HTMLSelectElement).value))
}
</script>

<template>
  <nav aria-label="Paginación" class="flex flex-wrap items-center justify-between gap-3 border-t border-border bg-muted/20 px-4 py-3 text-xs text-muted-foreground">
    <span aria-live="polite" class="tabular-nums">Mostrando {{ start }}–{{ end }} de {{ total }}</span>
    <label class="flex items-center gap-2">
      Filas por página
      <select class="h-8 rounded-md border border-border bg-background px-2 text-foreground focus-visible:ring-2 focus-visible:ring-ring"
        :value="size" :disabled="loading" @change="resize">
        <option v-for="count in [10, 25, 50]" :key="count" :value="count">{{ count }}</option>
      </select>
    </label>
    <div class="flex items-center gap-2">
      <Button type="button" variant="outline" size="icon" class="size-8 text-foreground"
        aria-label="Anterior" :disabled="loading || page <= 1" @click="emit('change', page - 1, size)">
        <ChevronLeft class="size-4" />
      </Button>
      <span class="tabular-nums">Página {{ page }} de {{ pages }}</span>
      <Button type="button" variant="outline" size="icon" class="size-8 text-foreground"
        aria-label="Siguiente" :disabled="loading || page >= pages" @click="emit('change', page + 1, size)">
        <ChevronRight class="size-4" />
      </Button>
    </div>
  </nav>
</template>
