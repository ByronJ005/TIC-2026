import { onBeforeUnmount, ref, watch, type Ref } from 'vue'
import type { PublicSeatStatus } from '@/services/catalogo.service'
import { getSeatMapStreamUrl } from '@/services/reservas.service'

export interface LiveSeatUpdate {
  seat_number: number
  status: PublicSeatStatus
}

interface SeatUpdateEventPayload {
  trip_id: number
  seats: LiveSeatUpdate[]
}

/**
 * Subscribes to the backend SSE stream for real-time seat updates on the active trip.
 * Automatically cleans up on unmount or when tripId changes, and degrades gracefully
 * in environments where EventSource is unavailable (e.g., jsdom tests).
 */
export function useSeatMapStream(
  tripId: Ref<number | null>,
  onSeatUpdates: (updates: LiveSeatUpdate[]) => void,
  onReconnect?: () => void,
) {
  const isConnected = ref(false)
  let source: EventSource | null = null
  let hadPreviousConnection = false

  function closeStream() {
    if (source) {
      source.close()
      source = null
    }
    isConnected.value = false
  }

  function openStream(id: number) {
    closeStream()
    if (typeof EventSource === 'undefined') {
      return
    }

    const url = getSeatMapStreamUrl(id)
    const es = new EventSource(url)
    source = es

    es.addEventListener('connected', () => {
      if (hadPreviousConnection && onReconnect) {
        onReconnect()
      }
      hadPreviousConnection = true
      isConnected.value = true
    })

    es.addEventListener('seat_update', (event: MessageEvent) => {
      try {
        const parsed = JSON.parse(event.data) as SeatUpdateEventPayload
        if (parsed.trip_id === id && Array.isArray(parsed.seats)) {
          onSeatUpdates(parsed.seats)
        }
      } catch {
        // Ignore malformed SSE payload
      }
    })

    es.onerror = () => {
      isConnected.value = false
    }
  }

  watch(
    tripId,
    (newId) => {
      hadPreviousConnection = false
      if (newId !== null) {
        openStream(newId)
      } else {
        closeStream()
      }
    },
    { immediate: true },
  )

  onBeforeUnmount(() => {
    closeStream()
  })

  return {
    isConnected,
    closeStream,
  }
}
