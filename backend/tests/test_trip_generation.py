from datetime import date, time
from decimal import Decimal
from fastapi import HTTPException
import pytest

from src.core.datetime_utils import combine_local
from src.core.security import hash_password
from src.core.trips import (
    FrequencyMode,
    REJECT_ERROR_INESPERADO,
    REJECT_RUTA_INACTIVA,
    REJECT_RUTA_SIN_PRECIO,
    SKIP_YA_EXISTE,
    ServiceCategory,
    TripStatus,
    weekdays_to_mask,
)
from src.models import (
    Cooperativa,
    CooperativaFare,
    Frequency,
    Locality,
    Route,
    Trip,
    User,
    UserRole,
)
from src.models.user import DocumentType
from src.repositories.user_repository import UserRepository
from src.schemas.trip_schemas import TripGenerateRequest
from src.services.trip_generation_service import TripGenerationService


def _seed_gen_scenario(db_session):
    coop = Cooperativa(name="Coop Loja", ruc="1104609829001", is_active=True)
    l1 = Locality(name="Loja", is_active=True)
    l2 = Locality(name="Quito", is_active=True)
    l3 = Locality(name="Cuenca", is_active=True)
    db_session.add_all([coop, l1, l2, l3])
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
    UserRepository(db_session).create(admin)

    r_ok = Route(
        cooperativa_id=coop.id,
        origin_id=l1.id,
        destination_id=l2.id,
        name="Loja - Quito",
        distance_km=Decimal("640.00"),
        estimated_time_minutes=600,
        current_price=Decimal("22.00"),
        is_active=True,
    )
    r_inactive = Route(
        cooperativa_id=coop.id,
        origin_id=l1.id,
        destination_id=l3.id,
        name="Loja - Cuenca",
        distance_km=Decimal("210.00"),
        estimated_time_minutes=240,
        current_price=Decimal("8.50"),
        is_active=False,
    )
    r_no_price = Route(
        cooperativa_id=coop.id,
        origin_id=l3.id,
        destination_id=l1.id,
        name="Cuenca - Loja",
        distance_km=Decimal("210.00"),
        estimated_time_minutes=240,
        current_price=None,
        is_active=True,
    )
    db_session.add_all([r_ok, r_inactive, r_no_price])
    db_session.commit()
    return coop, admin, r_ok, r_inactive, r_no_price


def test_idempotency_shared_border_cancelled_and_normal_vip_coexist(db_session):
    coop, admin, r_ok, _, _ = _seed_gen_scenario(db_session)
    fixed_now = combine_local(date(2026, 12, 10), time(6, 0))

    f1 = Frequency(
        cooperativa_id=coop.id,
        route_id=r_ok.id,
        mode=FrequencyMode.INTERVALO.value,
        start_time=time(8, 0),
        end_time=time(9, 0),
        interval_minutes=60,
        weekdays_mask=weekdays_to_mask([1, 2, 3, 4, 5, 6, 7]),
        valid_from=date(2026, 12, 11),
        service_category=ServiceCategory.NORMAL.value,
        is_active=True,
    )
    f2 = Frequency(
        cooperativa_id=coop.id,
        route_id=r_ok.id,
        mode=FrequencyMode.INTERVALO.value,
        start_time=time(9, 0),
        end_time=time(10, 0),
        interval_minutes=60,
        weekdays_mask=weekdays_to_mask([1, 2, 3, 4, 5, 6, 7]),
        valid_from=date(2026, 12, 11),
        service_category=ServiceCategory.NORMAL.value,
        is_active=True,
    )
    fare_vip = CooperativaFare(
        cooperativa_id=coop.id,
        name="Recargo VIP",
        adjustment_type="RECARGO",
        percentage=Decimal("15.00"),
        requires_verification=False,
        is_active=True,
    )
    db_session.add(fare_vip)
    db_session.flush()

    f_vip = Frequency(
        cooperativa_id=coop.id,
        route_id=r_ok.id,
        mode=FrequencyMode.HORA_FIJA.value,
        departure_time=time(9, 0),
        weekdays_mask=weekdays_to_mask([1, 2, 3, 4, 5, 6, 7]),
        valid_from=date(2026, 12, 11),
        service_category=ServiceCategory.VIP.value,
        surcharge_fare_id=fare_vip.id,
        is_active=True,
    )
    db_session.add_all([f1, f2, f_vip])
    db_session.commit()

    svc = TripGenerationService(db_session, now_provider=lambda: fixed_now)

    # First run for 1 day (Dec 11):
    # f1 creates 08:00 & 09:00 NORMAL; f2 skips 09:00 (shared border!) & creates 10:00 NORMAL;
    # f_vip creates 09:00 VIP -> total 4 created, 1 skipped!
    summary1 = svc.generate_trips(
        TripGenerateRequest(
            frequency_ids=[f1.id, f2.id, f_vip.id],
            start_date=date(2026, 12, 11),
            days_count=1,
        ),
        admin,
    )
    assert summary1.created_count == 4
    assert summary1.skipped_count == 1
    assert summary1.skipped_by_reason[SKIP_YA_EXISTE] == 1

    # Second run with identical range -> 0 created, 5 skipped
    summary2 = svc.generate_trips(
        TripGenerateRequest(
            frequency_ids=[f1.id, f2.id, f_vip.id],
            start_date=date(2026, 12, 11),
            days_count=1,
        ),
        admin,
    )
    assert summary2.created_count == 0
    assert summary2.skipped_count == 5

    # Cancel the 09:00 NORMAL trip, then re-run ONLY f2 (09:00-10:00):
    # f2 MUST NOT regenerate 09:00 NORMAL even though it was cancelled!
    slot_0900 = combine_local(date(2026, 12, 11), time(9, 0))
    t_0900 = (
        db_session.query(Trip)
        .filter(
            Trip.scheduled_at == slot_0900,
            Trip.service_category == ServiceCategory.NORMAL.value,
        )
        .first()
    )
    assert t_0900 is not None
    t_0900.status = TripStatus.CANCELADO.value
    db_session.commit()

    summary3 = svc.generate_trips(
        TripGenerateRequest(
            frequency_ids=[f2.id],
            start_date=date(2026, 12, 11),
            days_count=1,
        ),
        admin,
    )
    assert summary3.created_count == 0
    assert summary3.skipped_by_reason[SKIP_YA_EXISTE] == 2


def test_partial_rejection_unexpected_error_isolation_and_ceiling(db_session):
    coop, admin, r_ok, r_inactive, r_no_price = _seed_gen_scenario(db_session)
    fixed_now = combine_local(date(2026, 12, 10), time(6, 0))

    f_ok = Frequency(
        cooperativa_id=coop.id,
        route_id=r_ok.id,
        mode=FrequencyMode.INTERVALO.value,
        start_time=time(5, 0),
        end_time=time(21, 0),
        interval_minutes=15,
        weekdays_mask=127,
        valid_from=date(2026, 12, 11),
        service_category=ServiceCategory.NORMAL.value,
        is_active=True,
    )
    fare_vip = CooperativaFare(
        cooperativa_id=coop.id,
        name="Recargo VIP 2",
        adjustment_type="RECARGO",
        percentage=Decimal("15.00"),
        requires_verification=False,
        is_active=True,
    )
    db_session.add(fare_vip)
    db_session.flush()

    f_ok_vip = Frequency(
        cooperativa_id=coop.id,
        route_id=r_ok.id,
        mode=FrequencyMode.INTERVALO.value,
        start_time=time(5, 0),
        end_time=time(21, 0),
        interval_minutes=15,
        weekdays_mask=127,
        valid_from=date(2026, 12, 11),
        service_category=ServiceCategory.VIP.value,
        surcharge_fare_id=fare_vip.id,
        is_active=True,
    )
    f_inact = Frequency(
        cooperativa_id=coop.id,
        route_id=r_inactive.id,
        mode=FrequencyMode.HORA_FIJA.value,
        departure_time=time(8, 0),
        weekdays_mask=127,
        valid_from=date(2026, 12, 11),
        is_active=True,
    )
    f_nopr = Frequency(
        cooperativa_id=coop.id,
        route_id=r_no_price.id,
        mode=FrequencyMode.HORA_FIJA.value,
        departure_time=time(9, 0),
        weekdays_mask=127,
        valid_from=date(2026, 12, 11),
        is_active=True,
    )
    db_session.add_all([f_ok, f_ok_vip, f_inact, f_nopr])
    db_session.commit()

    # Ceiling check: 65 * 2 * 20 days = 2600 > 2000 -> rejected before inserting anything
    svc_ceiling = TripGenerationService(db_session, now_provider=lambda: fixed_now)
    with pytest.raises(HTTPException) as ceil_exc:
        svc_ceiling.generate_trips(
            TripGenerateRequest(
                frequency_ids=[f_ok.id, f_ok_vip.id],
                start_date=date(2026, 12, 11),
                days_count=20,
            ),
            admin,
        )
    assert ceil_exc.value.status_code == 422
    assert db_session.query(Trip).count() == 0

    # Partial failure + isolated unexpected error on f_ok_vip:
    # f_ok succeeds (65 trips), f_ok_vip raises RuntimeError -> isolated as ERROR_INESPERADO,
    # f_inact -> RUTA_INACTIVA, f_nopr -> RUTA_SIN_PRECIO
    def _boom_on_vip(freq: Frequency) -> None:
        if freq.id == f_ok_vip.id:
            raise RuntimeError("Simulated DB glitch")

    svc_partial = TripGenerationService(
        db_session,
        now_provider=lambda: fixed_now,
        before_frequency_insert_hook=_boom_on_vip,
    )
    summary = svc_partial.generate_trips(
        TripGenerateRequest(
            frequency_ids=[f_ok.id, f_ok_vip.id, f_inact.id, f_nopr.id],
            start_date=date(2026, 12, 11),
            days_count=1,
        ),
        admin,
    )
    assert summary.created_count == 65
    assert summary.rejected_count == 3
    codes = {r.reason_code for r in summary.rejected_items}
    assert codes == {
        REJECT_ERROR_INESPERADO,
        REJECT_RUTA_INACTIVA,
        REJECT_RUTA_SIN_PRECIO,
    }
    assert db_session.query(Trip).count() == 65
