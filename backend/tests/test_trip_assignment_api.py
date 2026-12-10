from datetime import timedelta
from decimal import Decimal

from src.core.buses import BUS_STATUS_EN_REPOSO, BUS_STATUS_EN_SERVICIO
from src.core.datetime_utils import ecuador_today
from src.core.security import create_access_token, hash_password
from src.models import Cooperativa, Locality, Route, User, UserRole
from src.models.user import DocumentType
from src.repositories.user_repository import UserRepository
from tests.test_trip_assignment import _create_bus_with_seats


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


def test_trip_assignment_api_403_422_and_continuity_confirmation(client, db_session):
    coop_a = Cooperativa(name="Coop Loja", ruc="1104609829001", is_active=True)
    coop_b = Cooperativa(name="Coop Sur", ruc="0928923075001", is_active=True)
    l1 = Locality(name="Loja", is_active=True)
    l2 = Locality(name="Cuenca", is_active=True)
    db_session.add_all([coop_a, coop_b, l1, l2])
    db_session.flush()

    r_a = Route(
        cooperativa_id=coop_a.id,
        origin_id=l1.id,
        destination_id=l2.id,
        name="Loja - Cuenca",
        distance_km=Decimal("210.00"),
        estimated_time_minutes=120,
        current_price=Decimal("8.50"),
        is_active=True,
    )
    db_session.add(r_a)
    db_session.flush()

    bus_a = _create_bus_with_seats(db_session, coop_a.id, 1, "LAA-1001", 40, BUS_STATUS_EN_SERVICIO)
    bus_reposo = _create_bus_with_seats(db_session, coop_a.id, 2, "LAA-1002", 40, BUS_STATUS_EN_REPOSO)
    bus_b = _create_bus_with_seats(db_session, coop_b.id, 1, "PBA-2001", 40, BUS_STATUS_EN_SERVICIO)
    db_session.commit()

    admin_a = _make_user(
        db_session,
        "admin.a@coop.ec",
        "1104609829",
        [UserRole.ADMIN_COOPERATIVA, UserRole.PASAJERO],
        coop_id=coop_a.id,
    )

    tomorrow = ecuador_today() + timedelta(days=1)
    t1 = client.post(
        "/api/v1/turnos/extra",
        json={
            "route_id": r_a.id,
            "departure_at": f"{tomorrow.isoformat()}T08:00",
            "reason": "Turno 1",
        },
        headers=_auth(admin_a),
    ).json()
    t2 = client.post(
        "/api/v1/turnos/extra",
        json={
            "route_id": r_a.id,
            "departure_at": f"{tomorrow.isoformat()}T11:00",
            "reason": "Turno 2 con alerta continuidad",
        },
        headers=_auth(admin_a),
    ).json()

    # Bus from other coop -> 403
    assert (
        client.post(
            f"/api/v1/turnos/{t1['id']}/asignar-bus",
            json={"bus_id": bus_b.id},
            headers=_auth(admin_a),
        ).status_code
        == 403
    )

    # Bus EN_SERVICIO on EXTRA -> 422 (EXTRA only accepts EN_REPOSO)
    assert (
        client.post(
            f"/api/v1/turnos/{t1['id']}/asignar-bus",
            json={"bus_id": bus_a.id},
            headers=_auth(admin_a),
        ).status_code
        == 422
    )

    # Assign bus_reposo to t1 (08:00-10:00 Loja->Cuenca) -> 200
    assert (
        client.post(
            f"/api/v1/turnos/{t1['id']}/asignar-bus",
            json={"bus_id": bus_reposo.id},
            headers=_auth(admin_a),
        ).status_code
        == 200
    )

    # Assigning bus_reposo to t2 (11:00 Loja->Cuenca) without acknowledge_continuity_warning -> 422; with it -> 200!
    assert (
        client.post(
            f"/api/v1/turnos/{t2['id']}/asignar-bus",
            json={"bus_id": bus_reposo.id, "acknowledge_continuity_warning": False},
            headers=_auth(admin_a),
        ).status_code
        == 422
    )
    r_ok = client.post(
        f"/api/v1/turnos/{t2['id']}/asignar-bus",
        json={"bus_id": bus_reposo.id, "acknowledge_continuity_warning": True},
        headers=_auth(admin_a),
    )
    assert r_ok.status_code == 200
    assert len(r_ok.json()["continuity_warnings"]) == 1
