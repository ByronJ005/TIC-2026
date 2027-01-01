import asyncio
import pytest

from src.core.rate_limiter import SlidingWindowRateLimiter
from src.core.seat_events import SeatEventBroker


def test_sliding_window_rate_limiter_enforces_limit_and_recovers():
    now = [100.0]
    limiter = SlidingWindowRateLimiter(
        max_attempts=3,
        window_seconds=60,
        clock=lambda: now[0],
    )

    assert limiter.check_and_record("user:1") == (True, 0)
    assert limiter.check_and_record("user:1") == (True, 0)
    assert limiter.check_and_record("user:1") == (True, 0)

    allowed, retry_after = limiter.check_and_record("user:1")
    assert allowed is False
    assert retry_after >= 1

    # Different user is unaffected
    assert limiter.check_and_record("user:2") == (True, 0)

    # After window elapses, user:1 is allowed again
    now[0] += 61.0
    assert limiter.check_and_record("user:1") == (True, 0)


@pytest.mark.asyncio
async def test_seat_event_broker_publishes_and_cleans_up_subscribers():
    broker = SeatEventBroker()
    entry = broker.subscribe(trip_id=42)
    _, queue = entry
    assert broker.subscriber_count(42) == 1

    notified = broker.publish_seat_update(
        42,
        [{"seat_number": 5, "status": "RESERVADO"}],
    )
    assert notified == 1

    received = await asyncio.wait_for(queue.get(), timeout=1.0)
    assert received["trip_id"] == 42
    assert received["seats"] == [{"seat_number": 5, "status": "RESERVADO"}]

    broker.unsubscribe(42, entry)
    assert broker.subscriber_count(42) == 0
    assert broker.publish_seat_update(42, [{"seat_number": 5, "status": "DISPONIBLE"}]) == 0
