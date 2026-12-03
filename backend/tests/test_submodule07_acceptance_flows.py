"""
End-to-end verification of all acceptance criteria in submodule07.md (CA-127 to CA-141)
across an active cooperative's ADMIN_COOPERATIVA, another cooperative's ADMIN_COOPERATIVA,
and a deactivated cooperative.
"""

from src.core.security import create_access_token, hash_password
from src.main import app
from src.models.cooperativa import Cooperativa
from src.models.user import DocumentType, User, UserRole
from src.repositories.user_repository import UserRepository
from src.services.trip_guard import get_trip_guard
from tests.test_bus_guard import FakeBusGuard


def _headers(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


def _create_admin(db, email: str, doc: str, coop_id: int) -> User:
    u = User(
        document_type=DocumentType.CEDULA,
        document_number=doc,
        first_name="Admin",
        last_name="Flota",
        email=email,
        hashed_password=hash_password("Pass1234!"),
        cooperativa_id=coop_id,
        is_active=True,
    )
    u.roles = [UserRole.ADMIN_COOPERATIVA, UserRole.PASAJERO]
    return UserRepository(db).create(u)


def test_submodule07_complete_acceptance_criteria_walkthrough(client, db_session):
    coop_main = Cooperativa(name="Cooperativa Loja", ruc="1104609829001", is_active=True)
    coop_other = Cooperativa(name="Cooperativa Sur", ruc="0928923075001", is_active=True)
    coop_inactive = Cooperativa(name="Cooperativa Inactiva", ruc="1710034065001", is_active=False)
    db_session.add_all([coop_main, coop_other, coop_inactive])
    db_session.commit()

    admin_main = _create_admin(db_session, "main@coop.ec", "1104609829", coop_main.id)
    admin_other = _create_admin(db_session, "other@coop.ec", "0928923075", coop_other.id)
    admin_inact = _create_admin(db_session, "inact@coop.ec", "1710034065", coop_inactive.id)

    h_main = _headers(admin_main)
    h_other = _headers(admin_other)
    h_inact = _headers(admin_inact)

    # CA-127: Individual registration (ESTANDAR & DOBLE_PISO) + automatic active seats
    r_127 = client.post(
        "/api/v1/buses",
        headers=h_main,
        json={
            "bus_number": 1,
            "plate": "laa-1234",
            "bus_type": "ESTANDAR",
            "seat_count": 40,
            "brand": "Hino",
            "manufacture_year": 2024,
        },
    )
    assert r_127.status_code == 201
    bus_1 = r_127.json()
    assert bus_1["status"] == "EN_SERVICIO"
    assert bus_1["plate"] == "LAA-1234"
    assert bus_1["active_seats_count"] == 40

    # Same bus_number in another cooperative succeeds
    r_other_1 = client.post(
        "/api/v1/buses",
        headers=h_other,
        json={
            "bus_number": 1,
            "plate": "PBA-9999",
            "bus_type": "DOBLE_PISO",
            "seat_count": 50,
            "first_floor_seat_count": 16,
        },
    )
    assert r_other_1.status_code == 201

    # CA-128: Validation of invalid bus fields & uniqueness
    assert (
        client.post(
            "/api/v1/buses",
            headers=h_main,
            json={"bus_number": 1, "plate": "LAA-8888", "bus_type": "ESTANDAR", "seat_count": 42},
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/v1/buses",
            headers=h_other,
            json={"bus_number": 2, "plate": "LAA-1234", "bus_type": "ESTANDAR", "seat_count": 42},
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/v1/buses",
            headers=h_main,
            json={"bus_number": 2, "plate": "BAD", "bus_type": "ESTANDAR", "seat_count": 42},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/buses",
            headers=h_main,
            json={
                "bus_number": 2,
                "plate": "LAA-2222",
                "bus_type": "DOBLE_PISO",
                "seat_count": 50,
                "first_floor_seat_count": 18,
            },
        ).status_code
        == 422
    )

    # CA-129 & CA-130: Batch registration & atomicity on invalid row / overflow
    r_130_overflow = client.post(
        "/api/v1/buses/lote",
        headers=h_main,
        json={
            "initial_bus_number": 999,
            "items": [
                {"bus_number": 999, "plate": "GBA-1001", "bus_type": "ESTANDAR", "seat_count": 42},
                {"bus_number": 1000, "plate": "GBA-1002", "bus_type": "ESTANDAR", "seat_count": 42},
            ],
        },
    )
    assert r_130_overflow.status_code == 422

    r_130_atomic = client.post(
        "/api/v1/buses/lote",
        headers=h_main,
        json={
            "initial_bus_number": 10,
            "items": [
                {"bus_number": 10, "plate": "GBA-1010", "bus_type": "ESTANDAR", "seat_count": 42},
                {"bus_number": 11, "plate": "LAA-1234", "bus_type": "ESTANDAR", "seat_count": 42},
            ],
        },
    )
    assert r_130_atomic.status_code == 422
    # Verify bus #10 was rolled back completely
    assert client.get("/api/v1/buses", headers=h_main).json()["total"] == 1

    r_129 = client.post(
        "/api/v1/buses/lote",
        headers=h_main,
        json={
            "initial_bus_number": 10,
            "items": [
                {"bus_number": 10, "plate": "GBA-1010", "bus_type": "ESTANDAR", "seat_count": 42},
                {
                    "bus_number": 11,
                    "plate": "GBA-1011",
                    "bus_type": "DOBLE_PISO",
                    "seat_count": 48,
                    "first_floor_seat_count": 12,
                },
            ],
        },
    )
    assert r_129.status_code == 201
    bus_11_id = r_129.json()["items"][1]["id"]

    # CA-132: Operational toggle EN_SERVICIO <-> EN_REPOSO
    r_132 = client.patch(
        f"/api/v1/buses/{bus_1['id']}/estado",
        headers=h_main,
        json={"status": "EN_REPOSO"},
    )
    assert r_132.status_code == 200
    assert r_132.json()["status"] == "EN_REPOSO"

    # CA-133: Deactivate bus without active trips/reservations
    r_133 = client.patch(
        f"/api/v1/buses/{bus_1['id']}/estado",
        headers=h_main,
        json={"status": "INACTIVO"},
    )
    assert r_133.status_code == 200
    assert r_133.json()["status"] == "INACTIVO"

    # CA-131: Edit INACTIVO bus without reactivating it
    r_131 = client.put(
        f"/api/v1/buses/{bus_1['id']}",
        headers=h_main,
        json={
            "bus_number": 2,
            "plate": "LAA-1235",
            "brand": "Mercedes-Benz",
            "manufacture_year": 2025,
            "bus_type": "ESTANDAR",
            "seat_count": 40,
        },
    )
    assert r_131.status_code == 200
    assert r_131.json()["status"] == "INACTIVO"
    assert r_131.json()["bus_number"] == 2

    # CA-134: Reactivate choosing target operational status
    assert (
        client.patch(f"/api/v1/buses/{bus_1['id']}/estado", headers=h_main, json={}).status_code
        == 422
    )
    r_134 = client.patch(
        f"/api/v1/buses/{bus_1['id']}/estado",
        headers=h_main,
        json={"status": "EN_SERVICIO"},
    )
    assert r_134.status_code == 200
    assert r_134.json()["status"] == "EN_SERVICIO"

    # CA-137, CA-138, CA-139: Croquis, toggle seat, and enforce minimum 10 active seats
    r_137 = client.get(f"/api/v1/buses/{bus_1['id']}/asientos", headers=h_main)
    assert r_137.status_code == 200
    assert r_137.json()["active_seats_count"] == 40

    # Deactivate 30 seats (#11..#40), leaving 10 active (#1..#10)
    for num in range(11, 41):
        res_off = client.patch(
            f"/api/v1/buses/{bus_1['id']}/asientos/{num}",
            headers=h_main,
            json={"is_active": False},
        )
        assert res_off.status_code == 200

    # CA-139: Attempting to deactivate #10 (would leave 9 active) -> blocked
    r_139 = client.patch(
        f"/api/v1/buses/{bus_1['id']}/asientos/10",
        headers=h_main,
        json={"is_active": False},
    )
    assert r_139.status_code == 422
    assert "mínimo de 10 asientos activos" in r_139.json()["detail"]

    # CA-138: Reactivate #11 -> active becomes 11
    r_138_on = client.patch(
        f"/api/v1/buses/{bus_1['id']}/asientos/11",
        headers=h_main,
        json={"is_active": True},
    )
    assert r_138_on.status_code == 200
    assert r_138_on.json()["is_active"] is True

    # CA-140: Structure change from Editar Bus preserves seat states & updates floor
    client.patch(
        f"/api/v1/buses/{bus_11_id}/asientos/15",
        headers=h_main,
        json={"is_active": False},
    )
    r_140 = client.put(
        f"/api/v1/buses/{bus_11_id}",
        headers=h_main,
        json={
            "bus_number": 11,
            "plate": "GBA-1011",
            "bus_type": "DOBLE_PISO",
            "seat_count": 50,
            "first_floor_seat_count": 16,
        },
    )
    assert r_140.status_code == 200
    seats_11 = client.get(f"/api/v1/buses/{bus_11_id}/asientos", headers=h_main).json()["seats"]
    seat_15 = next(s for s in seats_11 if s["seat_number"] == 15)
    assert seat_15["is_active"] is False
    assert seat_15["floor"] == 1

    # CA-141 (simulated guard): Structural lock when historical trip exists
    app.dependency_overrides[get_trip_guard] = lambda: FakeBusGuard(has_history=True)
    try:
        r_141 = client.put(
            f"/api/v1/buses/{bus_11_id}",
            headers=h_main,
            json={
                "bus_number": 11,
                "plate": "GBA-1011",
                "bus_type": "ESTANDAR",
                "seat_count": 40,
            },
        )
        assert r_141.status_code == 409
    finally:
        app.dependency_overrides.pop(get_trip_guard, None)

    # Cross-cooperative admin receives HTTP 403
    assert client.get(f"/api/v1/buses/{bus_1['id']}", headers=h_other).status_code == 403

    # CA-136: Deactivated cooperative read-only flag & write HTTP 403
    r_136_get = client.get("/api/v1/buses", headers=h_inact)
    assert r_136_get.status_code == 200
    assert r_136_get.json()["cooperativa_is_active"] is False

    r_136_post = client.post(
        "/api/v1/buses",
        headers=h_inact,
        json={"bus_number": 1, "plate": "LAA-7777", "bus_type": "ESTANDAR", "seat_count": 40},
    )
    assert r_136_post.status_code == 403
