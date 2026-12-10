<script setup lang="ts">
import {
  DialogContent,
  DialogDescription,
  DialogOverlay,
  DialogPortal,
  DialogRoot,
  DialogTitle,
} from 'reka-ui'
import { Button } from '@/components/ui/button'

defineProps<{
  title: string
  description?: string
  busy?: boolean
  error?: string | null
  wide?: boolean
}>()
defineEmits<{ close: [] }>()
</script>

<template>
  <DialogRoot :open="true" @update:open="!$event && !busy && $emit('close')">
    <DialogPortal>
      <DialogOverlay
        class="fixed inset-0 z-50 bg-foreground/40 backdrop-blur-xs dark:bg-background/80"
      />
      <DialogContent
        class="fixed left-1/2 top-1/2 z-50 max-h-[90dvh] w-[calc(100%-2rem)] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-2xl border border-border bg-card p-5 text-card-foreground shadow-xl sm:p-6"
        :class="wide ? 'max-w-3xl' : 'max-w-lg'"
        @escape-key-down="busy && $event.preventDefault()"
        @pointer-down-outside="$event.preventDefault()"
      >
        <header class="mb-5 space-y-1">
          <DialogTitle class="text-lg font-semibold">{{ title }}</DialogTitle>
          <DialogDescription :class="description ? 'text-sm text-muted-foreground' : 'sr-only'">
            {{ description || title }}
          </DialogDescription>
        </header>
        <p
          v-if="error"
          role="alert"
          class="mb-4 rounded-lg bg-destructive/10 p-3 text-sm text-destructive"
        >
          {{ error }}
        </p>
        <slot />
        <footer class="mt-5 flex flex-wrap justify-end gap-2 border-t border-border pt-4">
          <Button type="button" variant="outline" :disabled="busy" @click="$emit('close')"
            >Cerrar</Button
          >
          <slot name="actions" />
        </footer>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>
</template>
