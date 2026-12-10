from datetime import date, time
from decimal import Decimal
from fastapi import HTTPException
import pytest

from src.core.datetime_utils import combine_local, compute_estimated_arrival
from src.core.security import hash_password
from src.core.trips import (
    AUDIT_MODULE_TURNOS,
    ServiceCategory,
    TripStatus,
    TripType,
)
from src.models import (
    AuditLog,
    Cooperativa,
    CooperativaFare,
    CooperativaGeneralRoute,
    Locality,
    Route,
    Trip,
    User,
    UserRole,
)
from src.models.user import DocumentType
from src.repositories.user_repository import UserRepository
from src.schemas.frequency_schemas import (
    FrequencyCreate,
    FrequencyStatusUpdate,
    FrequencyUpdate,
)
from src.services.frequency_service import FrequencyService


def _seed_scenario(db_session):
    coop_a = Cooperativa(name="Coop Loja", ruc="1104609829001", is_active=True)
    coop_b = Cooperativa(name="Coop Sur", ruc="0928923075001", is_active=True)
    l1 = Locality(name="Loja", is_active=True)
    l2 = Locality(name="Quito", is_active=True)
    l3 = Locality(name="Cuenca", is_active=True)
    db_session.add_all([coop_a, coop_b, l1, l2, l3])
    db_session.flush()

    admin_a = User(
        document_type=DocumentType.CEDULA,
        document_number="1104609829",
        first_name="Admin",
        last_name="A",
        email="admin.a@coop.ec",
        hashed_password=hash_password("Pass1234!"),
        cooperativa_id=coop_a.id,
        is_active=True,
    )
    admin_a.roles = [UserRole.ADMIN_COOPERATIVA, UserRole.PASAJERO]
    UserRepository(db_session).create(admin_a)

    r_own = Route(
        cooperativa_id=coop_a.id,
        origin_id=l1.id,
        destination_id=l2.id,
        name="Loja - Quito",
        distance_km=Decimal("640.00"),
        estimated_time_minutes=600,
        current_price=Decimal("22.00"),
        is_active=True,
    )
    r_own_alt = Route(
        cooperativa_id=coop_a.id,
        origin_id=l1.id,
        destination_id=l3.id,
        name="Loja - Cuenca",
        distance_km=Decimal("210.00"),
        estimated_time_minutes=240,
        current_price=Decimal("8.50"),
        is_active=True,
    )
    r_other = Route(
        cooperativa_id=coop_b.id,
        origin_id=l1.id,
        destination_id=l3.id,
        name="Loja - Cuenca B",
        distance_km=Decimal("215.00"),
        estimated_time_minutes=240,
        current_price=Decimal("8.50"),
        is_active=True,
    )
    r_gen_unadopted = Route(
        cooperativa_id=None,
        origin_id=l2.id,
        destination_id=l3.id,
        name="Quito - Cuenca",
        distance_km=Decimal("450.00"),
        estimated_time_minutes=480,
        current_price=Decimal("15.00"),
        is_active=True,
    )
    r_gen_adopted = Route(
        cooperativa_id=None,
        origin_id=l3.id,
        destination_id=l2.id,
        name="Cuenca - Quito",
        distance_km=Decimal("450.00"),
        estimated_time_minutes=480,
        current_price=Decimal("15.00"),
        is_active=True,
    )
    r_no_price = Route(
        cooperativa_id=coop_a.id,
        origin_id=l2.id,
        destination_id=l1.id,
        name="Quito - Loja",
        distance_km=Decimal("640.00"),
        estimated_time_minutes=600,
        current_price=None,
        is_active=True,
    )
    r_suspended = Route(
        cooperativa_id=coop_a.id,
        origin_id=l3.id,
        destination_id=l1.id,
        name="Cuenca - Loja",
        distance_km=Decimal("210.00"),
        estimated_time_minutes=240,
        current_price=Decimal("8.50"),
        is_active=True,
        is_suspended=True,
        suspended_reason="Deslizamiento en vía",
    )
    db_session.add_all(
        [
            r_own,
            r_own_alt,
            r_other,
            r_gen_unadopted,
            r_gen_adopted,
            r_no_price,
            r_suspended,
        ]
    )
    db_session.flush()

    db_session.add(
        CooperativaGeneralRoute(
            cooperativa_id=coop_a.id,
            route_id=r_gen_adopted.id,
            is_active=True,
        )
    )
    fare_surcharge = CooperativaFare(
        cooperativa_id=coop_a.id,
        name="Servicio VIP",
        adjustment_type="RECARGO",
        percentage=Decimal("20.00"),
        is_active=True,
    )
    fare_discount = CooperativaFare(
        cooperativa_id=coop_a.id,
        name="Convenio",
        adjustment_type="DESCUENTO",
        percentage=Decimal("15.00"),
        is_active=True,
    )
    db_session.add_all([fare_surcharge, fare_discount])
    db_session.commit()
    return {
        "coop_a": coop_a,
        "admin_a": admin_a,
        "r_own": r_own,
        "r_own_alt": r_own_alt,
        "r_other": r_other,
        "r_gen_unadopted": r_gen_unadopted,
        "r_gen_adopted": r_gen_adopted,
        "r_no_price": r_no_price,
        "r_suspended": r_suspended,
        "fare_surcharge": fare_surcharge,
        "fare_discount": fare_discount,
    }


def test_frequency_eligibility_duplicates_shared_border_and_audit(db_session):
    s = _seed_scenario(db_session)
    fixed_now = combine_local(date(2026, 12, 10), time(8, 0))
    svc = FrequencyService(db_session, now_provider=lambda: fixed_now)

    # Create on adopted general route with surcharge fare succeeds
    created = svc.create_frequency(
        FrequencyCreate(
            route_id=s["r_gen_adopted"].id,
            mode="INTERVALO",
            start_time="05:00",
            end_time="09:00",
            interval_minutes=30,
            weekdays=[1, 2, 3, 4, 5],
            valid_from=date(2026, 12, 10),
            service_category="VIP",
            surcharge_fare_id=s["fare_surcharge"].id,
        ),
        s["admin_a"],
    )
    assert created.estimated_daily_departures == 9
    assert created.status == "ACTIVA"

    # Overlapping / shared border 09:00-17:00 is allowed (not identical)
    border = svc.create_frequency(
        FrequencyCreate(
            route_id=s["r_gen_adopted"].id,
            mode="INTERVALO",
            start_time="09:00",
            end_time="17:00",
            interval_minutes=30,
            weekdays=[1, 2, 3, 4, 5],
            valid_from=date(2026, 12, 10),
            service_category="VIP",
            surcharge_fare_id=s["fare_surcharge"].id,
        ),
        s["admin_a"],
    )
    assert border.id != created.id

    # VIP without surcharge is rejected; NORMAL with surcharge is rejected
    with pytest.raises(HTTPException) as vip_no_sur:
        svc.create_frequency(
            FrequencyCreate(
                route_id=s["r_gen_adopted"].id,
                mode="HORA_FIJA",
                departure_time="18:00",
                weekdays=[1, 2, 3, 4, 5],
                valid_from=date(2026, 12, 10),
                service_category="VIP",
            ),
            s["admin_a"],
        )
    assert vip_no_sur.value.status_code == 422

    with pytest.raises(HTTPException) as norm_with_sur:
        svc.create_frequency(
            FrequencyCreate(
                route_id=s["r_gen_adopted"].id,
                mode="HORA_FIJA",
                departure_time="18:00",
                weekdays=[1, 2, 3, 4, 5],
                valid_from=date(2026, 12, 10),
                service_category="NORMAL",
                surcharge_fare_id=s["fare_surcharge"].id,
            ),
            s["admin_a"],
        )
    assert norm_with_sur.value.status_code == 422

    # Exact duplicate active rejected (422)
    with pytest.raises(HTTPException) as dup_exc:
        svc.create_frequency(
            FrequencyCreate(
                route_id=s["r_gen_adopted"].id,
                mode="INTERVALO",
                start_time="05:00",
                end_time="09:00",
                interval_minutes=30,
                weekdays=[1, 2, 3, 4, 5],
                valid_from=date(2026, 12, 12),
                service_category="VIP",
                surcharge_fare_id=s["fare_surcharge"].id,
            ),
            s["admin_a"],
        )
    assert dup_exc.value.status_code == 422

    # Ineligible routes and discount fare rejected and audited (CA-143)
    for bad_route, expected_status in [
        (s["r_other"].id, 403),
        (s["r_gen_unadopted"].id, 422),
        (s["r_no_price"].id, 422),
        (s["r_suspended"].id, 422),
    ]:
        with pytest.raises(HTTPException) as exc:
            svc.create_frequency(
                FrequencyCreate(
                    route_id=bad_route,
                    mode="HORA_FIJA",
                    departure_time="20:00",
                    weekdays=[1, 2],
                    valid_from=date(2026, 12, 10),
                ),
                s["admin_a"],
            )
        assert exc.value.status_code == expected_status

    with pytest.raises(HTTPException) as disc_exc:
        svc.create_frequency(
            FrequencyCreate(
                route_id=s["r_own"].id,
                mode="HORA_FIJA",
                departure_time="20:00",
                weekdays=[1],
                valid_from=date(2026, 12, 10),
                surcharge_fare_id=s["fare_discount"].id,
            ),
            s["admin_a"],
        )
    assert disc_exc.value.status_code == 422

    rejected_logs = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.module == AUDIT_MODULE_TURNOS,
            AuditLog.result == "REJECTED",
        )
        .count()
    )
    assert rejected_logs >= 6


def test_route_locked_and_deactivation_preserves_existing_trips(db_session):
    s = _seed_scenario(db_session)
    fixed_now = combine_local(date(2026, 12, 10), time(8, 0))
    svc = FrequencyService(db_session, now_provider=lambda: fixed_now)

    freq = svc.create_frequency(
        FrequencyCreate(
            route_id=s["r_own"].id,
            mode="HORA_FIJA",
            departure_time="20:00",
            weekdays=[1, 2, 3, 4, 5, 6, 7],
            valid_from=date(2026, 12, 10),
        ),
        s["admin_a"],
    )
    assert freq.route_locked is False

    dep = combine_local(date(2026, 12, 11), time(20, 0))
    trip = Trip(
        cooperativa_id=s["coop_a"].id,
        route_id=s["r_own"].id,
        frequency_id=freq.id,
        departure_at=dep,
        scheduled_at=dep,
        estimated_arrival_at=compute_estimated_arrival(dep, 600),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PENDIENTE_BUS.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    db_session.add(trip)
    db_session.commit()

    # Changing route when trips exist is blocked (CA-144)
    with pytest.raises(HTTPException) as lock_exc:
        svc.update_frequency(
            freq.id,
            FrequencyUpdate(
                route_id=s["r_own_alt"].id,
                mode="HORA_FIJA",
                departure_time="20:00",
                weekdays=[1, 2, 3, 4, 5, 6, 7],
                valid_from=date(2026, 12, 10),
            ),
            s["admin_a"],
        )
    assert lock_exc.value.status_code == 422

    # Deactivating frequency leaves existing trip untouched (CA-144)
    deactivated = svc.change_frequency_status(
        freq.id, FrequencyStatusUpdate(is_active=False), s["admin_a"]
    )
    assert deactivated.is_active is False
    assert deactivated.status == "INACTIVA"
    assert deactivated.route_locked is True

    db_session.refresh(trip)
    assert trip.status == TripStatus.PENDIENTE_BUS.value
