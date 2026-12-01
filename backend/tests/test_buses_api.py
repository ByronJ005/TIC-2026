import pytest

from src.core.permissions import CODE_COOPERATIVA_ASIGNADA_INACTIVA
from src.core.security import create_access_token, hash_password
from src.main import app
from src.models.audit_log import AuditLog
from src.models.cooperativa import Cooperativa
from src.models.user import DocumentType, User, UserRole
from src.repositories.user_repository import UserRepository
from src.services.bus_service import AUDIT_MODULE_BUSES
from src.services.trip_guard import get_trip_guard
from tests.test_bus_guard import FakeBusGuard


def _auth_header(user: User) -> dict[str, str]:
    token = create_access_token(user.id)
    return {"Authorization": f"Bearer {token}"}


def _make_user(
    db,
    email: str,
    doc: str,
    roles: list[UserRole],
    coop_id: int | None = None,
) -> User:
    user = User(
        document_type=DocumentType.CEDULA,
        document_number=doc,
        first_name="Usuario",
        last_name="Prueba",
        email=email,
        hashed_password=hash_password("Pass1234!"),
        cooperativa_id=coop_id,
        is_active=True,
    )
    user.roles = roles
    return UserRepository(db).create(user)


@pytest.fixture
def buses_api_scenario(db_session):
    coop_a = Cooperativa(name="Coop Loja", ruc="1104609829001", is_active=True)
    coop_b = Cooperativa(name="Coop Sur", ruc="0928923075001", is_active=True)
    db_session.add_all([coop_a, coop_b])
    db_session.commit()
    db_session.refresh(coop_a)
    db_session.refresh(coop_b)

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
    admin_general_only = _make_user(
        db_session,
        "general@terminal.ec",
        "1710034065",
        [UserRole.ADMIN_GENERAL, UserRole.PASAJERO],
        coop_id=None,
    )
    secretaria = _make_user(
        db_session,
        "sec@coop.ec",
        "1104680135",
        [UserRole.SECRETARIA_COOPERATIVA, UserRole.PASAJERO],
        coop_id=coop_a.id,
    )
    pasajero = _make_user(
        db_session,
        "pasajero@mail.ec",
        "1700123456",
        [UserRole.PASAJERO],
        coop_id=None,
    )
    combined_admin = _make_user(
        db_session,
        "combined@coop.ec",
        "0102030405",
        [UserRole.ADMIN_COOPERATIVA, UserRole.SECRETARIA_COOPERATIVA, UserRole.PASAJERO],
        coop_id=coop_a.id,
    )

    return {
        "coop_a": coop_a,
        "coop_b": coop_b,
        "admin_a": admin_a,
        "admin_b": admin_b,
        "admin_general_only": admin_general_only,
        "secretaria": secretaria,
        "pasajero": pasajero,
        "combined_admin": combined_admin,
    }


def test_role_restrictions_and_combined_role_access(client, db_session, buses_api_scenario):
    sc = buses_api_scenario

    # Unauthenticated -> 401
    assert client.get("/api/v1/buses").status_code == 401

    # ADMIN_GENERAL only, SECRETARIA, and PASAJERO -> HTTP 403
    for unauthorized in (sc["admin_general_only"], sc["secretaria"], sc["pasajero"]):
        res_get = client.get("/api/v1/buses", headers=_auth_header(unauthorized))
        assert res_get.status_code == 403

        res_post = client.post(
            "/api/v1/buses",
            headers=_auth_header(unauthorized),
            json={
                "bus_number": 1,
                "plate": "LAA-1001",
                "bus_type": "ESTANDAR",
                "seat_count": 40,
            },
        )
        assert res_post.status_code == 403

    # User with ADMIN_COOPERATIVA + other roles -> authorized
    res_combined = client.get("/api/v1/buses", headers=_auth_header(sc["combined_admin"]))
    assert res_combined.status_code == 200
    assert res_combined.json() == {"items": [], "total": 0, "cooperativa_is_active": True}


def test_cross_cooperative_isolation_and_deactivated_cooperative(
    client, db_session, buses_api_scenario
):
    sc = buses_api_scenario
    headers_a = _auth_header(sc["admin_a"])
    headers_b = _auth_header(sc["admin_b"])

    # Admin A creates a bus
    create_res = client.post(
        "/api/v1/buses",
        headers=headers_a,
        json={
            "bus_number": 10,
            "plate": "laa-1010",
            "bus_type": "ESTANDAR",
            "seat_count": 40,
            "brand": "Hino",
            "manufacture_year": 2022,
        },
    )
    assert create_res.status_code == 201
    bus_id = create_res.json()["id"]

    # Admin B (other cooperative) gets HTTP 403 on all endpoints for Bus A
    assert client.get(f"/api/v1/buses/{bus_id}", headers=headers_b).status_code == 403
    assert client.get(f"/api/v1/buses/{bus_id}/asientos", headers=headers_b).status_code == 403
    assert (
        client.get(f"/api/v1/buses/{bus_id}/impacto-desactivacion", headers=headers_b).status_code
        == 403
    )
    assert (
        client.put(
            f"/api/v1/buses/{bus_id}",
            headers=headers_b,
            json={"bus_number": 10, "plate": "LAA-1010"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/buses/{bus_id}/estado",
            headers=headers_b,
            json={"status": "EN_REPOSO"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/buses/{bus_id}/asientos/1",
            headers=headers_b,
            json={"is_active": False},
        ).status_code
        == 403
    )

    # Admin B listing own buses sees empty list (never Bus A)
    list_b = client.get("/api/v1/buses", headers=headers_b)
    assert list_b.status_code == 200
    assert list_b.json()["total"] == 0

    # Deactivate Coop A -> Admin A can still read own buses & seats, but all writes return 403
    sc["coop_a"].is_active = False
    db_session.commit()

    read_list = client.get("/api/v1/buses", headers=headers_a)
    assert read_list.status_code == 200
    assert read_list.json()["total"] == 1
    assert read_list.json()["cooperativa_is_active"] is False

    read_seats = client.get(f"/api/v1/buses/{bus_id}/asientos", headers=headers_a)
    assert read_seats.status_code == 200
    assert len(read_seats.json()["seats"]) == 40

    write_create = client.post(
        "/api/v1/buses",
        headers=headers_a,
        json={"bus_number": 11, "plate": "LAA-1011", "bus_type": "ESTANDAR", "seat_count": 40},
    )
    assert write_create.status_code == 403
    assert write_create.json()["detail"]["code"] == CODE_COOPERATIVA_ASIGNADA_INACTIVA

    write_batch = client.post(
        "/api/v1/buses/lote",
        headers=headers_a,
        json={
            "items": [
                {"bus_number": 12, "plate": "LAA-1012", "bus_type": "ESTANDAR", "seat_count": 40}
            ]
        },
    )
    assert write_batch.status_code == 403

    write_seat = client.patch(
        f"/api/v1/buses/{bus_id}/asientos/1",
        headers=headers_a,
        json={"is_active": False},
    )
    assert write_seat.status_code == 403


def test_full_api_lifecycle_batch_filters_status_seats_and_validation_audit(
    client, db_session, buses_api_scenario
):
    sc = buses_api_scenario
    headers_a = _auth_header(sc["admin_a"])

    # Invalid create payload -> 422 and audited under module BUSES as REJECTED
    bad_res = client.post(
        "/api/v1/buses",
        headers=headers_a,
        json={
            "bus_number": 1,
            "plate": "BADPLATE",
            "bus_type": "ESTANDAR",
            "seat_count": 40,
        },
    )
    assert bad_res.status_code == 422
    rejected_logs = (
        db_session.query(AuditLog)
        .filter(AuditLog.module == AUDIT_MODULE_BUSES, AuditLog.result == "REJECTED")
        .all()
    )
    assert len(rejected_logs) == 1

    # Batch create 2 buses
    batch_res = client.post(
        "/api/v1/buses/lote",
        headers=headers_a,
        json={
            "initial_bus_number": 100,
            "items": [
                {
                    "bus_number": 100,
                    "plate": "pba-1000",
                    "bus_type": "ESTANDAR",
                    "seat_count": 32,
                    "brand": "Hino",
                    "manufacture_year": 2021,
                },
                {
                    "bus_number": 101,
                    "plate": "pba-1001",
                    "bus_type": "DOBLE_PISO",
                    "seat_count": 52,
                    "first_floor_seat_count": 16,
                    "brand": "Mercedes-Benz",
                    "manufacture_year": 2024,
                },
            ],
        },
    )
    assert batch_res.status_code == 201
    assert batch_res.json()["created_count"] == 2
    bus_100 = batch_res.json()["items"][0]
    bus_101 = batch_res.json()["items"][1]

    # Search and filter
    filtered = client.get(
        "/api/v1/buses",
        headers=headers_a,
        params={"bus_type": "DOBLE_PISO", "search": "1001"},
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["id"] == bus_101["id"]

    # Deactivation impact check (with injected FakeBusGuard)
    app.dependency_overrides[get_trip_guard] = lambda: FakeBusGuard(
        future_trips=2, affected_reservations=9
    )
    try:
        impact = client.get(
            f"/api/v1/buses/{bus_100['id']}/impacto-desactivacion",
            headers=headers_a,
        )
        assert impact.status_code == 200
        assert impact.json() == {
            "bus_id": bus_100["id"],
            "can_deactivate": True,
            "has_in_progress_trip": False,
            "future_trips_count": 2,
            "affected_reservations_count": 9,
        }
    finally:
        app.dependency_overrides.pop(get_trip_guard, None)

    # Change status to INACTIVO, edit while INACTIVO, and reactivate to EN_REPOSO
    deact = client.patch(
        f"/api/v1/buses/{bus_100['id']}/estado",
        headers=headers_a,
        json={"status": "INACTIVO"},
    )
    assert deact.status_code == 200
    assert deact.json()["status"] == "INACTIVO"

    edited = client.put(
        f"/api/v1/buses/{bus_100['id']}",
        headers=headers_a,
        json={
            "bus_number": 100,
            "plate": "PBA-1000",
            "brand": "Hino AK",
            "manufacture_year": 2022,
            "bus_type": "ESTANDAR",
            "seat_count": 30,
        },
    )
    assert edited.status_code == 200
    assert edited.json()["status"] == "INACTIVO"
    assert edited.json()["seat_count"] == 30

    react = client.patch(
        f"/api/v1/buses/{bus_100['id']}/estado",
        headers=headers_a,
        json={"status": "EN_REPOSO"},
    )
    assert react.status_code == 200
    assert react.json()["status"] == "EN_REPOSO"

    # Toggle seat status via API
    seat_off = client.patch(
        f"/api/v1/buses/{bus_100['id']}/asientos/5",
        headers=headers_a,
        json={"is_active": False},
    )
    assert seat_off.status_code == 200
    assert seat_off.json()["is_active"] is False

    seat_map = client.get(f"/api/v1/buses/{bus_100['id']}/asientos", headers=headers_a)
    assert seat_map.status_code == 200
    assert seat_map.json()["active_seats_count"] == 29
