from datetime import date, time, timedelta
from decimal import Decimal
from fastapi import HTTPException
import pytest

from src.core.buses import BUS_STATUS_EN_REPOSO, BUS_STATUS_EN_SERVICIO, BUS_STATUS_INACTIVO
from src.core.datetime_utils import as_utc, combine_local, compute_estimated_arrival
from src.core.security import hash_password
from src.core.trips import AffectedCause, ServiceCategory, TripStatus, TripType
from src.models import Cooperativa, Locality, Route, Trip, User, UserRole
from src.models.user import DocumentType
from src.repositories.user_repository import UserRepository
from src.schemas.trip_schemas import (
    AffectedTripBatchResolveRequest,
    AffectedTripResolveRequest,
    RouteSuspensionRequest,
)
from src.services.trip_contingency_service import TripContingencyService
from tests.test_trip_assignment import _create_bus_with_seats


def test_affected_trips_resolution_suspended_end_date_resume_cases_and_batch_shift(db_session):
    coop = Cooperativa(name="Coop Loja", ruc="1104609829001", is_active=True)
    l1 = Locality(name="Loja", is_active=True)
    l2 = Locality(name="Cuenca", is_active=True)
    db_session.add_all([coop, l1, l2])
    db_session.flush()

    admin = User(
        document_type=DocumentType.CEDULA,
        document_number="1104609829",
        first_name="Admin",
        last_name="A",
        email="admin@loja.ec",
        hashed_password=hash_password("Pass1234!"),
        cooperativa_id=coop.id,
        is_active=True,
    )
    admin.roles = [UserRole.ADMIN_COOPERATIVA, UserRole.PASAJERO]
    UserRepository(db_session).create(admin)

    route = Route(
        cooperativa_id=coop.id,
        origin_id=l1.id,
        destination_id=l2.id,
        name="Loja - Cuenca",
        distance_km=Decimal("210.00"),
        estimated_time_minutes=180,
        current_price=Decimal("8.50"),
        is_active=True,
    )
    db_session.add(route)
    db_session.flush()

    b_inact = _create_bus_with_seats(db_session, coop.id, 1, "LAA-1001", 40, BUS_STATUS_INACTIVO)
    b_active = _create_bus_with_seats(db_session, coop.id, 2, "LAA-1002", 40, BUS_STATUS_EN_SERVICIO)
    b_reposo = _create_bus_with_seats(db_session, coop.id, 3, "LAA-1003", 42, BUS_STATUS_EN_REPOSO)

    fixed_now = combine_local(date(2026, 12, 10), time(8, 0))
    svc = TripContingencyService(db_session, now_provider=lambda: fixed_now)

    # 1) Affected by BAJA_BUS
    dep_1 = combine_local(date(2026, 12, 11), time(9, 0))
    t_baja = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        bus_id=b_inact.id,
        original_bus_id=b_inact.id,
        departure_at=dep_1,
        scheduled_at=dep_1,
        estimated_arrival_at=compute_estimated_arrival(dep_1, 180),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PENDIENTE_REPROGRAMACION.value,
        affected_cause=AffectedCause.BAJA_BUS.value,
        service_category=ServiceCategory.NORMAL.value,
    )

    # 2) Two trips that will be affected by SUSPENSION_RUTA (estimated_end = Dec 12)
    dep_s1 = combine_local(date(2026, 12, 11), time(14, 0))
    dep_s2 = combine_local(date(2026, 12, 12), time(14, 0))
    t_susp1 = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        bus_id=b_active.id,
        original_bus_id=b_active.id,
        departure_at=dep_s1,
        scheduled_at=dep_s1,
        estimated_arrival_at=compute_estimated_arrival(dep_s1, 180),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    t_susp2 = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        bus_id=b_active.id,
        original_bus_id=b_active.id,
        departure_at=dep_s2,
        scheduled_at=dep_s2,
        estimated_arrival_at=compute_estimated_arrival(dep_s2, 180),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    db_session.add_all([t_baja, t_susp1, t_susp2])
    db_session.commit()

    # Invalid resume case #1: BAJA_BUS cannot be resumed without changes
    with pytest.raises(HTTPException):
        svc.resolve_affected_trip(
            t_baja.id, AffectedTripResolveRequest(action="REANUDAR"), admin
        )

    # Resolve t_baja by replacing bus with b_reposo (42 >= 40)
    res_baja = svc.resolve_affected_trip(
        t_baja.id,
        AffectedTripResolveRequest(action="REEMPLAZAR_BUS", bus_id=b_reposo.id),
        admin,
    )
    assert res_baja.effective_status == TripStatus.PROGRAMADO.value
    assert res_baja.affected_cause is None

    # Suspend route until Dec 12 -> t_susp1 & t_susp2 become PENDIENTE_REPROGRAMACION (SUSPENSION_RUTA)
    svc.suspend_route(
        route.id,
        RouteSuspensionRequest(
            reason="Obras en la vía",
            estimated_end_date=date(2026, 12, 12),
        ),
        admin,
        is_general_route=False,
    )

    # Invalid resume case #2: suspension is still active!
    with pytest.raises(HTTPException):
        svc.resolve_affected_trip(
            t_susp1.id, AffectedTripResolveRequest(action="REANUDAR"), admin
        )

    # Rescheduling onto Dec 11 (< estimated_end_date) while suspended is rejected;
    # rescheduling onto Dec 12 (>= estimated_end_date) while suspended SUCCEEDS!
    with pytest.raises(HTTPException):
        svc.resolve_affected_trip(
            t_susp1.id,
            AffectedTripResolveRequest(
                action="CAMBIAR_HORARIO",
                departure_at=combine_local(date(2026, 12, 11), time(18, 0)),
                acknowledge_continuity_warning=True,
            ),
            admin,
        )

    res_after_end = svc.resolve_affected_trip(
        t_susp1.id,
        AffectedTripResolveRequest(
            action="CAMBIAR_HORARIO",
            departure_at=combine_local(date(2026, 12, 12), time(18, 0)),
            acknowledge_continuity_warning=True,
        ),
        admin,
    )
    assert res_after_end.effective_status == TripStatus.PROGRAMADO.value

    # Lift suspension -> t_baja & t_susp2 stay PENDIENTE_REPROGRAMACION until resolved
    svc.lift_route_suspension(route.id, admin, is_general_route=False)
    listed = svc.list_affected_trips(admin)
    assert [x.id for x in listed.items] == [t_baja.id, t_susp2.id]

    # Invalid resume case #3: if clock has already passed departure_at, resume is rejected!
    svc_late = TripContingencyService(
        db_session,
        now_provider=lambda: combine_local(date(2026, 12, 13), time(8, 0)),
    )
    with pytest.raises(HTTPException):
        svc_late.resolve_affected_trip(
            t_susp2.id, AffectedTripResolveRequest(action="REANUDAR"), admin
        )

    # Valid resume before departure returns t_susp2 to PROGRAMADO!
    resumed = svc.resolve_affected_trip(
        t_susp2.id, AffectedTripResolveRequest(action="REANUDAR"), admin
    )
    assert resumed.effective_status == TripStatus.PROGRAMADO.value
    assert resumed.affected_cause is None

    # Batch shift 2 days with partial results (1 valid affected + 1 already PROGRAMADO rejected)
    t_batch_ok = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        bus_id=b_active.id,
        original_bus_id=b_active.id,
        departure_at=combine_local(date(2026, 12, 16), time(14, 0)),
        scheduled_at=combine_local(date(2026, 12, 16), time(14, 0)),
        estimated_arrival_at=compute_estimated_arrival(
            combine_local(date(2026, 12, 16), time(14, 0)), 180
        ),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PENDIENTE_REPROGRAMACION.value,
        affected_cause=AffectedCause.SUSPENSION_RUTA.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    db_session.add(t_batch_ok)
    db_session.commit()

    batch_out = svc.resolve_affected_trips_batch(
        AffectedTripBatchResolveRequest(
            trip_ids=[t_batch_ok.id, t_susp2.id],
            action="DESPLAZAR_DIAS",
            days_offset=2,
            reason="Desplazamiento en lote",
        ),
        admin,
    )
    assert batch_out.resolved_count == 1
    assert batch_out.rejected_count == 1
    db_session.refresh(t_batch_ok)
    assert as_utc(t_batch_ok.departure_at) == combine_local(date(2026, 12, 18), time(14, 0))
