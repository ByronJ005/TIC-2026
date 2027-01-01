from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest

from src.core.rate_limiter import reservation_rate_limiter
from src.core.seat_events import seat_event_broker
from src.core.security import create_access_token, hash_password
from src.core.trips import ServiceCategory, TripSeatStatus, TripStatus, TripType
from src.models.bus import Bus, BusStatus, BusType
from src.models.cooperativa import Cooperativa
from src.models.locality import Locality
from src.models.notification import Notification
from src.models.pricing import CooperativaFare, NationalFare
from src.models.reservation import Reservation
from src.models.route import Route
from src.models.trip import Trip, TripSeat
from src.models.user import DocumentType, User, UserRole
from src.services.reservation_service import ReservationService


@pytest.fixture(autouse=True)
def reset_singletons():
    reservation_rate_limiter.reset()
    seat_event_broker.clear()
    yield
    reservation_rate_limiter.reset()
    seat_event_broker.clear()


def _auth_header(user: User) -> dict[str, str]:
    token = create_access_token(user.id)
    return {"Authorization": f"Bearer {token}"}


def _seed_booking_fixture(db_session, *, route_price: Decimal | None = Decimal("9.55")):
    coop = Cooperativa(
        name="Cooperativa Loja Internacional",
        ruc="1190000001001",
        address="Av. 8 de Diciembre",
        phone="072570001",
        is_active=True,
    )
    other_coop = Cooperativa(
        name="Cooperativa Viajeros",
        ruc="1190000002001",
        address="Terminal Terrestre",
        phone="072570002",
        is_active=True,
    )
    db_session.add_all([coop, other_coop])
    db_session.flush()

    origin = Locality(name="Loja", is_active=True)
    destination = Locality(name="Cuenca", is_active=True)
    db_session.add_all([origin, destination])
    db_session.flush()

    route = Route(
        name="Loja - Cuenca",
        origin_id=origin.id,
        destination_id=destination.id,
        distance_km=Decimal("210.00"),
        estimated_time_minutes=210,
        current_price=route_price,
        cooperativa_id=coop.id,
        is_active=True,
        is_suspended=False,
    )
    db_session.add(route)
    db_session.flush()

    bus = Bus(
        cooperativa_id=coop.id,
        bus_number=14,
        plate="LBA-1400",
        bus_type=BusType.ESTANDAR.value,
        brand="Hino",
        seat_count=40,
        first_floor_seat_count=None,
        status=BusStatus.EN_SERVICIO.value,
    )
    db_session.add(bus)
    db_session.flush()

    national_fare = NationalFare(
        code="TERCERA_EDAD",
        name="Tercera Edad",
        discount_percentage=Decimal("50.00"),
        legal_basis="Ley Orgánica de las Personas Adultas Mayores",
        display_order=1,
    )
    coop_discount = CooperativaFare(
        cooperativa_id=coop.id,
        name="Convenio Universitario",
        adjustment_type="DESCUENTO",
        percentage=Decimal("15.00"),
        requires_verification=True,
        conditions="Presentar carné estudiantil vigente",
        is_active=True,
    )
    coop_surcharge = CooperativaFare(
        cooperativa_id=coop.id,
        name="Servicio VIP",
        adjustment_type="RECARGO",
        percentage=Decimal("20.00"),
        requires_verification=False,
        is_active=True,
    )
    coop_inactive = CooperativaFare(
        cooperativa_id=coop.id,
        name="Promo Inactiva",
        adjustment_type="DESCUENTO",
        percentage=Decimal("10.00"),
        requires_verification=False,
        is_active=False,
    )
    db_session.add_all([national_fare, coop_discount, coop_surcharge, coop_inactive])
    db_session.flush()

    now_utc = datetime.now(timezone.utc)
    departure_at = now_utc + timedelta(hours=3)
    estimated_arrival_at = departure_at + timedelta(minutes=210)

    trip = Trip(
        cooperativa_id=coop.id,
        route_id=route.id,
        bus_id=bus.id,
        departure_at=departure_at,
        scheduled_at=departure_at,
        estimated_arrival_at=estimated_arrival_at,
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    db_session.add(trip)
    db_session.flush()

    seats = [
        TripSeat(
            trip_id=trip.id,
            seat_number=n,
            floor=1,
            status=TripSeatStatus.DISPONIBLE.value,
        )
        for n in range(1, 13)
    ]
    db_session.add_all(seats)

    passenger_user = User(
        document_type=DocumentType.CEDULA,
        document_number="1104680135",
        first_name="Sofía",
        last_name="Jiménez",
        email="sofia@example.com",
        hashed_password=hash_password("Password123!"),
        phone="0991234567",
        is_active=True,
        roles=[UserRole.PASAJERO],
    )
    other_user = User(
        document_type=DocumentType.CEDULA,
        document_number="1710034065",
        first_name="Carlos",
        last_name="Mendoza",
        email="carlos@example.com",
        hashed_password=hash_password("Password123!"),
        phone="0987654321",
        is_active=True,
        cooperativa_id=other_coop.id,
        roles=[UserRole.PASAJERO, UserRole.ADMIN_COOPERATIVA],
    )
    db_session.add_all([passenger_user, other_user])
    db_session.commit()

    return {
        "coop": coop,
        "trip": trip,
        "national_fare": national_fare,
        "coop_discount": coop_discount,
        "coop_surcharge": coop_surcharge,
        "coop_inactive": coop_inactive,
        "user": passenger_user,
        "other_user": other_user,
    }


def test_get_trip_fares_excludes_surcharges_and_inactive(client, db_session):
    fx = _seed_booking_fixture(db_session)
    res = client.get(f"/api/v1/catalogo/turnos/{fx['trip'].id}/tarifas")
    assert res.status_code == 200
    body = res.json()
    assert Decimal(body["effective_price"]) == Decimal("9.55")
    names = [opt["name"] for opt in body["options"]]
    assert "Tarifa Regular" in names
    assert "Tercera Edad" in names
    assert "Convenio Universitario" in names
    assert "Servicio VIP" not in names
    assert "Promo Inactiva" not in names

    # Verify rounding upward to $0.05: 9.55 * 50% = 4.775 -> 4.80
    national_opt = next(o for o in body["options"] if o["name"] == "Tercera Edad")
    assert Decimal(national_opt["final_price"]) == Decimal("4.80")
    assert national_opt["requires_verification"] is True


def test_create_reservation_success_mixed_fares_and_in_app_notification(client, db_session):
    fx = _seed_booking_fixture(db_session)
    payload = {
        "trip_id": fx["trip"].id,
        "holder_email": "sofia@example.com",
        "holder_phone": "0991234567",
        "passengers": [
            {
                "seat_number": 1,
                "is_holder": True,
                "first_name": "Sofía",
                "last_name": "Jiménez",
                "document_type": "CEDULA",
                "document_number": "1104680135",
                "fare_source": "REGULAR",
            },
            {
                "seat_number": 2,
                "is_holder": False,
                "first_name": "Elena",
                "last_name": "Jiménez",
                "document_type": "PASAPORTE",
                "document_number": "EC123456",
                "fare_source": "NATIONAL",
                "fare_id": fx["national_fare"].id,
            },
            {
                "seat_number": 3,
                "is_holder": False,
                "first_name": "Mateo",
                "last_name": "Vega",
                "document_type": "CEDULA",
                "document_number": "1710034065",
                "fare_source": "COOPERATIVA",
                "fare_id": fx["coop_discount"].id,
            },
        ],
    }

    res = client.post(
        "/api/v1/reservas",
        json=payload,
        headers=_auth_header(fx["user"]),
    )
    assert res.status_code == 201
    body = res.json()
    assert body["code"].startswith("BY-")
    assert body["status"] == "RESERVADA"
    assert body["seat_count"] == 3
    assert body["requires_documentation_notice"] is True
    assert "tasas" in body["terminal_fee_notice"].lower()

    # 9.55 + 4.80 (50% off 9.55 rounded up to 0.05) + 8.15 (15% off 9.55 = 8.1175 -> 8.15) = 22.50
    assert Decimal(body["total_amount"]) == Decimal("22.50")

    # Verify seats updated in seat map
    seat_map = client.get(f"/api/v1/catalogo/turnos/{fx['trip'].id}/asientos").json()
    reserved_nums = [s["seat_number"] for s in seat_map["seats"] if s["status"] == "RESERVADO"]
    assert reserved_nums == [1, 2, 3]

    # Verify in-app notification created
    notifs = (
        db_session.query(Notification)
        .filter(Notification.user_id == fx["user"].id)
        .all()
    )
    assert len(notifs) == 1
    assert body["code"] in notifs[0].title


def test_create_reservation_validations_limit_phone_duplicate_doc(client, db_session):
    fx = _seed_booking_fixture(db_session)
    headers = _auth_header(fx["user"])

    # 1. Missing holder phone -> 422
    res_no_phone = client.post(
        "/api/v1/reservas",
        json={
            "trip_id": fx["trip"].id,
            "holder_email": "sofia@example.com",
            "holder_phone": "",
            "passengers": [
                {
                    "seat_number": 1,
                    "is_holder": True,
                    "first_name": "Sofía",
                    "last_name": "Jiménez",
                    "document_type": "CEDULA",
                    "document_number": "1104680135",
                    "fare_source": "REGULAR",
                }
            ],
        },
        headers=headers,
    )
    assert res_no_phone.status_code == 422

    # 2. Duplicate document in same reservation -> 422
    res_dup_doc = client.post(
        "/api/v1/reservas",
        json={
            "trip_id": fx["trip"].id,
            "holder_email": "sofia@example.com",
            "holder_phone": "0991234567",
            "passengers": [
                {
                    "seat_number": 1,
                    "is_holder": True,
                    "first_name": "Sofía",
                    "last_name": "Jiménez",
                    "document_type": "CEDULA",
                    "document_number": "1104680135",
                    "fare_source": "REGULAR",
                },
                {
                    "seat_number": 2,
                    "is_holder": False,
                    "first_name": "Sofía Dos",
                    "last_name": "Jiménez",
                    "document_type": "CEDULA",
                    "document_number": "1104680135",
                    "fare_source": "REGULAR",
                },
            ],
        },
        headers=headers,
    )
    assert res_dup_doc.status_code == 422

    # 3. Exceeding 6 seats -> 422
    too_many_passengers = [
        {
            "seat_number": idx + 1,
            "is_holder": idx == 0,
            "first_name": f"Pasajero",
            "last_name": "Prueba",
            "document_type": "PASAPORTE",
            "document_number": f"AB10000{idx}",
            "fare_source": "REGULAR",
        }
        for idx in range(7)
    ]
    res_limit = client.post(
        "/api/v1/reservas",
        json={
            "trip_id": fx["trip"].id,
            "holder_email": "sofia@example.com",
            "holder_phone": "0991234567",
            "passengers": too_many_passengers,
        },
        headers=headers,
    )
    assert res_limit.status_code == 422


def test_concurrency_conflict_returns_409_and_rate_limit_returns_429(client, db_session):
    fx = _seed_booking_fixture(db_session)

    # First user reserves seat 4
    first_res = client.post(
        "/api/v1/reservas",
        json={
            "trip_id": fx["trip"].id,
            "holder_email": "sofia@example.com",
            "holder_phone": "0991234567",
            "passengers": [
                {
                    "seat_number": 4,
                    "is_holder": True,
                    "first_name": "Sofía",
                    "last_name": "Jiménez",
                    "document_type": "CEDULA",
                    "document_number": "1104680135",
                    "fare_source": "REGULAR",
                }
            ],
        },
        headers=_auth_header(fx["user"]),
    )
    assert first_res.status_code == 201

    # Second user (with combined ADMIN_COOPERATIVA + PASAJERO roles from another coop)
    # tries to reserve seats 4 and 5 -> must fail atomically with 409 and NOT reserve seat 5
    conflict_res = client.post(
        "/api/v1/reservas",
        json={
            "trip_id": fx["trip"].id,
            "holder_email": "carlos@example.com",
            "holder_phone": "0987654321",
            "passengers": [
                {
                    "seat_number": 4,
                    "is_holder": True,
                    "first_name": "Carlos",
                    "last_name": "Mendoza",
                    "document_type": "CEDULA",
                    "document_number": "1710034065",
                    "fare_source": "REGULAR",
                },
                {
                    "seat_number": 5,
                    "is_holder": False,
                    "first_name": "Ana",
                    "last_name": "Mendoza",
                    "document_type": "PASAPORTE",
                    "document_number": "PA998877",
                    "fare_source": "REGULAR",
                },
            ],
        },
        headers=_auth_header(fx["other_user"]),
    )
    assert conflict_res.status_code == 409
    assert conflict_res.json()["detail"]["conflicting_seats"] == [4]

    # Verify seat 5 remained DISPONIBLE (no partial reservation)
    seat_5 = (
        db_session.query(TripSeat)
        .filter(TripSeat.trip_id == fx["trip"].id, TripSeat.seat_number == 5)
        .first()
    )
    assert seat_5.status == TripSeatStatus.DISPONIBLE.value

    # Rate limit check: default 5 attempts per 60s for other_user (1 already used above)
    for seat_num in (6, 7, 8, 9):
        ok_res = client.post(
            "/api/v1/reservas",
            json={
                "trip_id": fx["trip"].id,
                "holder_email": "carlos@example.com",
                "holder_phone": "0987654321",
                "passengers": [
                    {
                        "seat_number": seat_num,
                        "is_holder": True,
                        "first_name": "Carlos",
                        "last_name": "Mendoza",
                        "document_type": "CEDULA",
                        "document_number": "1710034065",
                        "fare_source": "REGULAR",
                    }
                ],
            },
            headers=_auth_header(fx["other_user"]),
        )
        assert ok_res.status_code == 201

    # 6th attempt within window -> 429
    throttled = client.post(
        "/api/v1/reservas",
        json={
            "trip_id": fx["trip"].id,
            "holder_email": "carlos@example.com",
            "holder_phone": "0987654321",
            "passengers": [
                {
                    "seat_number": 10,
                    "is_holder": True,
                    "first_name": "Carlos",
                    "last_name": "Mendoza",
                    "document_type": "CEDULA",
                    "document_number": "1710034065",
                    "fare_source": "REGULAR",
                }
            ],
        },
        headers=_auth_header(fx["other_user"]),
    )
    assert throttled.status_code == 429
    assert "Retry-After" in throttled.headers


def test_history_privacy_and_automatic_expiration_frees_seats(client, db_session):
    fx = _seed_booking_fixture(db_session)

    created = client.post(
        "/api/v1/reservas",
        json={
            "trip_id": fx["trip"].id,
            "holder_email": "sofia@example.com",
            "holder_phone": "0991234567",
            "passengers": [
                {
                    "seat_number": 2,
                    "is_holder": True,
                    "first_name": "Sofía",
                    "last_name": "Jiménez",
                    "document_type": "CEDULA",
                    "document_number": "1104680135",
                    "fare_source": "REGULAR",
                }
            ],
        },
        headers=_auth_header(fx["user"]),
    )
    assert created.status_code == 201
    reservation_id = created.json()["id"]

    # Privacy: other_user sees 0 reservations and gets 404 on Sofia's reservation
    other_hist = client.get("/api/v1/reservas/mias", headers=_auth_header(fx["other_user"]))
    assert other_hist.status_code == 200
    assert other_hist.json()["total"] == 0
    assert (
        client.get(
            f"/api/v1/reservas/{reservation_id}",
            headers=_auth_header(fx["other_user"]),
        ).status_code
        == 404
    )

    # Simulate payment deadline elapsed
    res_model = db_session.query(Reservation).filter(Reservation.id == reservation_id).first()
    res_model.payment_closes_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()

    # On-demand expiration triggered when querying seat map -> seat 2 returns to DISPONIBLE
    seat_map = client.get(f"/api/v1/catalogo/turnos/{fx['trip'].id}/asientos").json()
    seat_2 = next(s for s in seat_map["seats"] if s["seat_number"] == 2)
    assert seat_2["status"] == "DISPONIBLE"

    # History shows EXPIRADA and expiration notification was created
    my_hist = client.get("/api/v1/reservas/mias", headers=_auth_header(fx["user"])).json()
    assert my_hist["total"] == 1
    assert my_hist["items"][0]["status"] == "EXPIRADA"
    assert my_hist["items"][0]["expired_at"] is not None

    notifs = (
        db_session.query(Notification)
        .filter(Notification.user_id == fx["user"].id)
        .all()
    )
    assert any("expirada" in n.title.lower() for n in notifs)

    # Idempotency: running expiration again returns 0
    assert ReservationService(db_session).expire_overdue_reservations() == 0


def test_defensive_block_when_trip_has_no_price_and_auth_required(client, db_session):
    fx = _seed_booking_fixture(db_session, route_price=None)

    payload = {
        "trip_id": fx["trip"].id,
        "holder_email": "sofia@example.com",
        "holder_phone": "0991234567",
        "passengers": [
            {
                "seat_number": 1,
                "is_holder": True,
                "first_name": "Sofía",
                "last_name": "Jiménez",
                "document_type": "CEDULA",
                "document_number": "1104680135",
                "fare_source": "REGULAR",
            }
        ],
    }

    # Unauthenticated -> 401
    assert client.post("/api/v1/reservas", json=payload).status_code == 401

    # Authenticated but trip without price -> 422
    res = client.post("/api/v1/reservas", json=payload, headers=_auth_header(fx["user"]))
    assert res.status_code == 422
