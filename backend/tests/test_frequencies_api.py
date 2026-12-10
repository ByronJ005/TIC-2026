from datetime import date, timedelta
from decimal import Decimal

from src.core.datetime_utils import ecuador_today
from src.core.security import create_access_token, hash_password
from src.core.trips import AUDIT_MODULE_TURNOS
from src.models import (
    AuditLog,
    Cooperativa,
    Locality,
    Route,
    User,
    UserRole,
)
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


def test_frequencies_api_rbac_isolation_deactivated_coop_and_happy_path(client, db_session):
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
    admin_general = _make_user(
        db_session,
        "general@term.ec",
        "1710034065",
        [UserRole.ADMIN_GENERAL, UserRole.PASAJERO],
    )

    tomorrow = (ecuador_today() + timedelta(days=1)).isoformat()
    payload = {
        "route_id": route_a.id,
        "mode": "INTERVALO",
        "start_time": "05:00",
        "end_time": "21:00",
        "interval_minutes": 15,
        "weekdays": [1, 2, 3, 4, 5, 6, 7],
        "valid_from": tomorrow,
        "service_category": "NORMAL",
    }

    # ADMIN_GENERAL without ADMIN_COOPERATIVA receives 403
    r_forbidden = client.post("/api/v1/frecuencias", json=payload, headers=_auth(admin_general))
    assert r_forbidden.status_code == 403

    # Happy path create (201)
    r_create = client.post("/api/v1/frecuencias", json=payload, headers=_auth(admin_a))
    assert r_create.status_code == 201
    body = r_create.json()
    assert body["estimated_daily_departures"] == 65
    freq_id = body["id"]

    # Cross-cooperative access returns 403
    r_other_get = client.get(f"/api/v1/frecuencias/{freq_id}", headers=_auth(admin_b))
    assert r_other_get.status_code == 403

    # Deactivate coop_a -> GET allowed (read-only), POST/PUT/PATCH rejected with 403
    coop_a.is_active = False
    db_session.commit()

    r_list_ro = client.get("/api/v1/frecuencias", headers=_auth(admin_a))
    assert r_list_ro.status_code == 200
    assert r_list_ro.json()["total"] == 1

    r_write_deactivated = client.patch(
        f"/api/v1/frecuencias/{freq_id}/estado",
        json={"is_active": False},
        headers=_auth(admin_a),
    )
    assert r_write_deactivated.status_code == 403

    rejected_audits = (
        db_session.query(AuditLog)
        .filter(AuditLog.module == AUDIT_MODULE_TURNOS, AuditLog.result == "REJECTED")
        .count()
    )
    assert rejected_audits >= 3
