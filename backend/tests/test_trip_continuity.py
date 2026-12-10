from datetime import date, time

from src.core.datetime_utils import combine_local
from src.core.trips import ContinuityMode, TripStatus
from src.services.trip_continuity import ContinuityHistoryEntry, evaluate_bus_continuity


def test_continuity_modes_previous_next_and_unknown_after_interruption():
    now = combine_local(date(2026, 12, 10), time(6, 0))

    # No prior history -> compatible, no warnings
    ev_empty = evaluate_bus_continuity(
        candidate_origin_id=1,
        candidate_destination_id=2,
        candidate_departure_at=combine_local(date(2026, 12, 10), time(8, 0)),
        candidate_arrival_at=combine_local(date(2026, 12, 10), time(12, 0)),
        bus_trips=[],
        now=now,
    )
    assert ev_empty.is_compatible is True
    assert ev_empty.warnings == []

    # Previous ended in Quito (id=2), candidate departs from Loja (id=1) -> warning in ADVERTENCIA, blocked in ESTRICTO
    prev_quito = ContinuityHistoryEntry(
        trip_id=10,
        origin_id=1,
        destination_id=2,
        departure_at=combine_local(date(2026, 12, 9), time(20, 0)),
        estimated_arrival_at=combine_local(date(2026, 12, 10), time(4, 0)),
        effective_status=TripStatus.FINALIZADO.value,
        origin_name="Loja",
        destination_name="Quito",
    )
    ev_warn = evaluate_bus_continuity(
        candidate_origin_id=1,
        candidate_destination_id=2,
        candidate_departure_at=combine_local(date(2026, 12, 10), time(8, 0)),
        candidate_arrival_at=combine_local(date(2026, 12, 10), time(12, 0)),
        bus_trips=[prev_quito],
        now=now,
        continuity_mode=ContinuityMode.ADVERTENCIA.value,
        candidate_origin_name="Loja",
        candidate_destination_name="Quito",
    )
    assert ev_warn.is_compatible is False
    assert ev_warn.blocked is False
    assert len(ev_warn.warnings) == 1
    assert (
        ev_warn.warnings[0]
        == "El último turno registrado para el bus finaliza en Quito (Loja a Quito 09-12-2026 20:00), pero el turno que intenta asignarle inicia en Loja."
    )

    ev_strict = evaluate_bus_continuity(
        candidate_origin_id=1,
        candidate_destination_id=2,
        candidate_departure_at=combine_local(date(2026, 12, 10), time(8, 0)),
        candidate_arrival_at=combine_local(date(2026, 12, 10), time(12, 0)),
        bus_trips=[prev_quito],
        now=now,
        continuity_mode=ContinuityMode.ESTRICTO.value,
    )
    assert ev_strict.blocked is True

    # Unknown location after manual interruption -> location_unknown=True, is_compatible=False
    prev_interrupted = ContinuityHistoryEntry(
        trip_id=11,
        origin_id=1,
        destination_id=2,
        departure_at=combine_local(date(2026, 12, 10), time(5, 0)),
        estimated_arrival_at=combine_local(date(2026, 12, 10), time(9, 0)),
        effective_status=TripStatus.INTERRUMPIDO.value,
        origin_name="Loja",
        destination_name="Quito",
    )
    ev_unknown = evaluate_bus_continuity(
        candidate_origin_id=2,
        candidate_destination_id=1,
        candidate_departure_at=combine_local(date(2026, 12, 10), time(10, 0)),
        candidate_arrival_at=combine_local(date(2026, 12, 10), time(14, 0)),
        bus_trips=[prev_interrupted],
        now=now,
    )
    assert ev_unknown.location_unknown is True
    assert ev_unknown.is_compatible is False
    assert (
        ev_unknown.warnings[0]
        == "El turno previo del bus (Loja a Quito 10-12-2026 05:00) sufrió una interrupción, asegúrese de que el bus se encuentre disponible antes de asignar el nuevo turno."
    )

    # Next trip mismatch: bus has Cuenca (id=3) -> Loja (id=1) at 14:00, candidate goes Loja (1) -> Quito (2) 08:00-12:00
    next_cuenca = ContinuityHistoryEntry(
        trip_id=12,
        origin_id=3,
        destination_id=1,
        departure_at=combine_local(date(2026, 12, 10), time(14, 0)),
        estimated_arrival_at=combine_local(date(2026, 12, 10), time(18, 0)),
        effective_status=TripStatus.PROGRAMADO.value,
        origin_name="Cuenca",
        destination_name="Loja",
    )
    ev_next = evaluate_bus_continuity(
        candidate_origin_id=1,
        candidate_destination_id=2,
        candidate_departure_at=combine_local(date(2026, 12, 10), time(8, 0)),
        candidate_arrival_at=combine_local(date(2026, 12, 10), time(12, 0)),
        bus_trips=[next_cuenca],
        now=now,
        candidate_origin_name="Loja",
        candidate_destination_name="Quito",
    )
    assert ev_next.is_compatible is False
    assert (
        ev_next.warnings[0]
        == "El destino del turno a asignar: Quito, no coincide con el origen del siguiente turno ya asignado al bus (Cuenca a Loja 10-12-2026 14:00)."
    )
