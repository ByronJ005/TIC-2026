from datetime import timedelta
from decimal import Decimal

from src.core.buses import BUS_STATUS_EN_SERVICIO
from src.core.datetime_utils import compute_estimated_arrival, ecuador_today, utc_now
from src.core.security import create_access_token, hash_password
from src.core.trips import AffectedCause, ServiceCategory, TripStatus, TripType
from src.models import Cooperativa, Locality, Route, Trip, User, UserRole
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


def test_cross_cutting_permissions_ca165(client, db_session):
    coop_a = Cooperativa(name="Coop A", ruc="1104609829001", is_active=True)
    coop_b = Cooperativa(name="Coop B", ruc="0928923075001", is_active=True)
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
        estimated_time_minutes=180,
        current_price=Decimal("8.50"),
        is_active=True,
    )
    r_b = Route(
        cooperativa_id=coop_b.id,
        origin_id=l1.id,
        destination_id=l2.id,
        name="Loja - Cuenca B",
        distance_km=Decimal("215.00"),
        estimated_time_minutes=180,
        current_price=Decimal("8.50"),
        is_active=True,
    )
    db_session.add_all([r_a, r_b])
    db_session.flush()

    bus_a = _create_bus_with_seats(db_session, coop_a.id, 1, "LAA-1001", 40, BUS_STATUS_EN_SERVICIO)
    dep_fut = utc_now() + timedelta(hours=12)
    t_a = Trip(
        cooperativa_id=coop_a.id,
        route_id=r_a.id,
        bus_id=bus_a.id,
        original_bus_id=bus_a.id,
        departure_at=dep_fut,
        scheduled_at=dep_fut,
        estimated_arrival_at=compute_estimated_arrival(dep_fut, 180),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PENDIENTE_REPROGRAMACION.value,
        affected_cause=AffectedCause.BAJA_BUS.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    db_session.add(t_a)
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
    secretaria = _make_user(
        db_session,
        "sec@coop.ec",
        "1710034065",
        [UserRole.SECRETARIA_COOPERATIVA, UserRole.PASAJERO],
        coop_id=coop_a.id,
    )

    # 1. User without ADMIN_COOPERATIVA gets 403 across all Turnos/Frecuencias/Contingencias endpoints
    assert client.get("/api/v1/frecuencias", headers=_auth(secretaria)).status_code == 403
    assert client.get("/api/v1/turnos", headers=_auth(secretaria)).status_code == 403
    assert client.get("/api/v1/turnos/afectados", headers=_auth(secretaria)).status_code == 403
    assert (
        client.post(
            f"/api/v1/rutas-generales/{r_a.id}/suspender",
            json={"reason": "Intento sin rol"},
            headers=_auth(admin_a),
        ).status_code
        == 403
    )

    # 2. Cross-cooperative attempts by admin_b on coop_a resources return 403
    assert (
        client.post(
            f"/api/v1/turnos/{t_a.id}/cancelar",
            json={"reason": "Intento ajeno"},
            headers=_auth(admin_b),
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/turnos/afectados/{t_a.id}/resolver",
            json={"action": "CANCELAR", "reason": "Intento ajeno"},
            headers=_auth(admin_b),
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/buses/{bus_a.id}/baja-emergencia",
            json={"reason": "Avería ajena en ruta", "confirmation_text": "CONFIRMAR"},
            headers=_auth(admin_b),
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/rutas-cooperativa/especificas/{r_b.id}/suspender",
            json={"reason": "Ruta de otra coop"},
            headers=_auth(admin_a),
        ).status_code
        == 403
    )

    # 3. Deactivated cooperative: own read-only GETs succeed (200), ALL writes return 403
    coop_a.is_active = False
    db_session.commit()

    assert client.get("/api/v1/turnos?all_dates=true", headers=_auth(admin_a)).status_code == 200
    assert client.get("/api/v1/turnos/afectados", headers=_auth(admin_a)).status_code == 200

    tomorrow = (ecuador_today() + timedelta(days=1)).isoformat()
    assert (
        client.post(
            "/api/v1/turnos/extra",
            json={"route_id": r_a.id, "departure_at": f"{tomorrow}T10:00", "reason": "Bloqueado"},
            headers=_auth(admin_a),
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/turnos/{t_a.id}/cancelar",
            json={"reason": "Bloqueado coop inactiva"},
            headers=_auth(admin_a),
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/turnos/{t_a.id}/asientos/1/bloquear",
            json={"reason": "Bloqueado"},
            headers=_auth(admin_a),
        ).status_code
        == 403
    )
