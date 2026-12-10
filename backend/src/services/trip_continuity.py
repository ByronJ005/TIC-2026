from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, List, Optional, Sequence

from src.core.datetime_utils import as_utc, to_ecuador, utc_now
from src.core.trips import (
    ContinuityMode,
    MARGEN_MINUTOS,
    MODO_CONTINUIDAD,
    TripStatus,
    compute_effective_status,
)


def intervals_overlap(
    start_a: datetime,
    end_a: datetime,
    start_b: datetime,
    end_b: datetime,
    margin_minutes: int = MARGEN_MINUTOS,
) -> bool:
    """
    Evaluates half-open intervals [start, end + margin). Exact border is valid (non-overlapping).
    """
    sa = as_utc(start_a)
    ea = as_utc(end_a)
    sb = as_utc(start_b)
    eb = as_utc(end_b)
    assert sa is not None and ea is not None and sb is not None and eb is not None
    margin = timedelta(minutes=margin_minutes)
    return sa < (eb + margin) and sb < (ea + margin)


@dataclass(frozen=True)
class ContinuityHistoryEntry:
    trip_id: Optional[int]
    origin_id: int
    destination_id: int
    departure_at: datetime
    estimated_arrival_at: datetime
    effective_status: str
    origin_name: Optional[str] = None
    destination_name: Optional[str] = None


@dataclass(frozen=True)
class ContinuityEvaluation:
    logical_location_id: Optional[int]
    location_unknown: bool
    is_compatible: bool
    blocked: bool
    warnings: List[str]


def to_continuity_entry(trip: Any, now: Optional[datetime] = None) -> ContinuityHistoryEntry:
    ref_now = as_utc(now) if now is not None else utc_now()
    eff = compute_effective_status(trip, ref_now)
    origin_id = (
        trip.origin_id
        if hasattr(trip, "origin_id") and trip.origin_id is not None
        else trip.route.origin_id
    )
    dest_id = (
        trip.destination_id
        if hasattr(trip, "destination_id") and trip.destination_id is not None
        else trip.route.destination_id
    )
    route_obj = getattr(trip, "route", None)
    origin_name = (
        getattr(getattr(route_obj, "origin", None), "name", None)
        if route_obj is not None
        else getattr(trip, "origin_name", None)
    )
    dest_name = (
        getattr(getattr(route_obj, "destination", None), "name", None)
        if route_obj is not None
        else getattr(trip, "destination_name", None)
    )
    return ContinuityHistoryEntry(
        trip_id=getattr(trip, "id", None),
        origin_id=int(origin_id),
        destination_id=int(dest_id),
        departure_at=as_utc(trip.departure_at),  # type: ignore[arg-type]
        estimated_arrival_at=as_utc(trip.estimated_arrival_at),  # type: ignore[arg-type]
        effective_status=eff,
        origin_name=origin_name,
        destination_name=dest_name,
    )


def _format_trip_reference(entry: ContinuityHistoryEntry) -> str:
    orig = entry.origin_name or f"localidad #{entry.origin_id}"
    dest = entry.destination_name or f"localidad #{entry.destination_id}"
    ec_dt = to_ecuador(entry.departure_at)
    dt_str = ec_dt.strftime("%d-%m-%Y %H:%M") if ec_dt else entry.departure_at.isoformat()
    return f"{orig} a {dest} {dt_str}"


def evaluate_bus_continuity(
    *,
    candidate_origin_id: int,
    candidate_destination_id: int,
    candidate_departure_at: datetime,
    candidate_arrival_at: datetime,
    bus_trips: Sequence[Any],
    now: Optional[datetime] = None,
    continuity_mode: str = MODO_CONTINUIDAD,
    candidate_origin_name: Optional[str] = None,
    candidate_destination_name: Optional[str] = None,
) -> ContinuityEvaluation:
    """
    Evaluates logical location continuity of a bus by locality_id (RN-20.3):
    - Logical location is destination_id of the last prior trip in PROGRAMADO, EN_CURSO or FINALIZADO.
    - If the last prior trip was INTERRUMPIDO, logical location is DESCONOCIDA.
    - Also verifies candidate_destination_id matches origin_id of the next assigned trip (PROGRAMADO/EN_CURSO).
    - Random assignment always checks `is_compatible` (never assigns incompatible or DESCONOCIDA buses).
    """
    ref_now = as_utc(now) if now is not None else utc_now()
    cand_dep = as_utc(candidate_departure_at)
    cand_arr = as_utc(candidate_arrival_at)
    assert cand_dep is not None and cand_arr is not None

    entries: List[ContinuityHistoryEntry] = [
        e
        if isinstance(e, ContinuityHistoryEntry)
        else to_continuity_entry(e, ref_now)
        for e in bus_trips
    ]
    valid_history_states = {
        TripStatus.PROGRAMADO.value,
        TripStatus.EN_CURSO.value,
        TripStatus.FINALIZADO.value,
        TripStatus.INTERRUMPIDO.value,
    }
    entries = [e for e in entries if e.effective_status in valid_history_states]
    entries.sort(key=lambda e: (e.departure_at, e.trip_id or 0))

    prior_entries = [e for e in entries if e.departure_at < cand_dep]
    next_entries = [
        e
        for e in entries
        if e.departure_at >= cand_arr
        and e.effective_status
        in (TripStatus.PROGRAMADO.value, TripStatus.EN_CURSO.value)
    ]

    raw_mismatches: List[str] = []
    logical_location_id: Optional[int] = candidate_origin_id
    location_unknown = False

    if prior_entries:
        last_prev = prior_entries[-1]
        if last_prev.effective_status == TripStatus.INTERRUMPIDO.value:
            location_unknown = True
            logical_location_id = None
            raw_mismatches.append(
                f"El turno previo del bus ({_format_trip_reference(last_prev)}) sufrió una interrupción, "
                "asegúrese de que el bus se encuentre disponible antes de asignar el nuevo turno."
            )
        else:
            logical_location_id = last_prev.destination_id
            if logical_location_id != candidate_origin_id:
                prev_dest_label = (
                    last_prev.destination_name
                    or f"localidad #{last_prev.destination_id}"
                )
                cand_origin_label = (
                    candidate_origin_name or f"localidad #{candidate_origin_id}"
                )
                raw_mismatches.append(
                    f"El último turno registrado para el bus finaliza en {prev_dest_label} "
                    f"({_format_trip_reference(last_prev)}), pero el turno que intenta asignarle "
                    f"inicia en {cand_origin_label}."
                )

    if next_entries:
        first_next = next_entries[0]
        if first_next.origin_id != candidate_destination_id:
            cand_dest_label = (
                candidate_destination_name or f"localidad #{candidate_destination_id}"
            )
            raw_mismatches.append(
                f"El destino del turno a asignar: {cand_dest_label}, no coincide con el origen "
                f"del siguiente turno ya asignado al bus ({_format_trip_reference(first_next)})."
            )

    is_compatible = len(raw_mismatches) == 0

    if continuity_mode == ContinuityMode.DESACTIVADO.value:
        return ContinuityEvaluation(
            logical_location_id=logical_location_id,
            location_unknown=location_unknown,
            is_compatible=is_compatible,
            blocked=False,
            warnings=[],
        )

    if continuity_mode == ContinuityMode.ESTRICTO.value:
        return ContinuityEvaluation(
            logical_location_id=logical_location_id,
            location_unknown=location_unknown,
            is_compatible=is_compatible,
            blocked=not is_compatible,
            warnings=raw_mismatches,
        )

    # Default: ADVERTENCIA
    return ContinuityEvaluation(
        logical_location_id=logical_location_id,
        location_unknown=location_unknown,
        is_compatible=is_compatible,
        blocked=False,
        warnings=raw_mismatches,
    )
