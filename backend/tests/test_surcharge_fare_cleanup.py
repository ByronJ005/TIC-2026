from datetime import timedelta
from decimal import Decimal

from src.core.datetime_utils import compute_estimated_arrival, ecuador_today, utc_now
from src.core.security import hash_password
from src.core.trips import FrequencyMode, ServiceCategory, TripStatus, TripType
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
from src.schemas.pricing_schemas import CooperativaFareStatusUpdate
from src.schemas.trip_schemas import TripGenerateRequest
from src.services.cooperativa_fare_service import CooperativaFareService
from src.services.trip_generation_service import TripGenerationService


def test_deactivating_surcharge_fare_cleans_active_frequencies_and_future_trips(db_session):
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
        estimated_time_minutes=600,
        current_price=Decimal("22.00"),
        is_active=True,
    )
    fare_vip = CooperativaFare(
        cooperativa_id=coop.id,
        name="Servicio VIP",
        adjustment_type="RECARGO",
        percentage=Decimal("25.00"),
        is_active=True,
    )
    db_session.add_all([route, fare_vip])
    db_session.flush()

    real_now = utc_now()
    tomorrow = ecuador_today() + timedelta(days=1)
    freq = Frequency(
        cooperativa_id=coop.id,
        route_id=route.id,
        mode=FrequencyMode.HORA_FIJA.value,
        departure_time=real_now.time().replace(hour=20, minute=0, second=0, microsecond=0),
        weekdays_mask=127,
        valid_from=tomorrow,
        service_category=ServiceCategory.VIP.value,
        surcharge_fare_id=fare_vip.id,
        is_active=True,
    )
    dep_future = real_now + timedelta(days=2)
    dep_past = real_now - timedelta(days=2)

    t_future = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        departure_at=dep_future,
        scheduled_at=dep_future,
        estimated_arrival_at=compute_estimated_arrival(dep_future, 600),
        trip_type=TripType.EXTRA.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.VIP.value,
        surcharge_fare_id=fare_vip.id,
        reason="Futuro con recargo",
    )
    t_past_completed = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        departure_at=dep_past,
        scheduled_at=dep_past,
        estimated_arrival_at=compute_estimated_arrival(dep_past, 600),
        trip_type=TripType.EXTRA.value,
        status=TripStatus.FINALIZADO.value,
        service_category=ServiceCategory.VIP.value,
        surcharge_fare_id=fare_vip.id,
        reason="Pasado ya emitido",
    )
    db_session.add_all([freq, t_future, t_past_completed])
    db_session.commit()

    # Deactivate RECARGO fare -> cleans freq & t_future, preserves t_past_completed
    fare_svc = CooperativaFareService(db_session)
    resp = fare_svc.update_fare_status(
        coop.id,
        fare_vip.id,
        CooperativaFareStatusUpdate(is_active=False),
        admin,
    )
    assert resp.is_active is False
    assert resp.cleared_frequencies_count == 1
    assert resp.cleared_trips_count == 1

    db_session.refresh(freq)
    db_session.refresh(t_future)
    db_session.refresh(t_past_completed)
    assert freq.surcharge_fare_id is None
    assert t_future.surcharge_fare_id is None
    assert t_past_completed.surcharge_fare_id == fare_vip.id

    # VIP frequency without surcharge is now rejected by generator until operator assigns a new active surcharge
    gen_summary = TripGenerationService(db_session).generate_trips(
        TripGenerateRequest(
            frequency_ids=[freq.id],
            start_date=tomorrow,
            days_count=1,
        ),
        admin,
    )
    assert gen_summary.created_count == 0
    assert gen_summary.rejected_count == 1
    assert gen_summary.rejected_items[0].reason_code == "TARIFA_RECARGO_INVALIDA"
