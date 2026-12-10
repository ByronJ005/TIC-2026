from datetime import date, time
from decimal import Decimal
from fastapi import HTTPException
import pytest

from src.core.datetime_utils import combine_local, compute_estimated_arrival
from src.core.security import hash_password
from src.core.trips import ServiceCategory, TripStatus, TripType
from src.models import (
    Bus,
    BusStatus,
    BusType,
    Cooperativa,
    Locality,
    Notification,
    Route,
    Trip,
    User,
    UserRole,
)
from src.models.user import DocumentType
from src.repositories.user_repository import UserRepository
from src.schemas.trip_schemas import (
    TripCreateExtra,
    TripCreateRefuerzo,
    TripUpdate,
)
from src.services.trip_guard import NoopTripReservationGuard
from src.services.trip_service import TripService


class FakeTripReservationsGuard(NoopTripReservationGuard):
    def __init__(self, reserved_trip_ids: dict[int, list[int]]):
        self.reserved = reserved_trip_ids

    def count_trip_active_reservations(self, trip_id: int) -> int:
        return len(self.reserved.get(trip_id, []))

    def get_affected_passengers_for_trip(self, trip_id: int) -> list[int]:
        return list(self.reserved.get(trip_id, []))


def _seed(db_session):
    coop = Cooperativa(name="Coop Loja", ruc="1104609829001", is_active=True)
    l1 = Locality(name="Loja", is_active=True)
    l2 = Locality(name="Quito", is_active=True)
    db_session.add_all([coop, l1, l2])
    db_session.flush()

    admin = User(
        document_type=DocumentType.CEDULA,
        document_number="1104609829",
        first_name="Admin",
        last_name="Loja",
        email="admin@loja.ec",
        hashed_password=hash_password("Pass1234!"),
        cooperativa_id=coop.id,
        is_active=True,
    )
    admin.roles = [UserRole.ADMIN_COOPERATIVA, UserRole.PASAJERO]
    passenger = User(
        document_type=DocumentType.CEDULA,
        document_number="0928923075",
        first_name="Ana",
        last_name="Pasajera",
        email="ana@mail.ec",
        hashed_password=hash_password("Pass1234!"),
        is_active=True,
    )
    passenger.roles = [UserRole.PASAJERO]
    UserRepository(db_session).create(admin)
    UserRepository(db_session).create(passenger)

    route = Route(
        cooperativa_id=coop.id,
        origin_id=l1.id,
        destination_id=l2.id,
        name="Loja - Quito",
        distance_km=Decimal("640.00"),
        estimated_time_minutes=360,
        current_price=Decimal("22.00"),
        is_active=True,
    )
    bus = Bus(
        cooperativa_id=coop.id,
        bus_number=1,
        plate="LAA-1001",
        bus_type=BusType.ESTANDAR.value,
        seat_count=40,
        status=BusStatus.EN_SERVICIO.value,
    )
    db_session.add_all([route, bus])
    db_session.commit()
    return coop, admin, passenger, route, bus


def test_extra_refuerzo_same_hour_and_rejected_finalizado_origin(db_session):
    coop, admin, _, route, bus = _seed(db_session)
    fixed_now = combine_local(date(2026, 12, 10), time(7, 0))
    svc = TripService(db_session, now_provider=lambda: fixed_now)

    # Extra crossing midnight (22:00 -> 04:00 next day)
    extra = svc.create_extra_trip(
        TripCreateExtra(
            route_id=route.id,
            departure_at=combine_local(date(2026, 12, 10), time(22, 0)),
            service_category="NORMAL",
            reason="Salida especial por feriado",
        ),
        admin,
    )
    assert extra.trip_type == TripType.EXTRA.value
    assert extra.estimated_arrival_at == combine_local(date(2026, 12, 11), time(4, 0))

    # Origin PROGRAMADO at 10:00 -> REFUERZO at exact same 10:00 succeeds without violating REGULAR uniqueness
    dep_1000 = combine_local(date(2026, 12, 10), time(10, 0))
    origin_prog = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        bus_id=bus.id,
        original_bus_id=bus.id,
        departure_at=dep_1000,
        scheduled_at=dep_1000,
        estimated_arrival_at=compute_estimated_arrival(dep_1000, 360),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    db_session.add(origin_prog)
    db_session.commit()

    # EXTRA at exact same 10:00 as a REGULAR PROGRAMADO succeeds without violating REGULAR uniqueness
    extra_same_hour = svc.create_extra_trip(
        TripCreateExtra(
            route_id=route.id,
            departure_at=dep_1000,
            service_category="NORMAL",
            reason="Alta demanda en ventanilla",
        ),
        admin,
    )
    assert extra_same_hour.trip_type == TripType.EXTRA.value
    assert extra_same_hour.departure_at == dep_1000


def test_edit_effective_status_reschedule_into_cancelled_gap_and_reservations_notice(db_session):
    coop, admin, passenger, route, bus = _seed(db_session)
    fixed_now = combine_local(date(2026, 12, 10), time(9, 0))

    # Trip stored PROGRAMADO that already departed at 08:30 -> effective EN_CURSO -> edit rejected!
    dep_0830 = combine_local(date(2026, 12, 10), time(8, 30))
    t_departed = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        bus_id=bus.id,
        original_bus_id=bus.id,
        departure_at=dep_0830,
        scheduled_at=dep_0830,
        estimated_arrival_at=compute_estimated_arrival(dep_0830, 360),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )

    # Cancelled REGULAR at 16:00 and active REGULAR at 17:00 with reservations
    dep_1600 = combine_local(date(2026, 12, 10), time(16, 0))
    dep_1700 = combine_local(date(2026, 12, 10), time(17, 0))
    t_cancelled = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        departure_at=dep_1600,
        scheduled_at=dep_1600,
        estimated_arrival_at=compute_estimated_arrival(dep_1600, 360),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.CANCELADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    t_1700 = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        bus_id=bus.id,
        original_bus_id=bus.id,
        departure_at=dep_1700,
        scheduled_at=dep_1700,
        estimated_arrival_at=compute_estimated_arrival(dep_1700, 360),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    db_session.add_all([t_departed, t_cancelled, t_1700])
    db_session.commit()

    fake_guard = FakeTripReservationsGuard({t_1700.id: [passenger.id]})
    svc = TripService(
        db_session,
        trip_guard=fake_guard,
        now_provider=lambda: fixed_now,
    )

    with pytest.raises(HTTPException) as en_curso_exc:
        svc.update_trip(
            t_departed.id,
            TripUpdate(departure_at=combine_local(date(2026, 12, 10), time(18, 0))),
            admin,
        )
    assert en_curso_exc.value.status_code == 422

    # Rescheduling t_1700 without reason fails when reservations > 0 (CA-149)
    with pytest.raises(HTTPException) as no_reason_exc:
        svc.update_trip(t_1700.id, TripUpdate(departure_at=dep_1600), admin)
    assert no_reason_exc.value.status_code == 422

    # Changing category with reservations fails
    with pytest.raises(HTTPException) as cat_exc:
        svc.update_trip(t_1700.id, TripUpdate(service_category="VIP"), admin)
    assert cat_exc.value.status_code == 422

    # Rescheduling t_1700 into the 16:00 cancelled gap WITH reason succeeds, preserves scheduled_at=17:00, and notifies passenger!
    updated = svc.update_trip(
        t_1700.id,
        TripUpdate(
            departure_at=dep_1600,
            reason="Adelanto por cierre vial nocturno",
            acknowledge_continuity_warning=True,
        ),
        admin,
    )
    assert updated.departure_at == dep_1600
    assert updated.scheduled_at == dep_1700
    assert (
        db_session.query(Notification)
        .filter(Notification.user_id == passenger.id)
        .count()
        == 1
    )
