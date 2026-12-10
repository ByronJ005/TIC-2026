from datetime import timedelta
from decimal import Decimal

from src.core.datetime_utils import ecuador_today
from src.core.security import create_access_token, hash_password
from src.models import Cooperativa, Locality, Route, User, UserRole
from src.models.user import DocumentType
from src.repositories.user_repository import UserRepository


def _auth(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


def _make_user(db, email: str, doc: str, roles: list[UserRole], coop_id: int | None = None) -> User:
    u = User(
        document_type=DocumentType.CEDULA,
        document_number=doc,
        first_name="Usuario",
        last_name="Test",
        email=email,
        hashed_password=hash_password("Pass1234!"),
        cooperativa_id=coop_id,
        is_active=True,
    )
    u.roles = roles
    return UserRepository(db).create(u)


def test_trips_api_generation_extra_list_and_403_isolation(client, db_session):
    coop_a = Cooperativa(name="Coop Loja", ruc="1104609829001", is_active=True)
    coop_b = Cooperativa(name="Coop Sur", ruc="0928923075001", is_active=True)
    l1 = Locality(name="Loja", is_active=True)
    l2 = Locality(name="Quito", is_active=True)
    db_session.add_all([coop_a, coop_b, l1, l2])
    db_session.flush()

    route_a = Route(
        cooperativa_id=coop_a.id,
        origin_id=l1.id,
        destination_id=l2.id,
        name="Loja - Quito",
        distance_km=Decimal("640.00"),
        estimated_time_minutes=600,
        current_price=Decimal("22.00"),
        is_active=True,
    )
    db_session.add(route_a)
    db_session.commit()

    admin_a = _make_user(
        db_session,
        "admin.a@coop.ec",
        "1104609829",
        [UserRole.ADMIN_COOPERATIVA, UserRole.PASAJERO],
        coop_id=coop_a.id,
    )
    admin_b = _make_user(
        db_session,
        "admin.b@coop.ec",
        "0928923075",
        [UserRole.ADMIN_COOPERATIVA, UserRole.PASAJERO],
        coop_id=coop_b.id,
    )
    passenger_only = _make_user(
        db_session,
        "pass@mail.ec",
        "1710034065",
        [UserRole.PASAJERO],
    )

    tomorrow = ecuador_today() + timedelta(days=1)

    # Create frequency via API
    r_freq = client.post(
        "/api/v1/frecuencias",
        json={
            "route_id": route_a.id,
            "mode": "HORA_FIJA",
            "departure_time": "20:00",
            "weekdays": [1, 2, 3, 4, 5, 6, 7],
            "valid_from": tomorrow.isoformat(),
            "service_category": "NORMAL",
        },
        headers=_auth(admin_a),
    )
    assert r_freq.status_code == 201
    freq_id = r_freq.json()["id"]

    # Passenger cannot generate (403)
    assert (
        client.post(
            "/api/v1/turnos/generar",
            json={"frequency_ids": [freq_id], "start_date": tomorrow.isoformat(), "days_count": 3},
            headers=_auth(passenger_only),
        ).status_code
        == 403
    )

    # Invalid range > 30 rejected (422, CA-146)
    assert (
        client.post(
            "/api/v1/turnos/generar",
            json={"frequency_ids": [freq_id], "start_date": tomorrow.isoformat(), "days_count": 35},
            headers=_auth(admin_a),
        ).status_code
        == 422
    )

    # Generate 3 days (CA-145)
    r_gen = client.post(
        "/api/v1/turnos/generar",
        json={"frequency_ids": [freq_id], "start_date": tomorrow.isoformat(), "days_count": 3},
        headers=_auth(admin_a),
    )
    assert r_gen.status_code == 200
    assert r_gen.json()["created_count"] == 3
    first_trip_id = r_gen.json()["created_trip_ids"][0]

    # Create EXTRA trip (CA-148)
    r_extra = client.post(
        "/api/v1/turnos/extra",
        json={
            "route_id": route_a.id,
            "departure_at": f"{tomorrow.isoformat()}T22:00",
            "service_category": "NORMAL",
            "reason": "Viaje extra nocturno",
        },
        headers=_auth(admin_a),
    )
    assert r_extra.status_code == 201

    # List all generated + extra for tomorrow
    r_list = client.get(
        "/api/v1/turnos",
        params={"date_from": tomorrow.isoformat(), "date_to": tomorrow.isoformat()},
        headers=_auth(admin_a),
    )
    assert r_list.status_code == 200
    assert r_list.json()["total"] == 2

    # Other coop gets 403 trying to view or edit first_trip_id
    assert client.get(f"/api/v1/turnos/{first_trip_id}", headers=_auth(admin_b)).status_code == 403
    assert (
        client.put(
            f"/api/v1/turnos/{first_trip_id}",
            json={"service_category": "VIP"},
            headers=_auth(admin_b),
        ).status_code
        == 403
    )
