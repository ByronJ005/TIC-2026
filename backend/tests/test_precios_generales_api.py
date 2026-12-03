from decimal import Decimal
import pytest
from sqlalchemy.exc import SQLAlchemyError

from src.core.security import create_access_token, hash_password
from src.models.audit_log import AuditLog
from src.models.cooperativa import Cooperativa
from src.models.locality import Locality
from src.models.notification import Notification
from src.models.pricing import PriceAdjustmentOperation, RoutePriceHistory
from src.models.route import CooperativaGeneralRoute, Route
from src.models.user import DocumentType, User, UserRole
from src.repositories.route_price_repository import RoutePriceRepository
from src.repositories.user_repository import UserRepository
from src.schemas.pricing_schemas import AdjustmentConfirmRequest
from src.services.route_pricing_service import PricingScope, RoutePricingService


def create_user(db, email: str, doc: str, roles: list[UserRole], coop_id: int | None = None) -> User:
    u = User(
        document_type=DocumentType.CEDULA,
        document_number=doc,
        first_name="Admin",
        last_name="Terminal",
        email=email,
        hashed_password=hash_password("Pass1234"),
        cooperativa_id=coop_id,
        is_active=True,
    )
    u.roles = roles
    return UserRepository(db).create(u)


def create_locality(db, name: str) -> Locality:
    loc = Locality(name=name, is_active=True)
    db.add(loc)
    db.commit()
    db.refresh(loc)
    return loc


def create_route(
    db,
    origin: Locality,
    dest: Locality,
    distance: str = "40.00",
    price: str | None = None,
    is_active: bool = True,
    coop_id: int | None = None,
) -> Route:
    r = Route(
        cooperativa_id=coop_id,
        origin_id=origin.id,
        destination_id=dest.id,
        name=f"{origin.name} - {dest.name}",
        distance_km=Decimal(distance),
        estimated_time_minutes=60,
        current_price=Decimal(price) if price is not None else None,
        is_active=is_active,
    )
    db.add(r)
    db.commit()
    db.refresh(r)
    return r


@pytest.fixture
def setup_actors(db_session):
    coop = Cooperativa(name="Coop Loja", ruc="1104609829001", is_active=True)
    db_session.add(coop)
    db_session.commit()
    db_session.refresh(coop)

    admin_gen = create_user(
        db_session,
        "gen@boletoya.ec",
        "1104609829",
        [UserRole.ADMIN_GENERAL, UserRole.PASAJERO],
    )
    admin_coop = create_user(
        db_session,
        "coop@boletoya.ec",
        "0928923075",
        [UserRole.ADMIN_COOPERATIVA, UserRole.PASAJERO],
        coop_id=coop.id,
    )
    pasajero = create_user(
        db_session,
        "user@boletoya.ec",
        "1710034065",
        [UserRole.PASAJERO],
    )
    return {
        "coop": coop,
        "admin_gen": admin_gen,
        "admin_gen_headers": {"Authorization": f"Bearer {create_access_token(subject=admin_gen.id)}"},
        "admin_coop": admin_coop,
        "admin_coop_headers": {"Authorization": f"Bearer {create_access_token(subject=admin_coop.id)}"},
        "pasajero_headers": {"Authorization": f"Bearer {create_access_token(subject=pasajero.id)}"},
    }


def test_repository_scope_and_grouping(db_session, setup_actors):
    loja = create_locality(db_session, "Loja")
    catamayo = create_locality(db_session, "Catamayo")
    zamora = create_locality(db_session, "Zamora")

    gen_r = create_route(db_session, loja, catamayo, price="1.25")
    spec_r = create_route(
        db_session,
        loja,
        zamora,
        price="1.75",
        coop_id=setup_actors["coop"].id,
    )

    repo = RoutePriceRepository(db_session)
    gen_list = repo.list_routes_by_scope(cooperativa_id=None)
    assert [r.id for r in gen_list] == [gen_r.id]

    coop_list = repo.list_routes_by_scope(cooperativa_id=setup_actors["coop"].id)
    assert [r.id for r in coop_list] == [spec_r.id]

    grouped = repo.list_specific_routes_grouped_by_cooperativa()
    assert len(grouped) == 1
    assert grouped[0][0].id == setup_actors["coop"].id
    assert [r.id for r in grouped[0][1]] == [spec_r.id]


def test_ca104_to_ca106_fixed_price_and_inactive_route_and_no_notifications(
    client, db_session, setup_actors
):
    loja = create_locality(db_session, "Loja")
    catamayo = create_locality(db_session, "Catamayo")
    zamora = create_locality(db_session, "Zamora")

    r_new = create_route(db_session, loja, catamayo, price=None, is_active=True)
    r_inactive = create_route(db_session, loja, zamora, price="1.50", is_active=False)

    # Adopt r_new by coop to verify RN-15.8 (no notifications generated on price change)
    db_session.add(
        CooperativaGeneralRoute(
            cooperativa_id=setup_actors["coop"].id,
            route_id=r_new.id,
            is_active=True,
        )
    )
    db_session.commit()

    # Role unauthorized -> 403
    forbidden = client.put(
        f"/api/v1/precios-generales/rutas/{r_new.id}/precio",
        json={"price": "1.90"},
        headers=setup_actors["admin_coop_headers"],
    )
    assert forbidden.status_code == 403

    # CA-104: Set valid initial fixed price $1.90
    res = client.put(
        f"/api/v1/precios-generales/rutas/{r_new.id}/precio",
        json={"price": "1.90", "reason": "Tarifa inicial ANT"},
        headers=setup_actors["admin_gen_headers"],
    )
    assert res.status_code == 200
    assert Decimal(res.json()["current_price"]) == Decimal("1.90")

    # Also verify RouteResponse in /rutas-generales exposes current_price
    routes_res = client.get(
        "/api/v1/rutas-generales",
        headers=setup_actors["admin_gen_headers"],
    )
    assert routes_res.status_code == 200
    matched = [x for x in routes_res.json()["items"] if x["id"] == r_new.id]
    assert Decimal(matched[0]["current_price"]) == Decimal("1.90")

    # Verify RN-15.8: zero notifications generated
    assert db_session.query(Notification).count() == 0

    # CA-105: Out of range ($0.30 and $100.00) -> 422 + REJECTED audit
    bad_low = client.put(
        f"/api/v1/precios-generales/rutas/{r_new.id}/precio",
        json={"price": "0.30"},
        headers=setup_actors["admin_gen_headers"],
    )
    assert bad_low.status_code == 422
    assert "El precio debe estar entre $0.35 y $99.95" in str(bad_low.json())

    # CA-106: Not multiple of $0.05 ($0.67) -> 422 + REJECTED audit
    bad_step = client.put(
        f"/api/v1/precios-generales/rutas/{r_new.id}/precio",
        json={"price": "0.67"},
        headers=setup_actors["admin_gen_headers"],
    )
    assert bad_step.status_code == 422
    assert "El precio debe ser un múltiplo de $0.05" in str(bad_step.json())

    # RN-15.3: Editing inactive route updates price without reactivating it
    res_inact = client.put(
        f"/api/v1/precios-generales/rutas/{r_inactive.id}/precio",
        json={"price": "1.85", "reason": "Actualización en ruta pausada"},
        headers=setup_actors["admin_gen_headers"],
    )
    assert res_inact.status_code == 200
    assert Decimal(res_inact.json()["current_price"]) == Decimal("1.85")
    assert res_inact.json()["is_active"] is False

    # Verify audit records exist for both SUCCESS and REJECTED
    audits = db_session.query(AuditLog).filter(AuditLog.module == "PRECIOS_TARIFAS").all()
    results = {a.result for a in audits}
    assert "SUCCESS" in results
    assert "REJECTED" in results
    success_logs = [a for a in audits if a.result == "SUCCESS" and a.entity_id == r_new.id]
    assert success_logs[0].new_value is not None
    assert success_logs[0].user_role == "ADMIN_GENERAL"


def test_ca107_to_ca111_bulk_adjustment_concurrency_idempotency_and_history(
    client, db_session, setup_actors
):
    loja = create_locality(db_session, "Loja")
    catamayo = create_locality(db_session, "Catamayo")
    zamora = create_locality(db_session, "Zamora")
    vilcabamba = create_locality(db_session, "Vilcabamba")
    saraguro = create_locality(db_session, "Saraguro")

    # CA-110: When no routes have price yet -> 409
    r_unpriced = create_route(db_session, loja, vilcabamba, price=None, is_active=True)
    empty_prev = client.post(
        "/api/v1/precios-generales/ajuste/vista-previa",
        json={"percentage": "10"},
        headers=setup_actors["admin_gen_headers"],
    )
    assert empty_prev.status_code == 409
    assert "No existen rutas con precio vigente" in empty_prev.json()["detail"]

    r1 = create_route(db_session, loja, catamayo, price="1.25", is_active=True)
    r2 = create_route(db_session, loja, zamora, price="1.70", is_active=True)
    r_inact = create_route(db_session, loja, saraguro, price="2.50", is_active=False)

    # CA-110: Invalid percentage (0%, negative, <1% or >200%) -> 422
    for invalid_pct in ("0", "-10", "0.5", "201"):
        bad_pct = client.post(
            "/api/v1/precios-generales/ajuste/vista-previa",
            json={"percentage": invalid_pct},
            headers=setup_actors["admin_gen_headers"],
        )
        assert bad_pct.status_code == 422

    # CA-109: Out of range row ($60.00 + 100% = $120.00 > $99.95)
    cuenca = create_locality(db_session, "Cuenca")
    r_high = create_route(db_session, catamayo, cuenca, price="60.00", is_active=True)
    prev_err = client.post(
        "/api/v1/precios-generales/ajuste/vista-previa",
        json={"percentage": "100"},
        headers=setup_actors["admin_gen_headers"],
    )
    assert prev_err.status_code == 200
    prev_err_body = prev_err.json()
    assert prev_err_body["can_confirm"] is False
    assert prev_err_body["out_of_range_count"] == 1

    # Forced confirmation via API must be rejected with 422 and leave DB untouched
    forced = client.post(
        "/api/v1/precios-generales/ajuste/confirmar",
        json={
            "percentage": "100",
            "operation_id": prev_err_body["operation_id"],
            "version": prev_err_body["version"],
        },
        headers=setup_actors["admin_gen_headers"],
    )
    assert forced.status_code == 422
    db_session.refresh(r1)
    assert Decimal(str(r1.current_price)) == Decimal("1.25")

    # Lower r_high price so +12% test matches CA-108 cleanly
    r_high.current_price = Decimal("5.00")
    db_session.commit()

    # CA-108: Preview +12%
    prev_ok = client.post(
        "/api/v1/precios-generales/ajuste/vista-previa",
        json={"percentage": "12"},
        headers=setup_actors["admin_gen_headers"],
    )
    assert prev_ok.status_code == 200
    body = prev_ok.json()
    assert body["can_confirm"] is True
    assert body["omitted_without_price_count"] == 1
    assert body["omitted_inactive_count"] == 1
    rows_by_id = {row["route_id"]: row for row in body["rows"]}
    assert Decimal(rows_by_id[r1.id]["new_price"]) == Decimal("1.40")
    assert Decimal(rows_by_id[r2.id]["calculated_price"]) == Decimal("1.904")
    assert Decimal(rows_by_id[r2.id]["new_price"]) == Decimal("1.95")

    # Stale preview version check: change r_high price concurrently -> confirm fails 409
    r_high.current_price = Decimal("5.05")
    db_session.commit()
    stale_res = client.post(
        "/api/v1/precios-generales/ajuste/confirmar",
        json={
            "percentage": "12",
            "operation_id": body["operation_id"],
            "version": body["version"],
        },
        headers=setup_actors["admin_gen_headers"],
    )
    assert stale_res.status_code == 409

    # Fresh preview and confirm
    fresh_prev = client.post(
        "/api/v1/precios-generales/ajuste/vista-previa",
        json={"percentage": "12"},
        headers=setup_actors["admin_gen_headers"],
    ).json()
    confirm_ok = client.post(
        "/api/v1/precios-generales/ajuste/confirmar",
        json={
            "percentage": "12",
            "operation_id": fresh_prev["operation_id"],
            "version": fresh_prev["version"],
            "reason": "Resolución tarifaria",
        },
        headers=setup_actors["admin_gen_headers"],
    )
    assert confirm_ok.status_code == 200
    assert confirm_ok.json()["applied_count"] == 3

    # Duplicate operation_id retry -> 409
    dup_retry = client.post(
        "/api/v1/precios-generales/ajuste/confirmar",
        json={
            "percentage": "12",
            "operation_id": fresh_prev["operation_id"],
            "version": fresh_prev["version"],
        },
        headers=setup_actors["admin_gen_headers"],
    )
    assert dup_retry.status_code == 409

    # Verify inactive & unpriced routes remained untouched
    db_session.refresh(r_unpriced)
    db_session.refresh(r_inact)
    assert r_unpriced.current_price is None
    assert Decimal(str(r_inact.current_price)) == Decimal("2.50")

    # CA-111: Price history chronological order (newest to oldest)
    client.put(
        f"/api/v1/precios-generales/rutas/{r1.id}/precio",
        json={"price": "1.50", "reason": "Ajuste puntual"},
        headers=setup_actors["admin_gen_headers"],
    )
    hist_res = client.get(
        f"/api/v1/precios-generales/rutas/{r1.id}/historial",
        headers=setup_actors["admin_gen_headers"],
    )
    assert hist_res.status_code == 200
    hist_items = hist_res.json()["items"]
    assert len(hist_items) == 2
    assert hist_items[0]["change_type"] == "FIJO"
    assert Decimal(hist_items[0]["new_price"]) == Decimal("1.50")
    assert hist_items[1]["change_type"] == "PORCENTAJE"
    assert Decimal(hist_items[1]["new_price"]) == Decimal("1.40")


def test_transactional_rollback_and_partial_bulk_reversion(
    client, db_session, setup_actors, monkeypatch
):
    loja = create_locality(db_session, "Loja")
    catamayo = create_locality(db_session, "Catamayo")
    zamora = create_locality(db_session, "Zamora")
    vilcabamba = create_locality(db_session, "Vilcabamba")
    r = create_route(db_session, loja, catamayo, price="1.00", is_active=True)

    # Initially no reversible operation exists
    init_rev = client.get(
        "/api/v1/precios-generales/ajuste/ultimo-reversible",
        headers=setup_actors["admin_gen_headers"],
    )
    assert init_rev.status_code == 200
    assert init_rev.json()["has_reversible"] is False

    no_rev_prev = client.post(
        "/api/v1/precios-generales/ajuste/reversion/vista-previa",
        headers=setup_actors["admin_gen_headers"],
    )
    assert no_rev_prev.status_code == 409

    # Transactional rollback test when persistence fails mid-operation
    prev_real = client.post(
        "/api/v1/precios-generales/ajuste/vista-previa",
        json={"percentage": "10"},
        headers=setup_actors["admin_gen_headers"],
    ).json()

    svc = RoutePricingService(db_session)

    def boom(_entry):
        raise SQLAlchemyError("Simulated DB crash")

    monkeypatch.setattr(svc.repository, "add_history", boom)
    with pytest.raises(Exception):
        svc.confirm_adjustment(
            scope=PricingScope("GENERAL"),
            data=AdjustmentConfirmRequest(
                percentage=Decimal("10"),
                operation_id=prev_real["operation_id"],
                version=prev_real["version"],
            ),
            current_user=setup_actors["admin_gen"],
        )

    db_session.refresh(r)
    assert Decimal(str(r.current_price)) == Decimal("1.00")
    assert db_session.query(PriceAdjustmentOperation).count() == 0
    error_audits = (
        db_session.query(AuditLog)
        .filter(AuditLog.module == "PRECIOS_TARIFAS", AuditLog.result == "ERROR")
        .all()
    )
    assert len(error_audits) >= 1

    # CA-114.1: Partial rollback with preview omitting routes modified after the adjustment
    r2 = create_route(db_session, loja, zamora, price="2.00", is_active=True)
    r_coop = create_route(
        db_session,
        loja,
        vilcabamba,
        price="3.00",
        is_active=True,
        coop_id=setup_actors["coop"].id,
    )

    adj_prev = client.post(
        "/api/v1/precios-generales/ajuste/vista-previa",
        json={"percentage": "20"},
        headers=setup_actors["admin_gen_headers"],
    ).json()
    adj_conf = client.post(
        "/api/v1/precios-generales/ajuste/confirmar",
        json={
            "percentage": "20",
            "operation_id": adj_prev["operation_id"],
            "version": adj_prev["version"],
            "reason": "Incremento general",
        },
        headers=setup_actors["admin_gen_headers"],
    )
    assert adj_conf.status_code == 200
    assert adj_conf.json()["applied_count"] == 3

    last_rev = client.get(
        "/api/v1/precios-generales/ajuste/ultimo-reversible",
        headers=setup_actors["admin_gen_headers"],
    )
    assert last_rev.status_code == 200
    assert last_rev.json()["has_reversible"] is True
    assert Decimal(last_rev.json()["percentage"]) == Decimal("20.00")
    assert last_rev.json()["affected_routes"] == 3

    # Manually edit r2 after the bulk adjustment ($2.40 -> $2.65)
    fix_after = client.put(
        f"/api/v1/precios-generales/rutas/{r2.id}/precio",
        json={"price": "2.65", "reason": "Ajuste individual posterior"},
        headers=setup_actors["admin_gen_headers"],
    )
    assert fix_after.status_code == 200

    # Generate rollback preview: r and r_coop restore; r2 is omitted as modified afterwards
    rb_prev = client.post(
        "/api/v1/precios-generales/ajuste/reversion/vista-previa",
        headers=setup_actors["admin_gen_headers"],
    )
    assert rb_prev.status_code == 200
    rb_body = rb_prev.json()
    assert rb_body["can_confirm"] is True
    assert rb_body["restorable_count"] == 2
    assert rb_body["omitted_modified_count"] == 1
    rb_rows = {row["route_id"]: row for row in rb_body["rows"]}
    assert rb_rows[r.id]["status"] == "RESTAURA"
    assert Decimal(rb_rows[r.id]["restored_price"]) == Decimal("1.00")
    assert rb_rows[r_coop.id]["status"] == "RESTAURA"
    assert Decimal(rb_rows[r_coop.id]["restored_price"]) == Decimal("3.00")
    assert rb_rows[r2.id]["status"] == "OMITIDA_MODIFICADA"
    assert rb_rows[r2.id]["omission_message"] is not None

    # Confirm rollback
    rb_conf = client.post(
        "/api/v1/precios-generales/ajuste/reversion/confirmar",
        json={
            "target_operation_id": rb_body["target_operation_id"],
            "revert_operation_id": rb_body["revert_operation_id"],
            "version": rb_body["version"],
            "reason": "Error en porcentaje aplicado",
        },
        headers=setup_actors["admin_gen_headers"],
    )
    assert rb_conf.status_code == 200
    assert rb_conf.json()["restored_count"] == 2
    assert rb_conf.json()["omitted_count"] == 1

    db_session.refresh(r)
    db_session.refresh(r2)
    db_session.refresh(r_coop)
    assert Decimal(str(r.current_price)) == Decimal("1.00")
    assert Decimal(str(r_coop.current_price)) == Decimal("3.00")
    assert Decimal(str(r2.current_price)) == Decimal("2.65")

    # History preserves PORCENTAJE and adds REVERSION on top
    hist_r = client.get(
        f"/api/v1/precios-generales/rutas/{r.id}/historial",
        headers=setup_actors["admin_gen_headers"],
    ).json()["items"]
    assert hist_r[0]["change_type"] == "REVERSION"
    assert Decimal(hist_r[0]["previous_price"]) == Decimal("1.20")
    assert Decimal(hist_r[0]["new_price"]) == Decimal("1.00")
    assert hist_r[1]["change_type"] == "PORCENTAJE"

    # Double rollback is blocked
    after_rev = client.get(
        "/api/v1/precios-generales/ajuste/ultimo-reversible",
        headers=setup_actors["admin_gen_headers"],
    )
    assert after_rev.json()["has_reversible"] is False

    second_prev = client.post(
        "/api/v1/precios-generales/ajuste/reversion/vista-previa",
        headers=setup_actors["admin_gen_headers"],
    )
    assert second_prev.status_code == 409

    second_conf = client.post(
        "/api/v1/precios-generales/ajuste/reversion/confirmar",
        json={
            "target_operation_id": rb_body["target_operation_id"],
            "revert_operation_id": "new-rev-op-id",
            "version": rb_body["version"],
        },
        headers=setup_actors["admin_gen_headers"],
    )
    assert second_conf.status_code == 409


def test_terminal_parameters_read_only_and_supervision(client, db_session, setup_actors):
    # GET /parametros-tarifarios returns 4 national fares + 2 terminal fees
    params_res = client.get(
        "/api/v1/parametros-tarifarios",
        headers=setup_actors["admin_gen_headers"],
    )
    assert params_res.status_code == 200
    p_data = params_res.json()
    assert len(p_data["national_fares"]) == 4
    codes = {f["code"] for f in p_data["national_fares"]}
    assert codes == {"TERCERA_EDAD", "DISCAPACIDAD", "ESTUDIANTE", "MENOR_EDAD"}
    assert len(p_data["terminal_fees"]) == 2

    # Write methods on /parametros-tarifarios do not exist (405 / 404)
    for method in ("post", "put", "patch", "delete"):
        resp = getattr(client, method)(
            "/api/v1/parametros-tarifarios",
            headers=setup_actors["admin_gen_headers"],
        )
        assert resp.status_code in (404, 405)

    # Supervision of specific routes by ADMIN_GENERAL
    loja = create_locality(db_session, "Loja")
    macara = create_locality(db_session, "Macará")
    spec = create_route(
        db_session,
        loja,
        macara,
        price="4.50",
        coop_id=setup_actors["coop"].id,
    )
    sup_res = client.get(
        "/api/v1/precios-generales/especificas",
        headers=setup_actors["admin_gen_headers"],
    )
    assert sup_res.status_code == 200
    assert len(sup_res.json()) == 1
    assert sup_res.json()[0]["routes"][0]["id"] == spec.id

    # ADMIN_GENERAL cannot edit specific route price from general flow -> 403
    forbid_edit = client.put(
        f"/api/v1/precios-generales/rutas/{spec.id}/precio",
        json={"price": "5.00"},
        headers=setup_actors["admin_gen_headers"],
    )
    assert forbid_edit.status_code == 403


def test_for_update_queries_in_pricing_do_not_emit_postgresql_outer_join_lock(db_session):
    """
    Regression test: PostgreSQL rejects `SELECT ... LEFT OUTER JOIN ... FOR UPDATE`
    with `FeatureNotSupported: FOR UPDATE cannot be applied to the nullable side of an outer join`.
    Ensure every `FOR UPDATE` query in RoutePriceRepository compiles cleanly for PostgreSQL
    without locking nullable outer joins.
    """
    from sqlalchemy import event
    from sqlalchemy.dialects import postgresql
    from src.repositories.route_price_repository import RoutePriceRepository

    compiled_pg_statements: list[str] = []

    def before_compile_execute(conn, clauseelement, multiparams, params, execution_options):
        if hasattr(clauseelement, "compile"):
            sql_pg = str(clauseelement.compile(dialect=postgresql.dialect()))
            compiled_pg_statements.append(sql_pg)

    event.listen(db_session.bind, "before_execute", before_compile_execute)
    try:
        repo = RoutePriceRepository(db_session)
        repo.get_latest_operation_for_scope(scope="GENERAL", cooperativa_id=None, for_update=True)
        repo.get_route_for_update(route_id=1)
        repo.list_all_scope_routes_for_update(cooperativa_id=None)
        repo.get_routes_by_ids([1], for_update=True)
    finally:
        event.remove(db_session.bind, "before_execute", before_compile_execute)

    for_update_sqls = [s for s in compiled_pg_statements if "FOR UPDATE" in s.upper()]
    assert len(for_update_sqls) == 4
    for sql in for_update_sqls:
        assert "LEFT OUTER JOIN" not in sql.upper(), (
            f"PostgreSQL incompatible FOR UPDATE with LEFT OUTER JOIN detected:\n{sql}"
        )
