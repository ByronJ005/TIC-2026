from datetime import date, time
from decimal import Decimal
from fastapi import HTTPException
import pytest

from src.core.buses import BUS_STATUS_EN_SERVICIO
from src.core.datetime_utils import combine_local, compute_estimated_arrival
from src.core.security import hash_password
from src.core.trips import (
    AUDIT_MODULE_TURNOS,
    AutoCancelReason,
    SYSTEM_ACTOR_NAME,
    ServiceCategory,
    TripSeatStatus,
    TripStatus,
    TripType,
)
from src.models import (
    AuditLog,
    Cooperativa,
    Locality,
    Notification,
    Route,
    Trip,
    TripSeat,
    User,
    UserRole,
)
from src.models.user import DocumentType
from src.repositories.user_repository import UserRepository
from src.schemas.trip_schemas import TripBatchCancelRequest, TripCancelRequest
from src.services.trip_lifecycle_service import TripLifecycleService
from src.services.trip_service import TripService
from tests.test_trip_assignment import _create_bus_with_seats
from tests.test_trip_service import FakeTripReservationsGuard


def test_clock_effective_status_sales_windows_cancel_and_idempotent_expiration(db_session):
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
    passenger = User(
        document_type=DocumentType.CEDULA,
        document_number="0928923075",
        first_name="Luis",
        last_name="Pasajero",
        email="luis@mail.ec",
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
        name="Loja - Cuenca",
        distance_km=Decimal("210.00"),
        estimated_time_minutes=120,
        current_price=Decimal("8.50"),
        is_active=True,
    )
    db_session.add(route)
    db_session.flush()
    bus = _create_bus_with_seats(db_session, coop.id, 1, "LAA-1001", 40, BUS_STATUS_EN_SERVICIO)

    # CA-158: Trip 08:00-10:00, overdue PENDIENTE_BUS at 07:30, overdue PENDIENTE_REPROGRAMACION at 07:45
    dep_0730 = combine_local(date(2026, 12, 10), time(7, 30))
    dep_0745 = combine_local(date(2026, 12, 10), time(7, 45))
    dep_0800 = combine_local(date(2026, 12, 10), time(8, 0))
    dep_1400 = combine_local(date(2026, 12, 10), time(14, 0))

    t_pend_bus = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        departure_at=dep_0730,
        scheduled_at=dep_0730,
        estimated_arrival_at=compute_estimated_arrival(dep_0730, 120),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PENDIENTE_BUS.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    t_pend_reprog = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        bus_id=bus.id,
        original_bus_id=bus.id,
        departure_at=dep_0745,
        scheduled_at=dep_0745,
        estimated_arrival_at=compute_estimated_arrival(dep_0745, 120),
        trip_type=TripType.EXTRA.value,
        status=TripStatus.PENDIENTE_REPROGRAMACION.value,
        service_category=ServiceCategory.NORMAL.value,
        reason="Extra",
    )
    t_08 = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        bus_id=bus.id,
        original_bus_id=bus.id,
        departure_at=dep_0800,
        scheduled_at=dep_0800,
        estimated_arrival_at=compute_estimated_arrival(dep_0800, 120),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    t_14 = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        bus_id=bus.id,
        original_bus_id=bus.id,
        departure_at=dep_1400,
        scheduled_at=dep_1400,
        estimated_arrival_at=compute_estimated_arrival(dep_1400, 120),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    db_session.add_all([t_pend_bus, t_pend_reprog, t_08, t_14])
    db_session.flush()
    db_session.add(
        TripSeat(
            trip_id=t_14.id,
            seat_number=1,
            floor=1,
            status=TripSeatStatus.DISPONIBLE.value,
        )
    )
    db_session.commit()

    now_0830 = combine_local(date(2026, 12, 10), time(8, 30))
    now_1000 = combine_local(date(2026, 12, 10), time(10, 0))

    # At 08:30: t_08 is EN_CURSO; before expiration task runs, t_pend_bus shows virtual CANCELADO
    r_0830 = TripService(db_session, now_provider=lambda: now_0830).get_trip(t_08.id, admin)
    assert r_0830.effective_status == TripStatus.EN_CURSO.value
    r_virt = TripService(db_session, now_provider=lambda: now_0830).get_trip(t_pend_bus.id, admin)
    assert r_virt.effective_status == TripStatus.CANCELADO.value

    # At 10:00: t_08 is FINALIZADO
    r_1000 = TripService(db_session, now_provider=lambda: now_1000).get_trip(t_08.id, admin)
    assert r_1000.effective_status == TripStatus.FINALIZADO.value

    # CA-159: Sales windows on t_14 (14:00) at 13:30 (allowed), 13:31 (online closed), 13:46 (direct only), and sold-out
    r_1330 = TripService(
        db_session, now_provider=lambda: combine_local(date(2026, 12, 10), time(13, 30))
    ).get_trip(t_14.id, admin)
    assert r_1330.can_sell_online is True
    assert r_1330.can_sell_at_counter is True

    r_1331 = TripService(
        db_session, now_provider=lambda: combine_local(date(2026, 12, 10), time(13, 31))
    ).get_trip(t_14.id, admin)
    assert r_1331.can_sell_online is False
    assert r_1331.can_sell_at_counter is True
    assert r_1331.direct_sale_only_at_counter is False

    r_1346 = TripService(
        db_session, now_provider=lambda: combine_local(date(2026, 12, 10), time(13, 46))
    ).get_trip(t_14.id, admin)
    assert r_1346.can_sell_at_counter is True
    assert r_1346.direct_sale_only_at_counter is True

    t_14.seats[0].status = TripSeatStatus.VENDIDO.value
    db_session.commit()
    r_sold_out = TripService(
        db_session, now_provider=lambda: combine_local(date(2026, 12, 10), time(11, 0))
    ).get_trip(t_14.id, admin)
    assert r_sold_out.can_sell_online is False
    assert r_sold_out.can_sell_at_counter is False

    # Idempotent expiration task at 08:30 (CA-158)
    guard = FakeTripReservationsGuard({t_pend_reprog.id: [passenger.id]})
    life = TripLifecycleService(
        db_session, trip_guard=guard, now_provider=lambda: now_0830
    )
    expired_1 = life.expire_overdue_pending_trips()
    assert expired_1 == 2
    db_session.refresh(t_pend_bus)
    db_session.refresh(t_pend_reprog)
    assert t_pend_bus.cancel_reason == AutoCancelReason.SIN_BUS_ASIGNADO.value
    assert t_pend_reprog.cancel_reason == AutoCancelReason.VENCIDO_SIN_REPROGRAMAR.value

    sys_logs_count = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.module == AUDIT_MODULE_TURNOS,
            AuditLog.user_role == SYSTEM_ACTOR_NAME,
        )
        .count()
    )
    assert sys_logs_count == 2
    assert db_session.query(Notification).filter(Notification.user_id == passenger.id).count() == 1

    # Second run is strictly idempotent: 0 expired, no duplicate audits/notifications
    assert life.expire_overdue_pending_trips() == 0
    assert (
        db_session.query(AuditLog)
        .filter(
            AuditLog.module == AUDIT_MODULE_TURNOS,
            AuditLog.user_role == SYSTEM_ACTOR_NAME,
        )
        .count()
        == 2
    )

    # CA-160: Cannot cancel EN_CURSO (t_08 at 08:30); batch cancel cancels t_14 (PROGRAMADO) and rejects t_08 (EN_CURSO)
    with pytest.raises(HTTPException) as cancel_ip_exc:
        life.cancel_trip(t_08.id, TripCancelRequest(reason="Intento en curso"), admin)
    assert cancel_ip_exc.value.status_code == 422
    assert "interrupción" in cancel_ip_exc.value.detail

    batch_res = life.cancel_trips_batch(
        TripBatchCancelRequest(
            trip_ids=[t_14.id, t_08.id],
            reason="Cancelación operativa por clima",
        ),
        admin,
    )
    assert batch_res.cancelled_count == 1
    assert batch_res.rejected_count == 1
