from decimal import Decimal
from typing import Dict, List

from src.core.security import create_access_token, hash_password
from src.models.cooperativa import Cooperativa
from src.models.locality import Locality
from src.models.notification import Notification
from src.models.route import Route
from src.models.user import DocumentType, User, UserRole
from src.repositories.user_repository import UserRepository
from src.schemas.pricing_schemas import (
    AdjustmentConfirmRequest,
    AdjustmentPreviewRequest,
    CooperativaFareCreate,
    CooperativaFareStatusUpdate,
    PriceFixedRequest,
    RollbackConfirmRequest,
)
from src.services.cooperativa_fare_service import CooperativaFareService
from src.services.notification_service import NotificationService
from src.services.route_pricing_service import PricingScope, RoutePricingService
from src.services.trip_guard import ActiveTripsReport


class FakeEmailRecorder:
    def __init__(self):
        self.sent: List[Dict[str, str]] = []

    def send(self, to_address: str, subject: str, body: str) -> None:
        self.sent.append({"to": to_address, "subject": subject, "body": body})


class SimulatedFutureReservationsGuard:
    """
    Simulated TripReservationGuard representing future active reservations
    (RESERVADO / CONFIRMADO) per route and per cooperative fare.
    """

    def __init__(
        self,
        route_passengers: Dict[int, List[int]] | None = None,
        fare_passengers: Dict[int, List[int]] | None = None,
    ):
        self.route_passengers = route_passengers or {}
        self.fare_passengers = fare_passengers or {}
        self.queried_route_batches: List[List[int]] = []
        self.queried_fare_ids: List[int] = []

    def check_active_trips_or_reservations(self, route_id: int) -> ActiveTripsReport:
        return ActiveTripsReport()

    def get_affected_passengers_for_routes(self, route_ids: List[int]) -> List[int]:
        self.queried_route_batches.append(list(route_ids))
        found: List[int] = []
        for rid in route_ids:
            found.extend(self.route_passengers.get(rid, []))
        return list(dict.fromkeys(found))

    def get_affected_passengers_for_fare(self, fare_id: int) -> List[int]:
        self.queried_fare_ids.append(fare_id)
        return list(dict.fromkeys(self.fare_passengers.get(fare_id, [])))


def create_actor(
    db,
    email: str,
    doc: str,
    roles: list[UserRole],
    coop_id: int | None = None,
) -> User:
    u = User(
        document_type=DocumentType.CEDULA,
        document_number=doc,
        first_name="Usuario",
        last_name="Prueba",
        email=email,
        hashed_password=hash_password("Pass1234"),
        cooperativa_id=coop_id,
        is_active=True,
    )
    u.roles = roles
    return UserRepository(db).create(u)


def create_loc(db, name: str) -> Locality:
    loc = Locality(name=name, is_active=True)
    db.add(loc)
    db.commit()
    db.refresh(loc)
    return loc


def test_ca112_admin_general_bulk_adjustment_includes_active_coops_and_omits_inactive_coops(
    client, db_session
):
    coop_active = Cooperativa(name="Coop Loja Activa", ruc="1104609829001", is_active=True)
    coop_inactive = Cooperativa(name="Coop Sur Inactiva", ruc="0928923075001", is_active=False)
    db_session.add_all([coop_active, coop_inactive])
    db_session.commit()
    db_session.refresh(coop_active)
    db_session.refresh(coop_inactive)

    admin_gen = create_actor(
        db_session,
        "admin.terminal@boletoya.ec",
        "1104609829",
        [UserRole.ADMIN_GENERAL, UserRole.PASAJERO],
    )
    headers = {"Authorization": f"Bearer {create_access_token(subject=admin_gen.id)}"}

    loja = create_loc(db_session, "Loja")
    catamayo = create_loc(db_session, "Catamayo")
    vilcabamba = create_loc(db_session, "Vilcabamba")
    macara = create_loc(db_session, "Macará")

    r_general = Route(
        cooperativa_id=None,
        origin_id=loja.id,
        destination_id=catamayo.id,
        name="Loja - Catamayo",
        distance_km=Decimal("36.00"),
        estimated_time_minutes=45,
        current_price=Decimal("1.50"),
        is_active=True,
    )
    r_spec_active_coop = Route(
        cooperativa_id=coop_active.id,
        origin_id=loja.id,
        destination_id=vilcabamba.id,
        name="Loja - Vilcabamba",
        distance_km=Decimal("42.00"),
        estimated_time_minutes=55,
        current_price=Decimal("2.00"),
        is_active=True,
    )
    r_spec_inactive_coop = Route(
        cooperativa_id=coop_inactive.id,
        origin_id=loja.id,
        destination_id=macara.id,
        name="Loja - Macará",
        distance_km=Decimal("190.00"),
        estimated_time_minutes=240,
        current_price=Decimal("7.00"),
        is_active=True,
    )
    db_session.add_all([r_general, r_spec_active_coop, r_spec_inactive_coop])
    db_session.commit()

    # Preview +10% as ADMIN_GENERAL
    prev_res = client.post(
        "/api/v1/precios-generales/ajuste/vista-previa",
        json={"percentage": "10"},
        headers=headers,
    )
    assert prev_res.status_code == 200
    body = prev_res.json()

    # Eligible rows: r_general ("General") and r_spec_active_coop ("Coop Loja Activa")
    rows_by_id = {row["route_id"]: row for row in body["rows"]}
    assert set(rows_by_id.keys()) == {r_general.id, r_spec_active_coop.id}
    assert rows_by_id[r_general.id]["scope_label"] == "General"
    assert rows_by_id[r_spec_active_coop.id]["scope_label"] == "Coop Loja Activa"

    # r_spec_inactive_coop is omitted due to COOPERATIVA_INACTIVA
    assert body["omitted_inactive_cooperativa_count"] == 1
    assert any(
        om["route_id"] == r_spec_inactive_coop.id
        and om["omission_reason"] == "COOPERATIVA_INACTIVA"
        for om in body["omitted_routes"]
    )

    # Confirm bulk adjustment -> updates both general and active coop specific route, leaves inactive coop route untouched
    conf_res = client.post(
        "/api/v1/precios-generales/ajuste/confirmar",
        json={
            "percentage": "10",
            "operation_id": body["operation_id"],
            "version": body["version"],
            "reason": "Ajuste general terminal",
        },
        headers=headers,
    )
    assert conf_res.status_code == 200
    assert conf_res.json()["applied_count"] == 2

    db_session.refresh(r_general)
    db_session.refresh(r_spec_active_coop)
    db_session.refresh(r_spec_inactive_coop)
    assert Decimal(str(r_general.current_price)) == Decimal("1.65")
    assert Decimal(str(r_spec_active_coop.current_price)) == Decimal("2.20")
    assert Decimal(str(r_spec_inactive_coop.current_price)) == Decimal("7.00")

    # Individual fixed price by ADMIN_GENERAL on specific route remains forbidden (403)
    forbid_fixed = client.put(
        f"/api/v1/precios-generales/rutas/{r_spec_active_coop.id}/precio",
        json={"price": "2.50"},
        headers=headers,
    )
    assert forbid_fixed.status_code == 403


def test_ca113_ca114_ca126_passenger_notifications_via_simulated_guard(db_session):
    coop = Cooperativa(name="Coop Loja", ruc="1104609829001", is_active=True)
    db_session.add(coop)
    db_session.commit()
    db_session.refresh(coop)

    admin_gen = create_actor(
        db_session,
        "gen@boletoya.ec",
        "1104609829",
        [UserRole.ADMIN_GENERAL, UserRole.PASAJERO],
    )
    admin_coop = create_actor(
        db_session,
        "coop@boletoya.ec",
        "0928923075",
        [UserRole.ADMIN_COOPERATIVA, UserRole.PASAJERO],
        coop_id=coop.id,
    )
    pasajero_futura_1 = create_actor(
        db_session,
        "p1@boletoya.ec",
        "1710034065",
        [UserRole.PASAJERO],
    )
    pasajero_futura_2 = create_actor(
        db_session,
        "p2@boletoya.ec",
        "0102030400",
        [UserRole.PASAJERO],
    )
    pasajero_sin_reserva = create_actor(
        db_session,
        "p_none@boletoya.ec",
        "1801577758",
        [UserRole.PASAJERO],
    )

    loja = create_loc(db_session, "Loja")
    catamayo = create_loc(db_session, "Catamayo")
    zamora = create_loc(db_session, "Zamora")
    saraguro = create_loc(db_session, "Saraguro")

    r_gen = Route(
        cooperativa_id=None,
        origin_id=loja.id,
        destination_id=catamayo.id,
        name="Loja - Catamayo",
        distance_km=Decimal("36.00"),
        estimated_time_minutes=45,
        current_price=Decimal("1.50"),
        is_active=True,
    )
    r_spec = Route(
        cooperativa_id=coop.id,
        origin_id=loja.id,
        destination_id=zamora.id,
        name="Loja - Zamora",
        distance_km=Decimal("65.00"),
        estimated_time_minutes=90,
        current_price=Decimal("2.50"),
        is_active=True,
    )
    r_unchanged = Route(
        cooperativa_id=None,
        origin_id=loja.id,
        destination_id=saraguro.id,
        name="Loja - Saraguro",
        distance_km=Decimal("64.00"),
        estimated_time_minutes=85,
        current_price=Decimal("1.00"),
        is_active=False,
    )
    db_session.add_all([r_gen, r_spec, r_unchanged])
    db_session.commit()

    fake_email = FakeEmailRecorder()
    notif_service = NotificationService(db_session, email_sender=fake_email)

    guard = SimulatedFutureReservationsGuard(
        route_passengers={
            r_gen.id: [pasajero_futura_1.id],
            r_spec.id: [pasajero_futura_1.id, pasajero_futura_2.id],
            r_unchanged.id: [pasajero_sin_reserva.id],
        },
        fare_passengers={},
    )
    pricing_service = RoutePricingService(
        db_session,
        trip_guard=guard,
        notification_service=notif_service,
    )

    # CA-113: Fixed price change on r_gen notifies ONLY pasajero_futura_1
    pricing_service.set_fixed_price(
        scope=PricingScope("GENERAL"),
        route_id=r_gen.id,
        data=PriceFixedRequest(price=Decimal("1.75"), reason="Ajuste puntual"),
        current_user=admin_gen,
    )
    notifs_after_fixed = db_session.query(Notification).all()
    assert [n.user_id for n in notifs_after_fixed] == [pasajero_futura_1.id]
    assert len(fake_email.sent) == 1
    assert fake_email.sent[0]["to"] == "p1@boletoya.ec"

    # Clear notifications to isolate CA-114 check
    db_session.query(Notification).delete()
    db_session.commit()
    fake_email.sent.clear()

    # CA-114: Bulk adjustment (+10%: r_gen $1.75 -> $1.95, r_spec $2.50 -> $2.75, r_unchanged omitted because inactive)
    preview = pricing_service.preview_adjustment(
        scope=PricingScope("GENERAL"),
        data=AdjustmentPreviewRequest(percentage=Decimal("10")),
        current_user=admin_gen,
    )
    pricing_service.confirm_adjustment(
        scope=PricingScope("GENERAL"),
        data=AdjustmentConfirmRequest(
            percentage=Decimal("10"),
            operation_id=preview.operation_id,
            version=preview.version,
        ),
        current_user=admin_gen,
    )

    # r_unchanged did NOT change, so pasajero_sin_reserva was NOT queried/notified;
    # pasajero_futura_1 and pasajero_futura_2 WERE notified once each, and admin_coop was NOT notified!
    assert set(guard.queried_route_batches[-1]) == {r_gen.id, r_spec.id}
    notified_ids = {n.user_id for n in db_session.query(Notification).all()}
    assert notified_ids == {pasajero_futura_1.id, pasajero_futura_2.id}
    assert admin_coop.id not in notified_ids
    assert pasajero_sin_reserva.id not in notified_ids

    # CA-114.1 + RN-15.8: Rollback notifies only passengers of restored routes (omitting manually edited routes)
    pricing_service.set_fixed_price(
        scope=PricingScope("COOPERATIVA", coop.id),
        route_id=r_spec.id,
        data=PriceFixedRequest(price=Decimal("3.00"), reason="Cambio posterior"),
        current_user=admin_coop,
    )
    db_session.query(Notification).delete()
    db_session.commit()
    fake_email.sent.clear()

    rb_prev = pricing_service.preview_rollback(
        scope=PricingScope("GENERAL"),
        current_user=admin_gen,
    )
    pricing_service.confirm_rollback(
        scope=PricingScope("GENERAL"),
        data=RollbackConfirmRequest(
            target_operation_id=rb_prev.target_operation_id,
            revert_operation_id=rb_prev.revert_operation_id,
            version=rb_prev.version,
            reason="Revertir ajuste",
        ),
        current_user=admin_gen,
    )
    # Only r_gen was restored ($1.95 -> $1.75), r_spec was omitted -> only pasajero_futura_1 notified
    assert guard.queried_route_batches[-1] == [r_gen.id]
    rb_notified = {n.user_id for n in db_session.query(Notification).all()}
    assert rb_notified == {pasajero_futura_1.id}

    # CA-126: Deactivating a cooperative fare notifies passengers with future active reservations on that fare
    db_session.query(Notification).delete()
    db_session.commit()
    fake_email.sent.clear()

    fare_service = CooperativaFareService(
        db_session,
        trip_guard=guard,
        notification_service=notif_service,
    )
    created_fare = fare_service.create_fare(
        cooperativa_id=coop.id,
        data=CooperativaFareCreate(
            name="Convenio Deportivo",
            adjustment_type="DESCUENTO",
            percentage=Decimal("20"),
            requires_verification=True,
        ),
        current_user=admin_coop,
    )
    guard.fare_passengers[created_fare.id] = [pasajero_futura_2.id]

    deactivated = fare_service.update_fare_status(
        cooperativa_id=coop.id,
        fare_id=created_fare.id,
        data=CooperativaFareStatusUpdate(is_active=False),
        current_user=admin_coop,
    )
    assert deactivated.is_active is False
    fare_notifs = db_session.query(Notification).all()
    assert [n.user_id for n in fare_notifs] == [pasajero_futura_2.id]
    assert fake_email.sent[0]["to"] == "p2@boletoya.ec"
