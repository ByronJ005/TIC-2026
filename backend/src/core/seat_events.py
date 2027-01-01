import asyncio
import json
from typing import Any, AsyncIterator, Dict, List, Set


class SeatEventBroker:
    """
    In-memory pub/sub broker for real-time SSE seat updates scoped by trip_id.
    Thread-safe across sync FastAPI endpoints and async SSE consumers via
    call_soon_threadsafe on each subscriber's event loop.
    """

    def __init__(self) -> None:
        self._subscribers: Dict[int, Set[tuple[asyncio.AbstractEventLoop, asyncio.Queue[Dict[str, Any]]]]] = {}

    def subscribe(
        self,
        trip_id: int,
    ) -> tuple[asyncio.AbstractEventLoop, asyncio.Queue[Dict[str, Any]]]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[Dict[str, Any]] = asyncio.Queue(maxsize=64)
        self._subscribers.setdefault(trip_id, set()).add((loop, queue))
        return loop, queue

    def unsubscribe(
        self,
        trip_id: int,
        entry: tuple[asyncio.AbstractEventLoop, asyncio.Queue[Dict[str, Any]]],
    ) -> None:
        subscribers = self._subscribers.get(trip_id)
        if not subscribers:
            return
        subscribers.discard(entry)
        if not subscribers:
            self._subscribers.pop(trip_id, None)

    def publish_seat_update(
        self,
        trip_id: int,
        updated_seats: List[Dict[str, Any]],
        *,
        event_type: str = "seats_updated",
    ) -> int:
        """
        Broadcasts a seat state update to all active subscribers of `trip_id`.
        Returns the number of subscribers notified.
        """
        subscribers = list(self._subscribers.get(trip_id, set()))
        if not subscribers:
            return 0

        payload: Dict[str, Any] = {
            "event": event_type,
            "trip_id": trip_id,
            "seats": updated_seats,
        }
        notified = 0
        for loop, queue in subscribers:
            if loop.is_closed():
                continue

            def _enqueue(q: asyncio.Queue[Dict[str, Any]] = queue, data: Dict[str, Any] = payload) -> None:
                try:
                    q.put_nowait(data)
                except asyncio.QueueFull:
                    # Drop oldest unread event to keep real-time view fresh
                    try:
                        q.get_nowait()
                        q.put_nowait(data)
                    except (asyncio.QueueEmpty, asyncio.QueueFull):
                        pass

            try:
                loop.call_soon_threadsafe(_enqueue)
                notified += 1
            except RuntimeError:
                continue
        return notified

    async def stream_trip_events(
        self,
        trip_id: int,
        *,
        keepalive_seconds: float = 20.0,
    ) -> AsyncIterator[str]:
        entry = self.subscribe(trip_id)
        _, queue = entry
        try:
            # Initial connection handshake
            yield f"event: connected\ndata: {json.dumps({'trip_id': trip_id})}\n\n"
            while True:
                try:
                    event_data = await asyncio.wait_for(
                        queue.get(),
                        timeout=keepalive_seconds,
                    )
                    yield f"event: seat_update\ndata: {json.dumps(event_data)}\n\n"
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            self.unsubscribe(trip_id, entry)

    def subscriber_count(self, trip_id: int) -> int:
        return len(self._subscribers.get(trip_id, set()))

    def clear(self) -> None:
        self._subscribers.clear()


seat_event_broker = SeatEventBroker()
