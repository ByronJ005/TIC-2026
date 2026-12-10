from datetime import date, time
from types import SimpleNamespace
import pytest

from src.core.datetime_utils import combine_local
from src.core.trips import (
    CIERRE_PAGO_MINUTOS,
    CIERRE_VENTA_ONLINE_MINUTOS,
    EXPIRACION_PENDIENTES_INTERVALO_MINUTOS,
    GENERACION_DIAS_DEFAULT,
    GENERACION_DIAS_MAX,
    GENERACION_DIAS_MIN,
    GENERACION_MAX_TURNOS_POR_LOTE,
    INTERVALO_MAX,
    INTERVALO_MIN,
    INTERVALO_PASO,
    MARGEN_MINUTOS,
    MINIMO_ASIENTOS_OPERATIVOS,
    MODO_CONTINUIDAD,
    TTL_MINIMO_RESERVA_MINUTOS,
    ContinuityMode,
    TripStatus,
    compute_effective_status,
    compute_sales_windows,
    ensure_valid_trip_transition,
    is_valid_trip_transition,
    validate_closure_constants,
)


def test_module_constants_and_closure_invariant():
    assert (GENERACION_DIAS_MIN, GENERACION_DIAS_MAX, GENERACION_DIAS_DEFAULT) == (1, 30, 15)
    assert GENERACION_MAX_TURNOS_POR_LOTE == 2000
    assert (INTERVALO_MIN, INTERVALO_MAX, INTERVALO_PASO) == (10, 120, 5)
    assert MARGEN_MINUTOS == 0
    assert MODO_CONTINUIDAD == ContinuityMode.ADVERTENCIA.value
    assert (CIERRE_VENTA_ONLINE_MINUTOS, CIERRE_PAGO_MINUTOS, TTL_MINIMO_RESERVA_MINUTOS) == (
        30,
        10,
        5,
    )
    assert EXPIRACION_PENDIENTES_INTERVALO_MINUTOS == 5
    assert MINIMO_ASIENTOS_OPERATIVOS == 10
    validate_closure_constants()

    with pytest.raises(ValueError):
        validate_closure_constants(online_minutes=5, payment_minutes=10)
    with pytest.raises(ValueError):
        validate_closure_constants(online_minutes=10, payment_minutes=-1)


def test_allowed_and_rejected_state_transitions():
    assert is_valid_trip_transition(TripStatus.PENDIENTE_BUS.value, TripStatus.PROGRAMADO.value)
    assert is_valid_trip_transition(TripStatus.PENDIENTE_BUS.value, TripStatus.CANCELADO.value)
    assert is_valid_trip_transition(TripStatus.PROGRAMADO.value, TripStatus.PENDIENTE_BUS.value)
    assert is_valid_trip_transition(TripStatus.PROGRAMADO.value, TripStatus.EN_CURSO.value)
    assert is_valid_trip_transition(
        TripStatus.PROGRAMADO.value, TripStatus.PENDIENTE_REPROGRAMACION.value
    )
    assert is_valid_trip_transition(TripStatus.PROGRAMADO.value, TripStatus.CANCELADO.value)
    assert is_valid_trip_transition(
        TripStatus.PENDIENTE_REPROGRAMACION.value, TripStatus.PROGRAMADO.value
    )
    assert is_valid_trip_transition(
        TripStatus.PENDIENTE_REPROGRAMACION.value, TripStatus.CANCELADO.value
    )
    assert is_valid_trip_transition(TripStatus.EN_CURSO.value, TripStatus.FINALIZADO.value)
    assert is_valid_trip_transition(TripStatus.EN_CURSO.value, TripStatus.INTERRUMPIDO.value)

    # Final states are immutable
    for final_state in (
        TripStatus.FINALIZADO.value,
        TripStatus.INTERRUMPIDO.value,
        TripStatus.CANCELADO.value,
    ):
        for target in TripStatus:
            assert not is_valid_trip_transition(final_state, target.value)
            with pytest.raises(ValueError):
                ensure_valid_trip_transition(final_state, target.value)

    # Disallowed direct transitions
    assert not is_valid_trip_transition(TripStatus.EN_CURSO.value, TripStatus.CANCELADO.value)
    assert not is_valid_trip_transition(TripStatus.PENDIENTE_BUS.value, TripStatus.EN_CURSO.value)


def test_effective_status_by_clock_and_protected_states():
    dep = combine_local(date(2026, 12, 10), time(8, 0))
    arr = combine_local(date(2026, 12, 10), time(10, 0))

    trip = SimpleNamespace(
        status=TripStatus.PROGRAMADO.value,
        departure_at=dep,
        estimated_arrival_at=arr,
    )

    assert (
        compute_effective_status(trip, combine_local(date(2026, 12, 10), time(7, 59)))
        == TripStatus.PROGRAMADO.value
    )
    assert (
        compute_effective_status(trip, combine_local(date(2026, 12, 10), time(8, 0)))
        == TripStatus.EN_CURSO.value
    )
    assert (
        compute_effective_status(trip, combine_local(date(2026, 12, 10), time(8, 30)))
        == TripStatus.EN_CURSO.value
    )
    assert (
        compute_effective_status(trip, combine_local(date(2026, 12, 10), time(10, 0)))
        == TripStatus.FINALIZADO.value
    )

    # Clock never overwrites INTERRUMPIDO or CANCELADO
    interrupted = SimpleNamespace(
        status=TripStatus.INTERRUMPIDO.value, departure_at=dep, estimated_arrival_at=arr
    )
    cancelled = SimpleNamespace(
        status=TripStatus.CANCELADO.value, departure_at=dep, estimated_arrival_at=arr
    )
    after_arrival = combine_local(date(2026, 12, 10), time(12, 0))
    assert compute_effective_status(interrupted, after_arrival) == TripStatus.INTERRUMPIDO.value
    assert compute_effective_status(cancelled, after_arrival) == TripStatus.CANCELADO.value

    # Pending trips evaluate as pending before departure and virtual CANCELADO once departure passes
    for pending_state in (
        TripStatus.PENDIENTE_BUS.value,
        TripStatus.PENDIENTE_REPROGRAMACION.value,
    ):
        pending_trip = SimpleNamespace(
            status=pending_state, departure_at=dep, estimated_arrival_at=arr
        )
        assert (
            compute_effective_status(
                pending_trip, combine_local(date(2026, 12, 10), time(7, 55))
            )
            == pending_state
        )
        assert (
            compute_effective_status(
                pending_trip, combine_local(date(2026, 12, 10), time(8, 0))
            )
            == TripStatus.CANCELADO.value
        )


def test_sales_windows_derived_calculations():
    dep = combine_local(date(2026, 12, 10), time(14, 0))

    # At 13:20: online open, counter open, unpaid reserve open
    w_open = compute_sales_windows(
        effective_status=TripStatus.PROGRAMADO.value,
        has_bus=True,
        departure_at=dep,
        available_seats=5,
        now=combine_local(date(2026, 12, 10), time(13, 20)),
    )
    assert w_open.can_sell_online is True
    assert w_open.can_sell_at_counter is True
    assert w_open.can_reserve_unpaid_at_counter is True
    assert w_open.direct_sale_only_at_counter is False

    # At 13:35 (< 30 min to departure): online closed, counter open, payment closes at 13:50
    w_1335 = compute_sales_windows(
        effective_status=TripStatus.PROGRAMADO.value,
        has_bus=True,
        departure_at=dep,
        available_seats=5,
        now=combine_local(date(2026, 12, 10), time(13, 35)),
    )
    assert w_1335.can_sell_online is False
    assert w_1335.can_sell_at_counter is True
    assert w_1335.payment_closes_at == combine_local(date(2026, 12, 10), time(13, 50))
    assert w_1335.can_reserve_unpaid_at_counter is True

    # At 13:46 (< 5 min before 13:50 payment close): direct sale only at counter
    w_1346 = compute_sales_windows(
        effective_status=TripStatus.PROGRAMADO.value,
        has_bus=True,
        departure_at=dep,
        available_seats=5,
        now=combine_local(date(2026, 12, 10), time(13, 46)),
    )
    assert w_1346.can_sell_online is False
    assert w_1346.can_sell_at_counter is True
    assert w_1346.can_reserve_unpaid_at_counter is False
    assert w_1346.direct_sale_only_at_counter is True

    # Exhausted seats closes both channels even when early
    w_sold_out = compute_sales_windows(
        effective_status=TripStatus.PROGRAMADO.value,
        has_bus=True,
        departure_at=dep,
        available_seats=0,
        now=combine_local(date(2026, 12, 10), time(10, 0)),
    )
    assert w_sold_out.can_sell_online is False
    assert w_sold_out.can_sell_at_counter is False
