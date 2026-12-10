from datetime import timedelta
from decimal import Decimal
from fastapi import HTTPException
import pytest

from src.core.buses import BUS_STATUS_EN_REPOSO, BUS_STATUS_EN_SERVICIO, BUS_STATUS_INACTIVO
from src.core.datetime_utils import compute_estimated_arrival, utc_now
from src.core.security import hash_password
from src.core.trips import AffectedCause, ServiceCategory, TripStatus, TripType
from src.models import Cooperativa, Locality, Route, Trip, User, UserRole
from src.models.user import DocumentType
from src.repositories.user_repository import UserRepository
from src.schemas.bus_schemas import BusStatusUpdate
from src.schemas.trip_schemas import (
    BusEmergencyDeactivationRequest,
    TripCreateRefuerzo,
    TripInterruptRequest,
)
from src.services.bus_service import BusService
from src.services.trip_continuity import evaluate_bus_continuity
from src.services.trip_contingency_service import TripContingencyService
from src.repositories.trip_repository import TripRepository as RealTripRepository
from src.services.trip_service import TripService
from tests.test_trip_assignment import _create_bus_with_seats


def test_normal_and_emergency_bus_deactivation_interruption_and_rescue(db_session):
    coop = Cooperativa(name="Coop Loja", ruc="1104609829001", is_active=True)
    l1 = Locality(name="Loja", is_active=True)
    l2 = Locality(name="Quito", is_active=True)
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
        name="Loja - Quito",
        distance_km=Decimal("640.00"),
        estimated_time_minutes=300,
        current_price=Decimal("22.00"),
        is_active=True,
    )
    db_session.add(route)
    db_session.flush()

    bus_future_only = _create_bus_with_seats(db_session, coop.id, 1, "LAA-1001", 40, BUS_STATUS_EN_SERVICIO)
    bus_in_progress = _create_bus_with_seats(db_session, coop.id, 2, "LAA-1002", 40, BUS_STATUS_EN_SERVICIO)
    bus_manual_int = _create_bus_with_seats(db_session, coop.id, 3, "LAA-1003", 40, BUS_STATUS_EN_SERVICIO)
    bus_rescue = _create_bus_with_seats(db_session, coop.id, 4, "LAA-1004", 40, BUS_STATUS_EN_REPOSO)

    real_now = utc_now()
    dep_future_1 = real_now + timedelta(hours=6)
    dep_departed = real_now - timedelta(minutes=30)  # departed 30m ago -> effective EN_CURSO even though stored PROGRAMADO!
    dep_future_2 = real_now + timedelta(hours=8)

    t_fut1 = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        bus_id=bus_future_only.id,
        original_bus_id=bus_future_only.id,
        departure_at=dep_future_1,
        scheduled_at=dep_future_1,
        estimated_arrival_at=compute_estimated_arrival(dep_future_1, 300),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    t_ip = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        bus_id=bus_in_progress.id,
        original_bus_id=bus_in_progress.id,
        departure_at=dep_departed,
        scheduled_at=dep_departed,
        estimated_arrival_at=compute_estimated_arrival(dep_departed, 300),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    t_fut2 = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        bus_id=bus_in_progress.id,
        original_bus_id=bus_in_progress.id,
        departure_at=dep_future_2,
        scheduled_at=dep_future_2,
        estimated_arrival_at=compute_estimated_arrival(dep_future_2, 300),
        trip_type=TripType.EXTRA.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
        reason="Viaje extra",
    )
    t_manual_ip = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        bus_id=bus_manual_int.id,
        original_bus_id=bus_manual_int.id,
        departure_at=dep_departed,
        scheduled_at=dep_departed,
        estimated_arrival_at=compute_estimated_arrival(dep_departed, 300),
        trip_type=TripType.EXTRA.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
        reason="Viaje manual",
    )
    db_session.add_all([t_fut1, t_ip, t_fut2, t_manual_ip])
    db_session.commit()

    bus_svc = BusService(db_session)
    cont_svc = TripContingencyService(db_session)

    # CA-161: Normal deactivation on bus_future_only transitions t_fut1 to PENDIENTE_REPROGRAMACION (BAJA_BUS)
    bus_svc.change_status(coop.id, bus_future_only.id, BusStatusUpdate(status=BUS_STATUS_INACTIVO), admin)
    db_session.refresh(t_fut1)
    assert t_fut1.status == TripStatus.PENDIENTE_REPROGRAMACION.value
    assert t_fut1.affected_cause == AffectedCause.BAJA_BUS.value

    # CA-161: Normal deactivation on bus_in_progress (stored PROGRAMADO, effective EN_CURSO) is BLOCKED (409)!
    with pytest.raises(HTTPException) as block_exc:
        bus_svc.change_status(coop.id, bus_in_progress.id, BusStatusUpdate(status=BUS_STATUS_INACTIVO), admin)
    assert block_exc.value.status_code == 409

    # CA-162: Emergency deactivation rejects wrong confirmation or short reason (< 10 chars)
    with pytest.raises(HTTPException) as bad_conf:
        cont_svc.execute_emergency_bus_deactivation(
            bus_in_progress.id,
            BusEmergencyDeactivationRequest(reason="Falla grave de motor en ruta", confirmation_text="SI"),
            admin,
        )
    assert bad_conf.value.status_code == 422

    # Valid emergency deactivation sets bus INACTIVO, t_ip -> INTERRUMPIDO, t_fut2 -> PENDIENTE_REPROGRAMACION
    em_res = cont_svc.execute_emergency_bus_deactivation(
        bus_in_progress.id,
        BusEmergencyDeactivationRequest(
            reason="Avería mecánica mayor en el sector El Cisne",
            confirmation_text="CONFIRMAR",
        ),
        admin,
    )
    assert em_res.new_bus_status == BUS_STATUS_INACTIVO
    assert em_res.interrupted_trip_ids == [t_ip.id]
    assert em_res.affected_future_trip_count == 1
    assert em_res.can_create_rescue is False

    # Manual interruption without deactivating bus sets logical location to DESCONOCIDA
    cont_svc.interrupt_trip_manual(
        t_manual_ip.id,
        TripInterruptRequest(reason="Bloqueo vial imprevisto"),
        admin,
    )
    hist = RealTripRepository(db_session).list_bus_trips_for_continuity(bus_manual_int.id)
    ev = evaluate_bus_continuity(
        candidate_origin_id=l2.id,
        candidate_destination_id=l1.id,
        candidate_departure_at=real_now + timedelta(hours=6),
        candidate_arrival_at=real_now + timedelta(hours=11),
        bus_trips=hist,
    )
    assert ev.location_unknown is True
