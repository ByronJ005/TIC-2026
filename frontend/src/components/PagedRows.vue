<script setup lang="ts" generic="T">
import { computed, ref, watch } from 'vue'
import TablePagination from './TablePagination.vue'

const props = defineProps<{ items: T[] }>()
const page = ref(1)
const size = ref(10)
const rows = computed(() => props.items.slice((page.value - 1) * size.value, page.value * size.value))
watch(() => props.items, () => { page.value = 1 })
watch(() => props.items.length, total => {
  page.value = Math.min(page.value, Math.max(1, Math.ceil(total / size.value)))
})
function change(next: number, count: number) {
  page.value = next
  size.value = count
}
</script>

<template>
  <slot :rows="rows" />
  <TablePagination :page="page" :size="size" :total="items.length" @change="change" />
</template>
