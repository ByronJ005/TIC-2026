from datetime import date, timedelta
from decimal import Decimal
from fastapi import HTTPException
import pytest

from src.core.buses import BUS_STATUS_EN_SERVICIO
from src.core.datetime_utils import compute_estimated_arrival, ecuador_today, utc_now
from src.core.security import hash_password
from src.core.trips import (
    AUDIT_MODULE_TURNOS,
    AffectedCause,
    AutoCancelReason,
    ServiceCategory,
    TripStatus,
    TripType,
)
from src.models import (
    AuditLog,
    Cooperativa,
    CooperativaGeneralRoute,
    Frequency,
    Locality,
    Notification,
    Route,
    Trip,
    User,
    UserRole,
)
from src.models.user import DocumentType
from src.repositories.user_repository import UserRepository
from src.schemas.route_schemas import RouteEstadoUpdate, RouteUpdate
from src.schemas.trip_schemas import RouteSuspensionRequest, TripCreateRefuerzo
from src.services.cooperativa_route_service import CooperativaRouteService
from src.services.route_service import RouteService
from src.services.trip_service import TripService
from tests.test_trip_assignment import _create_bus_with_seats


def test_general_route_cascade_two_coops_in_progress_block_and_historical_origin_lock(db_session):
    coop_1 = Cooperativa(name="Coop 1", ruc="1104609829001", is_active=True)
    coop_2 = Cooperativa(name="Coop 2", ruc="0928923075001", is_active=True)
    l1 = Locality(name="Loja", is_active=True)
    l2 = Locality(name="Quito", is_active=True)
    l3 = Locality(name="Guayaquil", is_active=True)
    db_session.add_all([coop_1, coop_2, l1, l2, l3])
    db_session.flush()

    ur = UserRepository(db_session)
    admin_gen = User(
        document_type=DocumentType.CEDULA,
        document_number="1710034065",
        first_name="Gen",
        last_name="Admin",
        email="gen@term.ec",
        hashed_password=hash_password("Pass1234!"),
        is_active=True,
    )
    admin_gen.roles = [UserRole.ADMIN_GENERAL, UserRole.PASAJERO]
    ur.create(admin_gen)

    admin_c1 = User(
        document_type=DocumentType.CEDULA,
        document_number="1104609829",
        first_name="Admin",
        last_name="C1",
        email="c1@coop.ec",
        hashed_password=hash_password("Pass1234!"),
        cooperativa_id=coop_1.id,
        is_active=True,
    )
    admin_c1.roles = [UserRole.ADMIN_COOPERATIVA, UserRole.PASAJERO]
    ur.create(admin_c1)

    admin_c2 = User(
        document_type=DocumentType.CEDULA,
        document_number="0928923075",
        first_name="Admin",
        last_name="C2",
        email="c2@coop.ec",
        hashed_password=hash_password("Pass1234!"),
        cooperativa_id=coop_2.id,
        is_active=True,
    )
    admin_c2.roles = [UserRole.ADMIN_COOPERATIVA, UserRole.PASAJERO]
    ur.create(admin_c2)

    r_gen = Route(
        cooperativa_id=None,
        origin_id=l1.id,
        destination_id=l2.id,
        name="Loja - Quito",
        distance_km=Decimal("640.00"),
        estimated_time_minutes=300,
        current_price=Decimal("22.00"),
        is_active=True,
    )
    r_spec_hist = Route(
        cooperativa_id=coop_1.id,
        origin_id=l1.id,
        destination_id=l2.id,
        name="Loja - Quito Esp",
        distance_km=Decimal("645.00"),
        estimated_time_minutes=300,
        current_price=Decimal("22.00"),
        is_active=True,
    )
    db_session.add_all([r_gen, r_spec_hist])
    db_session.flush()

    db_session.add_all(
        [
            CooperativaGeneralRoute(cooperativa_id=coop_1.id, route_id=r_gen.id, is_active=True),
            CooperativaGeneralRoute(cooperativa_id=coop_2.id, route_id=r_gen.id, is_active=True),
        ]
    )
    b1 = _create_bus_with_seats(db_session, coop_1.id, 1, "LAA-1001", 40, BUS_STATUS_EN_SERVICIO)
    b2 = _create_bus_with_seats(db_session, coop_2.id, 1, "PBA-2001", 40, BUS_STATUS_EN_SERVICIO)

    real_now = utc_now()
    dep_fut = real_now + timedelta(hours=12)

    f1 = Frequency(
        cooperativa_id=coop_1.id,
        route_id=r_gen.id,
        mode="HORA_FIJA",
        departure_time=dep_fut.time().replace(second=0, microsecond=0),
        weekdays_mask=127,
        valid_from=ecuador_today(),
        is_active=True,
    )
    t_c1 = Trip(
        cooperativa_id=coop_1.id,
        route_id=r_gen.id,
        bus_id=b1.id,
        original_bus_id=b1.id,
        departure_at=dep_fut,
        scheduled_at=dep_fut,
        estimated_arrival_at=compute_estimated_arrival(dep_fut, 300),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    t_c2 = Trip(
        cooperativa_id=coop_2.id,
        route_id=r_gen.id,
        bus_id=b2.id,
        original_bus_id=b2.id,
        departure_at=dep_fut,
        scheduled_at=dep_fut,
        estimated_arrival_at=compute_estimated_arrival(dep_fut, 300),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    # Historical cancelled trip on r_spec_hist -> must permanently lock Origin/Destination (CA-79)
    past_dep = real_now - timedelta(days=5)
    t_hist = Trip(
        cooperativa_id=coop_1.id,
        route_id=r_spec_hist.id,
        departure_at=past_dep,
        scheduled_at=past_dep,
        estimated_arrival_at=compute_estimated_arrival(past_dep, 300),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.CANCELADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    db_session.add_all([f1, t_c1, t_c2, t_hist])
    db_session.commit()

    # CA-79: Editing Origin/Destination on r_spec_hist (which only has a past CANCELADO trip!) is blocked!
    coop_route_svc = CooperativaRouteService(db_session)
    with pytest.raises(HTTPException) as lock_exc:
        coop_route_svc.update_specific_route(
            coop_1.id,
            r_spec_hist.id,
            RouteUpdate(origin_id=l3.id),
            admin_c1,
        )
    assert lock_exc.value.status_code == 409

    # CA-163: Suspend general route -> affects both cooperatives, audits 1 event per cooperative, notifies both admins!
    route_svc = RouteService(db_session)
    susp_resp = route_svc.suspend_general_route(
        r_gen.id,
        RouteSuspensionRequest(
            reason="Deslizamiento en sector Saraguro",
            estimated_end_date=ecuador_today() + timedelta(days=2),
        ),
        admin_gen,
    )
    assert susp_resp.is_suspended is True
    db_session.refresh(t_c1)
    db_session.refresh(t_c2)
    assert t_c1.status == TripStatus.PENDIENTE_REPROGRAMACION.value
    assert t_c1.affected_cause == AffectedCause.SUSPENSION_RUTA.value
    assert t_c2.status == TripStatus.PENDIENTE_REPROGRAMACION.value

    susp_audits = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.module == AUDIT_MODULE_TURNOS,
            AuditLog.action == "SUSPENDER_RUTA",
        )
        .all()
    )
    assert {a.cooperativa_id for a in susp_audits} == {coop_1.id, coop_2.id}
    assert db_session.query(Notification).filter(Notification.user_id == admin_c1.id).count() >= 1
    assert db_session.query(Notification).filter(Notification.user_id == admin_c2.id).count() >= 1

    # Add an in-progress trip on r_spec_hist -> normal deactivation blocked (409), emergency deactivation succeeds & allows rescue!
    dep_ip = real_now - timedelta(minutes=20)
    t_ip_route = Trip(
        cooperativa_id=coop_1.id,
        route_id=r_spec_hist.id,
        bus_id=b1.id,
        original_bus_id=b1.id,
        departure_at=dep_ip,
        scheduled_at=dep_ip,
        estimated_arrival_at=compute_estimated_arrival(dep_ip, 300),
        trip_type=TripType.EXTRA.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
        reason="En curso",
    )
    db_session.add(t_ip_route)
    db_session.commit()

    with pytest.raises(HTTPException) as norm_deact_exc:
        coop_route_svc.update_specific_route_estado(
            coop_1.id,
            r_spec_hist.id,
            RouteEstadoUpdate(is_active=False, confirm=True),
            admin_c1,
        )
    assert norm_deact_exc.value.status_code == 409

    coop_route_svc.update_specific_route_estado(
        coop_1.id,
        r_spec_hist.id,
        RouteEstadoUpdate(
            is_active=False,
            confirm=True,
            emergency=True,
            reason="Cierre definitivo por colapso de puente",
            confirmation_text="CONFIRMAR",
        ),
        admin_c1,
    )
    db_session.refresh(t_ip_route)
    assert t_ip_route.status == TripStatus.INTERRUMPIDO.value

    # Permanent deactivation of r_gen cancels t_c1 & t_c2 (RUTA_DESACTIVADA) and deactivates f1!
    route_svc.update_general_route_estado(
        r_gen.id,
        RouteEstadoUpdate(is_active=False, confirm=True),
        admin_gen,
    )
    db_session.refresh(t_c1)
    db_session.refresh(f1)
    assert t_c1.status == TripStatus.CANCELADO.value
    assert t_c1.cancel_reason == AutoCancelReason.RUTA_DESACTIVADA.value
    assert f1.is_active is False
